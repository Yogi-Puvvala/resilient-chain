"""One allocation audit and metric definition for both information models."""
from collections import Counter
from dataclasses import dataclass

from .ledger import Path, UNITS


@dataclass(frozen=True)
class Allocation(Path):
    quantity: int
    delivery_day: int
    material_price_paise: int
    product_price_paise: int
    transport_price_paise: int


def ratio(a, b, scale=1):
    return scale*a/b if b else None


def jain(fractions):
    return ratio(sum(fractions)**2, len(fractions)*sum(x*x for x in fractions))


def summarize(scene, rows, simulation_id, revision):
    used, paid = Counter(), Counter()
    units = cost = days = late = violations = 0
    for row in rows:
        s,m,l,r = (scene.agents[k] for k in row.ids)
        q = row.quantity
        if type(q) is not int or q <= 0:
            raise ValueError("Invalid allocation quantity")
        raw, product, freight = row.material_price_paise, row.product_price_paise, row.transport_price_paise
        # Existing fixed agreements survive operating cost changes. Admission
        # margins are checked at signing, not retroactively on those agreements.
        checks = (row.valid(scene.allowed_links),
                  s.lead_time_days+m.production_days+l.transit_days <= row.delivery_day <= r.deadline_days,
                  s.sell_min_paise <= raw <= m.material_buy_max_paise,
                  m.sell_min_paise <= product <= r.buy_max_paise,
                  l.sell_min_paise <= freight <= m.transport_buy_max_paise)
        violations += checks.count(False)
        for key in row.ids:
            used[key] += q
        paid[m.agent_id] += raw*q
        paid[r.agent_id] += product*q
        units += q
        cost += q*(s.unit_cost_paise+m.unit_conversion_cost_paise+l.unit_cost_paise)
        days += row.delivery_day*q
        late += max(0,row.delivery_day-r.deadline_days)*q

    retailers, fractions = [], []
    demand = procurement = 0
    for k,a in scene.agents.items():
        violations += used[k] > getattr(a, UNITS[a.role])
        if a.role == "MANUFACTURER":
            procurement += paid[k]
            violations += paid[k] > a.procurement_budget_paise
        if a.role == "RETAILER":
            violations += paid[k] > a.purchase_budget_paise
            demand += a.demand_units
            if a.demand_units:
                fractions.append(used[k]/a.demand_units)
            retailers.append(dict(agent_id=k,demand_units=a.demand_units,fulfilled_units=used[k]))
    return dict(simulation_id=simulation_id, revision=revision, demand_units=demand,
                planned_fulfillment_units=units, unfulfilled_units=demand-units,
                fulfillment_rate=ratio(units,demand,100), total_system_cost_paise=cost,
                procurement_spending_paise=procurement, cost_per_fulfilled_unit_paise=ratio(cost,units),
                retailer_fairness_index=jain(fractions), retailer_fulfillment=retailers,
                average_delivery_day=ratio(days,units), average_delay_days=ratio(late,units),
                average_satisfaction=None, satisfaction_coverage=None,
                negotiation_success_rate=None, average_rounds=None, fallback_rate=None,
                fallback_count=None, replanning_time_ms=None, agreement_preservation_rate=None,
                constraint_violations=violations)


def negotiated(ledger, revision=0, *, staged=None, cursor=None, elapsed=None, prior=None):
    source = staged or vars(ledger)
    rows = []
    scores, weights = Counter(), Counter()
    active = set()
    for b in source["_bundles"].values():
        if b.status != "COMMITTED":
            continue
        active.add(b.bundle_id)
        deals = [source["_agreements"][key] for key in (
            b.material_agreement_id,b.product_agreement_id,b.transport_agreement_id)]
        if any(a.status!="COMMITTED" or a.quantity!=b.quantity or a.bundle_id!=b.bundle_id for a in deals):
            raise ValueError("Broken bundle")
        rows.append(Allocation(*b.ids,b.quantity,b.delivery_day,*(a.unit_price_paise for a in deals)))
        for a in deals:
            for k,u in ledger._utilities[a.negotiation_id].items():
                scores[k] += a.quantity*u
                weights[k] += a.quantity
    metrics = summarize(ledger._scene,rows,ledger.simulation_id,revision)
    events = ledger._events[:cursor]
    start = next((i for i in range(len(events)-1,-1,-1)
                  if events[i]["type"]=="RECOVERY_STARTED"),0)
    ended, fallback = set(),set()
    rounds = Counter()
    for event in events[start:]:
        kind, nid = event["type"],event["negotiation_id"]
        if kind in ("OFFER_ACCEPTED","OFFER_REJECTED","NEGOTIATION_EXPIRED"):
            ended.add(nid)
        if kind in ("OFFER_CREATED","COUNTER_OFFER_CREATED"):
            rounds[nid] += 1
        if kind=="FALLBACK_TRIGGERED":
            fallback.add(nid)
    # Publication is atomic even while the client reads individual notifications.
    committed = ended.intersection(a.negotiation_id for a in source["_agreements"].values())
    metrics.update(average_satisfaction=ratio(sum(scores[k]/weights[k] for k in weights),len(weights)),
                   satisfaction_coverage=ratio(len(weights),len(ledger._scene.agents)),
                   negotiation_success_rate=ratio(len(committed),len(ended),100),
                   average_rounds=ratio(sum(rounds[n] for n in ended),len(ended)),
                   fallback_rate=ratio(len(fallback),len(ended),100),fallback_count=len(fallback),
                   agreement_preservation_rate=ratio(len(active & prior),len(prior),100) if prior else None,
                   replanning_time_ms=elapsed)
    return metrics
