"""Fail the image build if the compiled UI or actual CBC executable is missing."""
from pathlib import Path

from .optimizer import benchmark
from .scenarios import load


def verify():
    dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if not (dist/"index.html").is_file() or not list((dist/"assets").glob("*.js")):
        raise RuntimeError("Build frontend/dist before starting the service")
    result = benchmark(load("normal"),"preflight",0)
    metrics = result["metrics"]
    if (result["solver_status"]!="OPTIMAL" or
            metrics["planned_fulfillment_units"]!=180 or
            metrics["total_system_cost_paise"]!=1828000 or metrics["constraint_violations"]):
        raise RuntimeError("Normal fixture failed CBC release checks")
    print("UI present. CBC verified 180 planned units and 1828000 paise.")


if __name__ == "__main__":
    verify()
