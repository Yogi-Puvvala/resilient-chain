"""Run fixture comparisons at matched simulation revisions, without a server."""
import json
from dataclasses import asdict
from time import perf_counter
from uuid import uuid4

from .live import Command, Session
from .scenarios import catalog, load


def compare(name):
    scene = load(name)
    session = Session(scene)

    def command(action, **fields):
        cmd = Command(command_id=uuid4().hex,expected_revision=session.revision,**fields)
        response = session.mutate(action,cmd)
        if not isinstance(response,dict):
            raise RuntimeError(f"Failed simulation command: {action}")
        return response

    start = perf_counter()
    command("start")
    while session.status!="COMPLETED":
        command("step",max_events=50)
    initial_ms = (perf_counter()-start)*1000
    if scene.demo_shock:
        command("disruptions",disruptions=scene.demo_shock)
        while session.status!="COMPLETED":
            command("step",max_events=50)
    metrics = session.metrics()
    result = command("benchmark",snapshot="current")
    state = session.ledger.snapshot()
    active = [asdict(b) for b in state["bundles"] if b.status=="COMMITTED"]
    deals = [asdict(a) for a in state["agreements"] if a.status=="COMMITTED"]
    return dict(negotiated_bundles=active,negotiated_agreements=deals,scenario_id=name,changes=scene.demo_shock,initial_planning_ms=initial_ms,
                snapshots=session.history,negotiated=metrics,benchmark=result)


if __name__ == "__main__":
    import sys
    names = sys.argv[1:] or [s["scenario_id"] for s in catalog()["scenarios"]]
    print(json.dumps([compare(name) for name in names],indent=2,allow_nan=False))
