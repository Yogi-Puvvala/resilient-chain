import asyncio
import json
from collections import Counter

import httpx
import pytest

from app.main import app
from app.planner import load, plan
from app.recovery import disrupt, totals


def change(kind="STOCK_CHANGE", key="S1", value=40):
    return dict(type=kind,agent_id=key,new_value=value)


@pytest.mark.parametrize("name,middle,end",[
    ("combined_shock",80,160),("supplier_shortage",80,180),("demand_surge",180,220)])
def test_cascade(name,middle,end):
    scene=load(name)
    l=plan(scene)
    old=l.snapshot()["bundles"]
    disrupt(l,scene.demo_shock)
    assert [a["planned_fulfillment_units"] for a in l.snapshots]==[180,180,middle,end]
    state=l.snapshot()
    assert all(l._bundles[b.bundle_id]==b for b in old[1:])
    assert all(row[1]>=0 for row in l.public().values())
    assert sum(b.quantity for b in state["bundles"] if b.status=="COMMITTED")==end
    events=state["events"]
    assert [e["sequence"] for e in events]==list(range(1,len(events)+1))
    if name!="demand_surge":
        risk=[e for e in events if e["type"]=="AGREEMENT_AT_RISK"]
        assert {e["payload"]["type"] for e in risk}=={"MATERIAL","PRODUCT","TRANSPORT"}
        assert all(e["causation_id"] for e in risk)
        assert max(e["sequence"] for e in events if e["type"]=="DISRUPTION_APPLIED")<risk[0]["sequence"]
        assert sum(e["type"]=="RESOURCE_RELEASED" for e in events)==6
        assert all(b.prior_bundle_id==old[0].bundle_id for b in state["bundles"][4:])
        assert not l.cancel(old[0].bundle_id)
        assert any(e["type"]=="OFFER_ACCEPTED" and e["sequence"]>risk[-1]["sequence"] for e in events)
    assert all(r.status=="RELEASED" or l._bundles[r.bundle_id].status=="COMMITTED"
               for r in state["reservations"])


@pytest.mark.parametrize("bad",[change(),change(value=-1),change(value=True),
    change(key="L1"),change(key="unknown"),change("BAD"),{},change(value=1.5)])
def test_atomic(bad):
    l=plan(load())
    before=l.snapshot()
    with pytest.raises(ValueError):
        disrupt(l,[change(),bad])
    assert l.snapshot()==before and l._scene.agents["S1"].stock_units==100


@pytest.mark.parametrize("kind,key,value,bound",[
    ("CAPACITY_CHANGE","M1",0,100),("CAPACITY_CHANGE","L1",0,100),
    ("DELIVERY_DELAY","S1",10,140),("DELIVERY_DELAY","M1",10,100),
    ("DELIVERY_DELAY","L1",10,100),("DEMAND_CHANGE","R1",0,80)])
def test_individual(kind,key,value,bound):
    l=disrupt(plan(load()),[change(kind,key,value)])
    assert totals(l)["planned_fulfillment_units"]==bound
    assert all(row[1]>=0 for row in l.public().values())


def test_cost_and_repeat():
    l=plan(load())
    before=l.snapshot()["agreements"]
    disrupt(l,[change("COST_CHANGE","S1",33333)])
    assert l.snapshot()["agreements"]==before
    assert "33333" not in json.dumps(l._events)
    disrupt(l,[change()])
    assert all(b.supplier_id!="S1" for b in l._bundles.values() if b.status=="COMMITTED")
    assert totals(l)["planned_fulfillment_units"]<=140
    assert sum(e["type"]=="FALLBACK_TRIGGERED" for e in l._events)>0


def test_fallback():
    l=plan(load("deadlock"))
    events=l.snapshot()["events"]
    failures=[e["negotiation_id"] for e in events if e["type"]=="FALLBACK_TRIGGERED"]
    assert 0<len(failures)==len(set(failures))
    assert l.snapshots[-1]["fallback_rate"]==100*len(failures)/sum(
        e["type"]=="REQUEST_CREATED" for e in events)
    assert not l._reservations and len(events)<=5000


def test_impossible_and_restore():
    l=plan(load())
    disrupt(l,[change("CAPACITY_CHANGE",k,0) for k in ("L1","L2")])
    assert totals(l)["unfulfilled_units"]==180
    assert l.snapshots[-1]["fallback_rate"] is None
    disrupt(l,[change("CAPACITY_CHANGE","L1",140)])
    assert totals(l)["planned_fulfillment_units"]==140


@pytest.mark.parametrize("steps",[2,5,17,19,50])
def test_live(steps):
    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://app") as c:
            url="/api/v1/simulations"
            data=(await c.post(url,json={"scenario_id":"normal"})).json()
            url+="/"+data["simulation_id"]
            assert (await c.get(url)).status_code==401
            c.headers["Authorization"]="Bearer "+data["session_token"]
            rev=0
            async def send(action,**fields):
                nonlocal rev
                body=dict(command_id=str(rev),expected_revision=rev,**fields)
                response=await c.post(url+"/"+action,json=body)
                assert response.status_code==200,response.text
                result=response.json()
                rev+=1
                assert result["revision"]==rev
                assert (await c.post(url+"/"+action,json=body)).json()==result
                return result
            await send("start")
            state=await send("step",max_events=steps)
            assert state["processed_events"]==steps
            await send("pause")
            assert (await c.post(url+"/step",json={"command_id":"stale","expected_revision":0})).status_code==409
            assert (await c.post(url+"/disruptions",json=dict(command_id="bad",expected_revision=rev,
                disruptions=[change(),change(key="M1")]))).status_code==422
            assert (await c.get(url)).json()["revision"]==rev
            state=await send("disruptions",disruptions=load("combined_shock").demo_shock)
            assert state["status"]=="REPLANNING"
            for _ in range(30):
                state=await send("step",max_events=20)
                if state["status"]=="COMPLETED":
                    break
            assert state["status"]=="COMPLETED"
            rows=(await c.get(url+"/agreements")).json()["bundles"]
            assert sum(b["quantity"] for b in rows if b["status"]=="COMMITTED")==160
            agents=(await c.get(url+"/agents")).json()["agents"]
            assert all(a["available_units"]>=0 and a["held_units"]==0 for a in agents)
            events=[]
            while True:
                page=(await c.get(url+"/events",params=dict(after=len(events),limit=13))).json()
                events.extend(page["events"])
                if not page["has_more"]:
                    break
            assert len(events)==state["latest_event_sequence"]
            assert [e["sequence"] for e in events]==list(range(1,len(events)+1))
            reserved=Counter(e["payload"]["reservation_id"] for e in events if e["type"]=="RESOURCE_RESERVED")
            released=Counter(e["payload"]["reservation_id"] for e in events if e["type"]=="RESOURCE_RELEASED")
            assert released<=reserved
            assert sum((reserved-released).values())==6*sum(b["status"]=="COMMITTED" for b in rows)
            reset=await send("reset")
            assert reset["latest_event_sequence"]>len(events)
            assert not (await c.get(url+"/agreements")).json()["bundles"]
    asyncio.run(run())


def test_every_initial_boundary():
    from app.live import Session
    from app.planner import episode
    scene=load("combined_shock")
    length=len(plan(scene).snapshot()["events"])
    for i in range(length+1):
        s=Session(scene)
        s.work=episode(s.ledger)
        s.status="RUNNING"
        s.step(i)
        s.shock(scene.demo_shock)
        for _ in range(100):
            s.step(50)
            if s.status=="COMPLETED":
                break
        l=s.ledger
        assert s.status=="COMPLETED"
        assert totals(l)["planned_fulfillment_units"]==160
        assert len(l._events)==s.cursor
        assert sum(e["type"]=="AGREEMENT_COMMITTED" for e in l._events)==len(l._agreements)
        assert len(set(e["event_id"] for e in l._events))==s.cursor


def test_session_isolation_and_conflict():
    from app.live import Command,Session
    scene=load()
    s,t=Session(scene),Session(scene)
    cmd=Command(command_id="1",expected_revision=0)
    s.mutate("start",cmd)
    assert s.mutate("pause",cmd).status_code==409
    s.mutate("disruptions",Command(command_id="2",expected_revision=1,disruptions=[change()]))
    assert s.ledger.public()["S1"][1]==40
    assert t.ledger.public()["S1"][1]==100 and t.revision==0
    assert s.ledger.simulation_id!=t.ledger.simulation_id
