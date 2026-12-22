"""Single writer. A transaction owns its holds until publication or rollback."""
from collections import Counter
from dataclasses import dataclass, replace
from threading import RLock
from uuid import uuid4

from .bargain import Terms, Policy, Request, Rules, negotiate


@dataclass(frozen=True)
class Path:
    supplier_id: str
    manufacturer_id: str
    logistics_id: str
    retailer_id: str

    def valid(self, links):
        s, m, l, r = self.ids
        return all(pair in links[key] for key, pair in [
            ("supplier_manufacturer", (s,m)), ("manufacturer_logistics", (m,l)),
            ("logistics_retailer", (l,r)), ("manufacturer_retailer", (m,r))])

    @property
    def ids(self):
        return self.supplier_id, self.manufacturer_id, self.logistics_id, self.retailer_id


@dataclass(frozen=True)
class Agreement:
    agreement_id: str
    bundle_id: str
    negotiation_id: str
    type: str
    seller_id: str
    buyer_id: str
    quantity: int
    unit_price_paise: int
    delivery_day: int
    status: str = "PROVISIONAL"
    version: int = 1
    supersedes_id: str | None = None


@dataclass(frozen=True)
class Bundle(Path):
    bundle_id: str
    quantity: int
    material_agreement_id: str
    product_agreement_id: str
    transport_agreement_id: str
    delivery_day: int
    status: str = "COMMITTED"
    prior_bundle_id: str | None = None


@dataclass(frozen=True)
class Reservation:
    reservation_id: str
    bundle_id: str
    agreement_id: str
    resource_id: str
    amount: int
    status: str = "HELD"


class Refused(Exception):
    pass


UNITS = {"SUPPLIER":"stock_units", "MANUFACTURER":"production_capacity_units",
         "LOGISTICS":"transport_capacity_units", "RETAILER":"demand_units"}
BUDGET = {"MANUFACTURER":"procurement_budget_paise", "RETAILER":"purchase_budget_paise"}


class Ledger:
    def __init__(self, scene):
        self._scene = scene.model_copy(deep=True)
        self.simulation_id = uuid4().hex
        self.lock = RLock()
        self._bundles = {}
        self._agreements = {}
        self._reservations = {}
        self._utilities = {}
        self._events = []
        self.offset = 0
        self.cause = None
        self.snapshots = []
        self.prior = {}
        self._attempts = {}
        self._reduced = {}
        self.limit = min(5000, scene.config["max_events_per_episode"])
        self.rules = Rules(**{k:scene.config[k] for k in Rules.model_fields})

    def snapshot(self):
        from copy import deepcopy
        with self.lock:
            return dict(bundles=list(self._bundles.values()),
                        agreements=list(self._agreements.values()),
                        reservations=list(self._reservations.values()),
                        events=deepcopy(self._events))

    def _remaining(self, key):
        a = self._scene.agents[key]
        used = Counter()
        for res in self._reservations.values():
            if res.status == "COMMITTED":
                used[res.resource_id] += res.amount
        fields = [UNITS[a.role]]
        if a.role in BUDGET:
            fields.append(BUDGET[a.role])
        return a.model_copy(update={f:getattr(a,f)-used[f"{key}.{f}"] for f in fields})

    def public(self):
        with self.lock:
            return {k:(a.role, getattr(a, UNITS[a.role]),
                       getattr(a, "advertised_unit_price_paise", 0))
                    for k in self._scene.agents for a in [self._remaining(k)]}

    def fits_window(self, path):
        s,m,l,r = (self._scene.agents[k] for k in path.ids)
        return s.lead_time_days + m.production_days + l.transit_days <= r.deadline_days

    def retry_quantity(self, bid):
        with self.lock:
            return self._reduced.get(bid)

    def _emit(self, bid, kind, payload, nid=None, sender=None, receiver=None):
        n = self.offset + len(self._events)+1
        self._events.append(dict(event_id=f"e{n}", simulation_id=self.simulation_id,
            sequence=n, logical_clock=n, type=kind, correlation_id=bid,
            causation_id=f"e{n-1}" if self._events and self._events[-1]["correlation_id"]==bid else self.cause,
            negotiation_id=nid, sender_id=sender, receiver_id=receiver, payload=payload))

    def _deal(self, bid, kind, seller, buyer, qty, first, last):
        req = Request(seller_id=seller.agent_id, buyer_id=buyer.agent_id,
                      agreement_type=kind, quantity=qty, earliest_day=first, latest_day=last)
        def local(a):
            return Policy(a, self._scene.utility_weights[a.role], self.rules, kind=kind)

        current = None
        for msg in negotiate(req, local(seller), local(buyer)):
            self._emit(bid, msg.type, msg.payload, req.negotiation_id,
                       msg.sender_id, msg.receiver_id)
            if msg.type in ("OFFER_CREATED", "COUNTER_OFFER_CREATED"):
                current = msg.payload
            if msg.type == "OFFER_ACCEPTED" and current and current["offer_id"] == msg.payload["offer_id"]:
                terms = Terms(**{k:current[k] for k in Terms.model_fields})
                self._utilities[req.negotiation_id] = {
                    a.agent_id:local(a).evaluate(req,terms,current["round"])[0] for a in (seller,buyer)}
                return Agreement(f"{bid}-{kind}", bid, req.negotiation_id, kind,
                    seller.agent_id, buyer.agent_id, current["quantity"],
                    current["unit_price_paise"], current["delivery_day"])
        raise Refused("NEGOTIATION_FAILED")

    def _hold(self, holds, deal, agent, field, amount):
        key = f"{agent.agent_id}.{field}"
        if amount > getattr(agent, field) or any(h.resource_id == key for h in holds):
            raise Refused("CAPACITY_UNAVAILABLE")
        hold = Reservation(uuid4().hex, deal.bundle_id, deal.agreement_id, key, amount)
        holds.append(hold)
        self._resource_event(hold, "RESOURCE_RESERVED")

    def _resource_event(self, res, kind):
        self._emit(res.bundle_id, kind, dict(reservation_id=res.reservation_id,
                   agreement_id=res.agreement_id, resource_id=res.resource_id))

    def attempt(self, bid, path, quantity):
        with self.lock:
            if type(quantity) is not int or quantity <= 0 or not bid:
                raise ValueError("Invalid request")
            if bid in self._attempts:
                if self._attempts[bid] != (path, quantity):
                    raise ValueError("Bundle ID reused")
                return self._bundles.get(bid)
            # Reserve headroom for three complete traces, six holds and rollback.
            if len(self._events)+54 > self.limit:
                raise Refused("EVENT_LIMIT")
            if not path.valid(self._scene.allowed_links):
                raise ValueError("Disconnected path")
            holds = []
            start = len(self._events)
            try:
                bundle, deals = self._prepare(bid, path, quantity, holds)
            except Refused as exc:
                for h in holds:
                    self._resource_event(h, "RESOURCE_RELEASED")
                self._emit(bid, "BUNDLE_REJECTED", {"reason_code":str(exc)})
                self._attempts[bid] = (path, quantity)
                return None
            except Exception:
                del self._events[start:]
                raise
            self._attempts[bid] = (path, quantity)
            prior = self.prior.get(bundle.retailer_id, [])
            if prior:
                bundle = replace(bundle, prior_bundle_id=prior[0][0])
                left = bundle.quantity
                while left and prior:
                    used = min(left, prior[0][1])
                    left -= used
                    prior[0][1] -= used
                    if not prior[0][1]:
                        prior.pop(0)
            self._bundles[bid] = bundle
            for h in holds:
                self._reservations[h.reservation_id] = replace(h, status="COMMITTED")
            for a in deals:
                committed = replace(a, status="COMMITTED")
                self._agreements[a.agreement_id] = committed
                self._emit(bid, "AGREEMENT_COMMITTED", dict(vars(committed), prior_bundle_id=bundle.prior_bundle_id), a.negotiation_id)
            return bundle

    def _prepare(self, bid, path, qty, holds):
        s,m,l,r = (self._remaining(k) for k in path.ids)
        duration = m.production_days + l.transit_days
        earliest = s.lead_time_days + duration
        product = self._deal(bid, "PRODUCT", m,r,qty,earliest,r.deadline_days)
        q = product.quantity
        self._hold(holds, product, r, "demand_units", q)
        self._hold(holds, product, r, "purchase_budget_paise", q*product.unit_price_paise)
        self._hold(holds, product, m, "production_capacity_units", q)
        raw = self._deal(bid, "MATERIAL", s,m,q,s.lead_time_days,product.delivery_day-duration)
        if raw.quantity != q:
            self._reduced[bid] = raw.quantity
            raise Refused("QUANTITY_MISMATCH")
        self._hold(holds, raw, s, "stock_units", q)
        self._hold(holds, raw, m, "procurement_budget_paise", q*raw.unit_price_paise)
        freight = self._deal(bid, "TRANSPORT", l,m,q,raw.delivery_day+duration,product.delivery_day)
        if freight.quantity != q:
            self._reduced[bid] = freight.quantity
            raise Refused("QUANTITY_MISMATCH")
        self._hold(holds, freight, l, "transport_capacity_units", q)
        if not (s.lead_time_days <= raw.delivery_day and
                raw.delivery_day+duration <= freight.delivery_day <= product.delivery_day <= r.deadline_days):
            raise Refused("DEADLINE_INFEASIBLE")
        cost = raw.unit_price_paise + m.unit_conversion_cost_paise + freight.unit_price_paise
        if product.unit_price_paise < cost + m.min_margin_paise:
            raise Refused("CONSTRAINT_CONFLICT")
        return Bundle(*path.ids, bid, q, raw.agreement_id, product.agreement_id,
                      freight.agreement_id, product.delivery_day), (product,raw,freight)

    def cancel(self, bid):
        with self.lock:
            b = self._bundles.get(bid)
            if not b or b.status not in ("COMMITTED","AT_RISK"):
                return False
            if len(self._events)+9 > self.limit:
                raise Refused("EVENT_LIMIT")
            self._bundles[bid] = replace(b, status="CANCELLED")
            for key,h in self._reservations.items():
                if h.bundle_id == bid:
                    self._reservations[key] = replace(h, status="RELEASED")
                    self._resource_event(h, "RESOURCE_RELEASED")
            for key,a in self._agreements.items():
                if a.bundle_id == bid:
                    self._agreements[key] = replace(a, status="CANCELLED")
                    self._emit(bid, "AGREEMENT_CANCELLED", {"agreement_id":key}, a.negotiation_id)
            return True
