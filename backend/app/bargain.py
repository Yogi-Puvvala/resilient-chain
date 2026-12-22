"""One bilateral negotiation. Yield public messages at decision boundaries."""
from typing import Literal
from uuid import uuid4
from pydantic import BaseModel, ConfigDict, Field, PositiveInt, NonNegativeInt
from .scenarios import Agent, Role


class Record(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")


class Request(Record):
    negotiation_id: str = Field(default_factory=lambda: uuid4().hex)
    buyer_id: str
    seller_id: str
    quantity: PositiveInt
    earliest_day: NonNegativeInt
    latest_day: NonNegativeInt
    agreement_type: Literal["MATERIAL", "PRODUCT", "TRANSPORT"] = "MATERIAL"


class Terms(Record):
    quantity: PositiveInt
    unit_price_paise: NonNegativeInt
    delivery_day: NonNegativeInt


class Offer(Terms):
    negotiation_id: str
    buyer_id: str
    seller_id: str
    agreement_type: Literal["MATERIAL", "PRODUCT", "TRANSPORT"]
    sender_id: str
    receiver_id: str
    offer_id: str
    previous_offer_id: str | None
    round: PositiveInt


class Rules(Record):
    max_negotiation_rounds: int = Field(default=10, ge=1, le=10)
    beta: float = Field(default=1, gt=0, allow_inf_nan=False)
    threshold_start: float = Field(default=.8, ge=0, le=1)
    threshold_floor: float = Field(default=.4, ge=0, le=1)


class Policy:
    def __init__(self, agent: Agent, weights, rules: Rules, old_quantity=None,
                 *, kind="MATERIAL"):
        roles = {"MATERIAL": (Role.SUPPLIER, Role.MANUFACTURER),
                 "PRODUCT": (Role.MANUFACTURER, Role.RETAILER),
                 "TRANSPORT": (Role.LOGISTICS, Role.MANUFACTURER)}
        if agent.role not in roles[kind]:
            raise ValueError("Invalid participant")
        if len(weights) != 4 or min(weights) < 0 or abs(sum(weights)-1) > 1e-10:
            raise ValueError("Invalid weights")
        self.id, self.kind = agent.agent_id, kind
        self.selling = agent.role == roles[kind][0]
        self.weights, self.rules, self.old = weights, rules, old_quantity
        self.ready = 0
        self.deadline = None
        self.budget = None
        if agent.role == Role.SUPPLIER:
            self.capacity, self.ready = agent.stock_units, agent.lead_time_days
        elif agent.role == Role.LOGISTICS:
            self.capacity, self.ready = agent.transport_capacity_units, agent.transit_days
        elif agent.role == Role.MANUFACTURER:
            self.capacity = agent.production_capacity_units
        else:
            self.capacity, self.deadline = agent.demand_units, agent.deadline_days

        if self.selling:
            cost = agent.unit_cost_paise if kind != "PRODUCT" else (
                agent.unit_conversion_cost_paise + agent.min_margin_paise
                + agent.material_buy_target_paise + agent.transport_buy_target_paise)
            self.limit = max(agent.sell_min_paise, cost)
            self.target = max(self.limit, agent.sell_target_paise)
        elif kind == "PRODUCT":
            self.limit, self.target = agent.buy_max_paise, agent.buy_target_paise
            self.budget = agent.purchase_budget_paise
        elif kind == "TRANSPORT":
            self.limit, self.target = agent.transport_buy_max_paise, agent.transport_buy_target_paise
        else:
            self.limit, self.target = agent.material_buy_max_paise, agent.material_buy_target_paise
            self.budget = agent.procurement_budget_paise
        if not self.selling:
            self.target = min(self.target, self.limit)

    def schedule(self, r):
        cfg = self.rules
        n = cfg.max_negotiation_rounds
        f = 1 if n == 1 else ((r-1)/(n-1))**cfg.beta
        return (round(self.target + (self.limit-self.target)*f),
                cfg.threshold_start + (cfg.threshold_floor-cfg.threshold_start)*f)

    def evaluate(self, req, terms, r):
        p, q, day = terms.unit_price_paise, terms.quantity, terms.delivery_day
        ideal = max(req.earliest_day, self.ready)
        if q > min(self.capacity, req.quantity):
            return None, "CAPACITY_UNAVAILABLE"
        if not ideal <= day <= req.latest_day or (self.deadline is not None and day > self.deadline):
            return None, "DEADLINE_INFEASIBLE"
        if (p < self.limit if self.selling else p > self.limit):
            return None, "PRICE_UNACCEPTABLE"
        if self.budget is not None and p*q > self.budget:
            return None, "CONSTRAINT_CONFLICT"
        spread = self.target-self.limit
        price = min(1, (p-self.limit)/spread) if spread else 1
        time = (req.latest_day-day)/(req.latest_day-ideal) if req.latest_day > ideal else 1
        stability = 1 if self.old is None else max(0, 1-abs(q-self.old)/max(1,self.old))
        scores = price, q/req.quantity, time, stability
        utility = sum(w*s for w,s in zip(self.weights, scores))
        ok = utility + 1e-12 >= self.schedule(r)[1]
        return utility, "ACCEPTABLE" if ok else "UTILITY_BELOW_THRESHOLD"

    def propose(self, req, r, previous, sent):
        price, _ = self.schedule(r)
        qty = min(req.quantity, self.capacity)
        if self.budget is not None and price:
            qty = min(qty, self.budget//price)
        if not qty:
            return None, "CAPACITY_UNAVAILABLE"
        day = max(req.earliest_day, self.ready)
        if previous:
            qty = min(qty, previous.quantity)
        reason = "CONSTRAINT_CONFLICT"
        for d in dict.fromkeys([day, previous.delivery_day if previous else day]):
            candidate = Terms(quantity=qty, delivery_day=d, unit_price_paise=price)
            if candidate in sent:
                continue
            _, reason = self.evaluate(req, candidate, r)
            if reason == "ACCEPTABLE":
                return candidate, reason
        return None, reason


class Message(Record):
    type: Literal["REQUEST_CREATED","OFFER_CREATED","COUNTER_OFFER_CREATED",
                  "OFFER_ACCEPTED","OFFER_REJECTED","NEGOTIATION_EXPIRED"]
    sender_id: str
    receiver_id: str
    payload: dict


def negotiate(req: Request, seller: Policy, buyer: Policy):
    if (seller.id, buyer.id) != (req.seller_id, req.buyer_id) or not seller.selling or buyer.selling:
        raise ValueError("Participant mismatch")
    if seller.kind != req.agreement_type or buyer.kind != req.agreement_type:
        raise ValueError("Agreement mismatch")
    n = seller.rules.max_negotiation_rounds
    if buyer.rules.max_negotiation_rounds != n:
        raise ValueError("Round limits disagree")
    yield Message(type="REQUEST_CREATED", sender_id=buyer.id, receiver_id=seller.id,
                  payload=req.model_dump())
    sender, receiver = seller, buyer
    sent = {seller.id:set(), buyer.id:set()}
    previous = None
    reason = "REQUEST_RECEIVED"
    for r in range(1, n+1):
        terms, failure = sender.propose(req, r, previous, sent[sender.id])
        if terms is None:
            yield Message(type="OFFER_REJECTED", sender_id=sender.id, receiver_id=receiver.id,
                          payload=dict(negotiation_id=req.negotiation_id, reason_code=failure,
                                       offer_id=previous.offer_id if previous else None))
            return
        sent[sender.id].add(terms)
        offer = Offer(**terms.model_dump(), round=r, negotiation_id=req.negotiation_id,
                      buyer_id=buyer.id, seller_id=seller.id, agreement_type=req.agreement_type,
                      sender_id=sender.id, receiver_id=receiver.id,
                      previous_offer_id=previous.offer_id if previous else None,
                      offer_id=f"{req.negotiation_id}-{r}")
        yield Message(type="COUNTER_OFFER_CREATED" if previous else "OFFER_CREATED",
                      sender_id=sender.id, receiver_id=receiver.id,
                      payload=offer.model_dump() | {"reason_code":reason})
        _, reason = receiver.evaluate(req, offer, r)
        if reason == "ACCEPTABLE" or r == n:
            accepted = reason == "ACCEPTABLE"
            yield Message(type="OFFER_ACCEPTED" if accepted else "NEGOTIATION_EXPIRED",
                          sender_id=receiver.id, receiver_id=sender.id,
                          payload=dict(offer_id=offer.offer_id, negotiation_id=req.negotiation_id,
                                       reason_code=reason if accepted else "ROUND_LIMIT"))
            return
        previous = offer
        sender, receiver = receiver, sender


def material(scene, req):
    if (req.seller_id, req.buyer_id) not in scene.allowed_links["supplier_manufacturer"]:
        raise ValueError("Disconnected pair")
    rules = Rules(**{k:scene.config[k] for k in Rules.model_fields})

    def local(key):
        agent = scene.agents[key]
        return Policy(agent, scene.utility_weights[agent.role], rules)

    return negotiate(req, local(req.seller_id), local(req.buyer_id))


if __name__ == "__main__":
    import sys
    from .scenarios import load
    request = Request(seller_id="S3", buyer_id="M1", quantity=60, earliest_day=1, latest_day=3)
    for message in material(load(*sys.argv[1:]), request):
        print(message.model_dump_json())
