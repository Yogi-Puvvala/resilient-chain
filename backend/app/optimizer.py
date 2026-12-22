"""Full-information path MILP. Never accepts the commercial ledger."""
from dataclasses import asdict, replace
from itertools import product
from time import perf_counter
from uuid import uuid4

import pulp as lp

from .ledger import UNITS
from .metrics import Allocation, summarize


def paths(scene):
    def group(role):
        return sorted((a for a in scene.agents.values() if a.role==role),key=lambda a:a.agent_id)

    for s,m,l,r in product(*(group(role) for role in UNITS)):
        raw = s.benchmark_material_price_paise
        price = m.benchmark_product_price_paise
        freight = l.benchmark_transport_price_paise
        day = s.lead_time_days+m.production_days+l.transit_days
        path = Allocation(s.agent_id,m.agent_id,l.agent_id,r.agent_id,0,day,raw,price,freight)
        if (path.valid(scene.allowed_links) and day<=r.deadline_days
                and max(s.sell_min_paise,s.unit_cost_paise)<=raw<=m.material_buy_max_paise
                and max(l.sell_min_paise,l.unit_cost_paise)<=freight<=m.transport_buy_max_paise
                and m.sell_min_paise<=price<=r.buy_max_paise
                and price>=raw+freight+m.unit_conversion_cost_paise+m.min_margin_paise):
            yield path, s.unit_cost_paise+m.unit_conversion_cost_paise+l.unit_cost_paise


def solve_stage(problem, seconds):
    solver = lp.PULP_CBC_CMD(msg=False,timeLimit=seconds,threads=1)
    if not solver.available():
        return "ERROR"
    problem.solve(solver)
    # CBC can label a time-limited integer incumbent Optimal at the problem
    # level. Require the solution-level proof separately.
    if problem.status == lp.LpStatusOptimal and problem.sol_status == lp.LpSolutionOptimal:
        return "OPTIMAL"
    if problem.status == lp.LpStatusInfeasible:
        return "INFEASIBLE"
    if problem.sol_status == lp.LpSolutionIntegerFeasible:
        return "FEASIBLE_NOT_PROVEN"
    return "TIMEOUT" if problem.status == lp.LpStatusNotSolved else "ERROR"


def benchmark(scene, simulation_id, revision, *, seconds=5):
    start = perf_counter()
    snapshot = scene.model_copy(deep=True)
    model = lp.LpProblem("resilient_chain",lp.LpMinimize)
    eligible = list(paths(snapshot))
    variables = {p:lp.LpVariable(f"x{i}",lowBound=0,cat=lp.LpInteger)
                 for i,(p,_) in enumerate(eligible)}
    shortage = []
    for k,a in snapshot.agents.items():
        flow = {p:x for p,x in variables.items() if k in p.ids}
        used = lp.lpSum(flow.values())
        if a.role=="RETAILER":
            missing = lp.LpVariable(f"u{len(shortage)}",lowBound=0,cat=lp.LpInteger)
            shortage.append(missing)
            model += used+missing == a.demand_units
            model += lp.lpSum(x*p.product_price_paise for p,x in flow.items()) <= a.purchase_budget_paise
        else:
            model += used <= getattr(a,UNITS[a.role])
            if a.role=="MANUFACTURER":
                model += lp.lpSum(x*p.material_price_paise for p,x in flow.items()) <= a.procurement_budget_paise
    objective = lp.lpSum(shortage)
    model.setObjective(objective)
    result = dict(benchmark_id=uuid4().hex,simulation_id=simulation_id,revision=revision,
                  information_model="FULL_INFORMATION_FIXED_PRICES",stage1_status=None,
                  stage2_status=None,allocations=[],metrics=None,
                  limitations=["Fixed fixture transfer prices. Fairness is measured, not optimized.",
                               "Full resource totals and private feasibility constraints are available to CBC."])
    stage = "stage1_status"
    optimum = None
    try:
        for stage in ("stage1_status","stage2_status"):
            status = solve_stage(model,seconds)
            result[stage] = status
            if status not in ("OPTIMAL","FEASIBLE_NOT_PROVEN"):
                break
            rows = []
            for p,x in variables.items():
                value = x.value()
                if value is None or value<0 or abs(value-round(value))>1e-6:
                    raise ValueError("Nonintegral allocation")
                if value:
                    rows.append(replace(p,quantity=round(value)))
            metrics = summarize(snapshot,rows,simulation_id,revision)
            if metrics["constraint_violations"] or (optimum is not None and
                    metrics["unfulfilled_units"]!=optimum):
                raise ValueError("Inconsistent incumbent")
            if stage=="stage1_status":
                optimum = metrics["unfulfilled_units"]
                if abs(lp.value(objective)-optimum)>1e-6:
                    raise ValueError("Inconsistent shortage")
            result.update(allocations=[asdict(row) for row in rows],metrics=metrics)
            if stage=="stage2_status" or status!="OPTIMAL":
                break
            model += objective == optimum
            model.setObjective(lp.lpSum(cost*variables[p] for p,cost in eligible))
    except (lp.PulpError,OSError,ValueError,TypeError,OverflowError):
        status = result[stage] = "ERROR"
    if status!="OPTIMAL":
        if result["metrics"] is not None:
            status = "FEASIBLE_NOT_PROVEN"
            result["limitations"].append("Validated incumbent only. Both objectives were not proven.")
        else:
            result["limitations"].append("No validated incumbent available.")
    result.update(solver_status=status,runtime_ms=(perf_counter()-start)*1000)
    return result
