"""Demand-led selection uses only advertised prices, links and remaining units."""
import json
from collections import Counter
from dataclasses import asdict
from itertools import product
from uuid import uuid4

from .ledger import Ledger, Path, Refused
from .scenarios import load


def plan(scene):
    ledger = Ledger(scene)
    public = ledger.public()

    def ranked(role):
        return sorted((k for k in public if public[k][0] == role),
                      key=lambda k:(public[k][2], k))

    demand = sum(public[k][1] for k in ranked("RETAILER"))
    paths = [Path(s,m,l,r) for r,m,s,l in product(
        ranked("RETAILER"), ranked("MANUFACTURER"), ranked("SUPPLIER"), ranked("LOGISTICS"))
        if Path(s,m,l,r).valid(scene.allowed_links) and ledger.fits_window(Path(s,m,l,r))]
    cap = min(2, scene.config["max_attempts_per_partner_per_pass"])
    episode = ledger.simulation_id
    ledger._emit(episode, "SIMULATION_STARTED", {"scenario_id":scene.scenario_id})
    reason = "NO_ALTERNATIVE"
    for _ in range(min(5, scene.config["max_recovery_passes"])):
        attempts = Counter()
        progress = False
        for path in paths:
            public = ledger.public()
            qty = min(public[k][1] for k in path.ids)
            s,m,l,r = path.ids
            pairs = [(s,m),(m,r),(l,m)]
            while qty and all(attempts[p] < cap for p in pairs):
                attempts.update(pairs)
                try:
                    bid = uuid4().hex
                    bundle = ledger.attempt(bid, path, qty)
                except Refused as exc:
                    reason = str(exc)
                    break
                if bundle:
                    progress = True
                    break
                qty = ledger.retry_quantity(bid) or qty // 2
            if reason == "EVENT_LIMIT":
                break
        if not progress or reason == "EVENT_LIMIT":
            break
    remaining = ledger.public()
    shortage = sum(remaining[r][1] for r in ranked("RETAILER"))
    ledger._emit(episode, "SIMULATION_COMPLETED", dict(
        planned_fulfillment_units=demand-shortage,
        unfulfilled_units=shortage, reason_code=reason if shortage else "DEMAND_MET"))
    return ledger


if __name__ == "__main__":
    import sys
    result = plan(load(*sys.argv[1:])).snapshot()
    print(json.dumps(dict(bundles=[asdict(b) for b in result["bundles"]],
                          events=result["events"]), indent=2))
