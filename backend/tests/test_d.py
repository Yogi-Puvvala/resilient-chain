import asyncio
from collections import Counter

import httpx
import pytest

from app import optimizer
from app.main import app
from app.metrics import jain, negotiated
from app.planner import load, plan, disrupt


@pytest.mark.parametrize("name,units,cost",[
    ("normal",180,1828000),("combined_shock",160,1740000),
    ("supplier_shortage",180,1948000),("deadlock",0,0),("demand_surge",220,None)])
def test_oracles(name,units,cost):
    scene=load(name)
    ledger=plan(scene)
    if scene.demo_shock:
        disrupt(ledger,scene.demo_shock)
    before=ledger.snapshot()
    inputs=ledger._scene.model_dump()
    result=optimizer.benchmark(ledger._scene,ledger.simulation_id,7)
    assert result["solver_status"]==result["stage1_status"]==result["stage2_status"]=="OPTIMAL"
    assert ledger.snapshot()==before and inputs==ledger._scene.model_dump()
    central=result["metrics"]
    local=negotiated(ledger,7)
    assert central["planned_fulfillment_units"]==units
    assert local["planned_fulfillment_units"]<=units
    assert central["constraint_violations"]==local["constraint_violations"]==0
    if cost is not None:
        assert central["total_system_cost_paise"]==cost
    used,paid=Counter(),Counter()
    total=0
    agents=ledger._scene.agents
    for row in result["allocations"]:
        q=row["quantity"]
        assert type(q) is int and q>0
        s,m,l,r=[agents[row[k+"_id"]] for k in ("supplier","manufacturer","logistics","retailer")]
        for a in (s,m,l,r):
            used[a.agent_id]+=q
        paid[m.agent_id]+=q*s.benchmark_material_price_paise
        paid[r.agent_id]+=q*m.benchmark_product_price_paise
        total+=q*(s.unit_cost_paise+m.unit_conversion_cost_paise+l.unit_cost_paise)
        assert row["delivery_day"]==s.lead_time_days+m.production_days+l.transit_days<=r.deadline_days
        assert m.benchmark_product_price_paise >= (s.benchmark_material_price_paise+
                l.benchmark_transport_price_paise+m.unit_conversion_cost_paise+m.min_margin_paise)
    assert total==central["total_system_cost_paise"]
    fractions=[]
    for key,a in agents.items():
        if a.role=="RETAILER":
            assert used[key]<=a.demand_units and paid[key]<=a.purchase_budget_paise
            fractions.append(used[key]/a.demand_units)
        elif a.role=="MANUFACTURER":
            assert paid[key]<=a.procurement_budget_paise and used[key]<=a.production_capacity_units
        elif a.role=="SUPPLIER":
            assert used[key]<=a.stock_units
        else:
            assert used[key]<=a.transport_capacity_units
    if units:
        assert central["retailer_fairness_index"]==pytest.approx(
            sum(fractions)**2/(2*sum(x*x for x in fractions)))
        assert 0<=local["average_satisfaction"]<=1
        assert central["average_satisfaction"] is None
    else:
        assert local["fallback_rate"]==25
        assert central["retailer_fairness_index"] is None
        assert central["cost_per_fulfilled_unit_paise"] is None


def test_zero():
    scene=load()
    for k in ("R1","R2"):
        scene.agents[k]=scene.agents[k].model_copy(update={"demand_units":0})
    for m in (negotiated(plan(scene)),optimizer.benchmark(scene,"zero",0)["metrics"]):
        for field in ("fulfillment_rate","average_delay_days","retailer_fairness_index",
                      "average_delivery_day","cost_per_fulfilled_unit_paise","fallback_rate"):
            assert m[field] is None
    assert jain([1,.75])==pytest.approx(.98)


@pytest.mark.parametrize("key,field,value,expected",[
    ("M1","procurement_budget_paise",19999,1),("R1","purchase_budget_paise",37999,1),
    ("M1","min_margin_paise",5301,0),("S1","lead_time_days",4,0),
    ("L1","sell_min_paise",1201,0),("R1","buy_max_paise",18999,0)])
def test_one_path(key,field,value,expected):
    scene=load()
    scene.allowed_links={k:v[:1] for k,v in scene.allowed_links.items()}
    scene.agents[key]=scene.agents[key].model_copy(update={field:value})
    result=optimizer.benchmark(scene,"test",1)
    assert result["solver_status"]=="OPTIMAL"
    assert result["metrics"]["planned_fulfillment_units"]==expected


def test_timeout(monkeypatch):
    monkeypatch.setattr(optimizer,"solve_stage",lambda *args:"TIMEOUT")
    result=optimizer.benchmark(load(),"test",1)
    assert result["solver_status"]=="TIMEOUT" and result["stage2_status"] is None
    assert result["allocations"]==[] and result["metrics"] is None


def test_partial(monkeypatch):
    original=optimizer.solve_stage
    calls=[]
    def stop_second(problem,seconds):
        calls.append(1)
        return original(problem,seconds) if len(calls)==1 else "TIMEOUT"
    monkeypatch.setattr(optimizer,"solve_stage",stop_second)
    result=optimizer.benchmark(load(),"test",1)
    assert result["stage2_status"]=="TIMEOUT" and result["solver_status"]=="FEASIBLE_NOT_PROVEN"
    assert result["metrics"]["planned_fulfillment_units"]==180


def test_api():
    async def check():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://app") as c:
            base="/api/v1/simulations"
            state=(await c.post(base,json={"scenario_id":"normal"})).json()
            url=base+"/"+state["simulation_id"]
            assert (await c.get(url+"/metrics")).status_code==401
            c.headers["Authorization"]="Bearer "+state["session_token"]
            assert (await c.get(url+"/benchmark")).json()=={"result":None}
            async def send(action,**extra):
                nonlocal state
                rev=state["revision"]
                body=dict(expected_revision=rev,command_id=action+str(rev),**extra)
                resp=await c.post(url+"/"+action,json=body)
                assert resp.status_code==200,resp.text
                if action=="benchmark":
                    assert (await c.post(url+"/"+action,json=body)).json()==resp.json()
                    assert (await c.get(url)).json()==state
                    return resp.json()
                state=resp.json()
                state.pop("processed_events",None)
            await send("start")
            await send("step",max_events=5)
            assert (await c.get(url+"/metrics")).json()["planned_fulfillment_units"]==0
            while state["status"]!="COMPLETED":
                await send("step",max_events=50)
            before=(await c.get(url+"/agreements")).json()
            initial=await send("benchmark",snapshot="current")
            assert initial["metrics"]["planned_fulfillment_units"]==180
            assert before==(await c.get(url+"/agreements")).json()
            await send("disruptions",disruptions=load("combined_shock").demo_shock)
            stale=(await c.get(url+"/benchmark")).json()["result"]
            assert stale["revision"]!=state["revision"] and "Stale" in stale["limitations"][-1]
            while state["status"]!="COMPLETED":
                await send("step",max_events=50)
            result=await send("benchmark",snapshot="current")
            metrics=(await c.get(url+"/metrics")).json()
            assert metrics["revision"]==result["revision"]==result["metrics"]["revision"]
            assert [a["metrics"]["planned_fulfillment_units"] for a in metrics["snapshots"]]==[180,80,160]
            assert metrics["agreement_preservation_rate"]==75
            assert metrics["replanning_time_ms"]>0 and metrics["negotiation_success_rate"]==100
            assert result["metrics"]["total_system_cost_paise"]==1740000
            await send("reset")
            assert (await c.get(url+"/benchmark")).json()=={"result":None}
    asyncio.run(check())


def test_first_atomic_commit():
    from app.live import Session, Command
    s=Session(load())
    s.mutate("start",Command(command_id="s",expected_revision=0))
    for i in range(1,51):
        s.mutate("step",Command(command_id=str(i),expected_revision=i))
        current=s.metrics()
        if current["planned_fulfillment_units"]:
            assert current["negotiation_success_rate"]==100
            return
    pytest.fail("Missing first bundle")


def test_cbc_status_requires_proof(monkeypatch):
    lp=optimizer.lp
    class Interrupted:
        status=lp.LpStatusOptimal
        sol_status=lp.LpSolutionIntegerFeasible
        def solve(self,solver):
            pass
    assert optimizer.solve_stage(Interrupted(),5)=="FEASIBLE_NOT_PROVEN"


def test_bad_incumbent(monkeypatch):
    def invalid(problem,seconds):
        for x in problem.variables():
            x.varValue=10000
        return "FEASIBLE_NOT_PROVEN"
    monkeypatch.setattr(optimizer,"solve_stage",invalid)
    result=optimizer.benchmark(load(),"test",0)
    assert result["solver_status"]=="ERROR"
    assert not result["allocations"] and result["metrics"] is None
