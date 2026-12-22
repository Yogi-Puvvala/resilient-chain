"""Advance one atomic bundle attempt at each planning boundary."""
import json
from collections import Counter
from dataclasses import asdict
from itertools import product
from uuid import uuid4

from .ledger import Ledger, Path, Refused
from .scenarios import load
from .recovery import totals, disrupt


def episode(ledger, recovery=False):
    scene = ledger._scene
    public = ledger.public()
    def ranked(role):
        return sorted((k for k in public if public[k][0] == role),
                      key=lambda k:(public[k][2], k))

    paths = [Path(s,m,l,r) for r,m,s,l in product(
        ranked("RETAILER"), ranked("MANUFACTURER"), ranked("SUPPLIER"), ranked("LOGISTICS"))
        if Path(s,m,l,r).valid(scene.allowed_links) and ledger.fits_window(Path(s,m,l,r))]
    cap = min(2, scene.config["max_attempts_per_partner_per_pass"])
    root = ledger.simulation_id
    if not recovery:
        ledger._emit(root, "SIMULATION_STARTED", {"scenario_id":scene.scenario_id})
        yield
    reason = "NO_ALTERNATIVE"
    failed = set()
    count = terminated = 0
    for _ in range(min(5, scene.config["max_recovery_passes"])):
        attempts = Counter()
        progress = False
        for path in paths:
            if path in failed:
                continue
            public = ledger.public()
            qty = min(public[k][1] for k in path.ids)
            s,m,l,r = path.ids
            pairs = [(s,m),(m,r),(l,m)]
            primary = True
            while qty and all(attempts[p] < cap for p in pairs):
                attempts.update(pairs)
                bid = uuid4().hex
                start = len(ledger._events)
                try:
                    bundle = ledger.attempt(bid, path, qty)
                except Refused as exc:
                    reason = str(exc)
                    break
                sessions = [e for e in ledger._events[start:] if e["type"]=="REQUEST_CREATED"]
                terminated += len(sessions)
                if bundle:
                    progress = True
                    yield
                    break
                reduced = ledger.retry_quantity(bid) or qty // 2
                if primary:
                    count += 1
                    retry = reduced and all(attempts[p]<cap for p in pairs)
                    ledger._emit(bid,"FALLBACK_TRIGGERED",dict(
                        reason_code=ledger._events[-1]["payload"]["reason_code"],
                        action="REDUCE_QUANTITY" if retry else "SEARCH_ALTERNATIVE",
                        requested_units=qty),sessions[-1]["negotiation_id"])
                primary = False
                qty = reduced
                failed.add(path)
                yield
            if reason == "EVENT_LIMIT":
                break
        if reason == "EVENT_LIMIT" or not totals(ledger)["unfulfilled_units"]:
            break
        if not progress and not attempts:
            break
    result = totals(ledger)
    result.update(reason_code=reason if result["unfulfilled_units"] else "DEMAND_MET",
                  fallback_count=count, terminated_sessions=terminated,
                  fallback_rate=100*count/terminated if terminated else None)
    ledger.snapshots.append(dict(name="AFTER_RECOVERY" if recovery else "INITIAL_PLAN",**result))
    if recovery:
        ledger._emit(root,"RECOVERY_COMPLETED",result.copy())
    ledger._emit(root,"METRICS_UPDATED",result.copy())
    ledger._emit(root,"SIMULATION_COMPLETED",result)


def plan(scene):
    ledger = Ledger(scene)
    for _ in episode(ledger):
        pass
    return ledger


if __name__ == "__main__":
    import sys
    args = sys.argv[1:]
    scene = load(*[a for a in args if a!="--shock"])
    ledger = plan(scene)
    if "--shock" in args:
        disrupt(ledger,scene.demo_shock)
    result = ledger.snapshot()
    print(json.dumps(dict(bundles=[asdict(b) for b in result["bundles"]],
                          snapshots=ledger.snapshots, events=result["events"]),indent=2))
