"""Apply a validated batch at a bundle boundary under the simulation lock."""
from collections import Counter
from dataclasses import replace
from uuid import uuid4

from .ledger import UNITS, Refused
from .scenarios import FIELDS


def totals(ledger):
    served = Counter()
    for b in ledger._bundles.values():
        if b.status == "COMMITTED":
            served[b.retailer_id] += b.quantity
    demand = sum(a.demand_units for a in ledger._scene.agents.values() if a.role=="RETAILER")
    return dict(demand_units=demand, planned_fulfillment_units=sum(served.values()),
                unfulfilled_units=demand-sum(served.values()))


def validate(scene, changes):
    if not isinstance(changes, list) or not 1 <= len(changes) <= 64:
        raise ValueError("Invalid batch size")
    updated = scene.model_copy(deep=True)
    seen = set()
    for item in changes:
        if not isinstance(item, dict) or set(item) != {"agent_id","type","new_value"}:
            raise ValueError("Invalid change")
        key, kind, value = item["agent_id"], item["type"], item["new_value"]
        if not isinstance(key,str) or not isinstance(kind,str) or type(value)!=int or value<0:
            raise ValueError("Invalid change")
        a = updated.agents.get(key)
        if not a or a.role not in FIELDS.get(kind,{}) or (key,kind) in seen:
            raise ValueError("Duplicate or incompatible change")
        seen.add((key,kind))
        field = FIELDS[kind][a.role]
        updated.agents[key] = a.model_copy(update={field:value})
    return updated


def unsupported(ledger, scene):
    active = [b for b in reversed(ledger._bundles.values()) if b.status=="COMMITTED"]
    used = Counter()
    impacted = {}
    for b in active:
        s,m,l,r = (scene.agents[k] for k in b.ids)
        raw = ledger._agreements[b.material_agreement_id]
        ship = ledger._agreements[b.transport_agreement_id]
        if (raw.delivery_day < s.lead_time_days or
            raw.delivery_day+m.production_days+l.transit_days > ship.delivery_day or
            b.delivery_day > r.deadline_days):
            impacted[b.bundle_id] = "DEADLINE_INFEASIBLE"
        else:
            for k in b.ids:
                used[k] += b.quantity
    # Process the tightest resource first so shared losses count only once.
    excess = {k:used[k]-getattr(a,UNITS[a.role]) for k,a in scene.agents.items()}
    support = Counter(k for b in active if b.bundle_id not in impacted for k in b.ids)
    for k in sorted(excess,key=lambda x:(support[x],-excess[x],x)):
        for b in active:
            if excess[k] <= 0:
                break
            if k in b.ids and b.bundle_id not in impacted:
                impacted[b.bundle_id] = "CAPACITY_UNAVAILABLE"
                for owner in b.ids:
                    excess[owner] -= b.quantity
    return impacted


def invalidate(ledger, changes):
    with ledger.lock:
        scene = validate(ledger._scene, changes)
        impacted = unsupported(ledger, scene)
        budget = min(5000, scene.config["max_events_per_episode"])
        if len(changes)+12*len(impacted)+3 > budget:
            raise Refused("EVENT_LIMIT")
        ledger.limit = len(ledger._events)+budget
        ledger.snapshots.append(dict(name="BEFORE_SHOCK", **totals(ledger)))
        ledger._scene = scene
        batch = uuid4().hex
        ids = []
        ledger.prior = {}
        ledger.cause = None
        for item in changes:
            did = uuid4().hex
            ids.append(did)
            public = dict(item, disruption_id=did)
            if item["type"]=="COST_CHANGE":
                del public["new_value"]
            ledger._emit(batch, "DISRUPTION_APPLIED", public)
        ledger.cause = ledger._events[-1]["event_id"]
        affected = {i["agent_id"] for i in changes}
        for bid,reason in impacted.items():
            b = ledger._bundles[bid]
            affected.update(b.ids)
            ledger.prior.setdefault(b.retailer_id,[]).append([bid,b.quantity])
            ledger._bundles[bid] = replace(b,status="AT_RISK")
            for aid in (b.material_agreement_id,b.transport_agreement_id,b.product_agreement_id):
                a = ledger._agreements[aid]
                ledger._agreements[aid] = replace(a,status="AT_RISK")
                ledger._emit(bid,"AGREEMENT_AT_RISK",dict(agreement_id=aid,bundle_id=bid,
                    type=a.type,reason_code=reason,disruption_ids=ids),a.negotiation_id)
            ledger.cancel(bid)
        after = totals(ledger)
        ledger.snapshots.append(dict(name="AFTER_SHOCK",**after))
        ledger._emit(batch,"RECOVERY_STARTED",dict(disruption_ids=ids,
                     affected_bundle_ids=list(impacted), **after))
        ledger.cause = ledger._events[-1]["event_id"]
        return dict(disruption_ids=ids, affected_agent_ids=sorted(affected))


def disrupt(ledger, changes):
    from .planner import episode
    with ledger.lock:
        invalidate(ledger, changes)
        for _ in episode(ledger, recovery=True):
            pass
        return ledger
