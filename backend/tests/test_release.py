"""Release gates for the frozen HTTP contract and reproducible fixture decisions."""
import asyncio
import json

import httpx
import pytest

from app.main import app
from app.planner import load, plan, disrupt


def exercise(check):
    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                     base_url="http://localhost") as client:
            root = "/api/v1/simulations"
            response = await client.post(root, json={"scenario_id": "normal"})
            assert response.status_code == 201
            created = response.json()
            path = root + "/" + created["simulation_id"]
            token = created["session_token"]
            assert (await client.get(path+"/negotiations")).status_code == 401
            client.headers["Authorization"] = "Bearer "+token
            revision = 0

            async def send(action, **params):
                nonlocal revision
                body = dict(command_id=str(revision), expected_revision=revision, **params)
                result = await client.post(path+"/"+action, json=body)
                assert result.status_code == 200, result.text
                assert (await client.post(path+"/"+action, json=body)).json() == result.json()
                revision = result.json()["revision"]
                return result.json()

            await check(client, path, send)
    asyncio.run(run())


def test_negotiation_publication():
    async def check(client, path, send):
        async def read():
            response = await client.get(path+"/negotiations")
            assert response.status_code == 200
            return response.json()["negotiations"]

        assert await read() == []
        await send("start")
        await send("step", max_events=3)
        first, = await read()
        assert first["status"] == "OPEN" and first["round"] == 1
        assert first["current_offer_id"] and first["agreement_type"] == "PRODUCT"
        assert set(first) == {"negotiation_id","bundle_id","buyer_id","seller_id","agreement_type",
                              "status","round","max_rounds","current_offer_id","fallback_invoked"}
        await send("step", max_events=14)
        assert [x["status"] for x in await read()] == ["COMMITTED"]*3
        await send("step", max_events=50)
        await send("step", max_events=50)
        assert len(await read()) == 12
        for view in ("agents","events","agreements","metrics","negotiations"):
            response = await client.get(path+"/"+view)
            assert response.status_code == 200
            for field in ("session_token","sell_min_paise","buy_max_paise","unit_cost_paise",
                          "utility_weights","threshold_floor","procurement_budget_paise",
                          "purchase_budget_paise","unit_conversion_cost_paise"):
                assert '"'+field+'"' not in response.text
        await send("reset")
        assert await read() == []
    exercise(check)


def test_changed_command_payload():
    async def check(client, path, send):
        await send("start")
        await send("disruptions", disruptions=[
            {"agent_id":"S1","type":"STOCK_CHANGE","new_value":1}])
        changed = dict(command_id="1", expected_revision=1, disruptions=[
            {"agent_id":"S1","type":"STOCK_CHANGE","new_value":True}])
        assert (await client.post(path+"/disruptions",json=changed)).status_code == 409
        assert (await client.get(path)).json()["revision"] == 2
    exercise(check)


def test_interrupted_negotiation():
    async def check(client,path,send):
        await send("start")
        await send("step",max_events=3)
        await send("disruptions",disruptions=load("combined_shock").demo_shock)
        response=await client.get(path+"/negotiations")
        assert response.status_code==200
        row,=response.json()["negotiations"]
        assert row["status"]=="EXPIRED"
    exercise(check)


@pytest.mark.parametrize("scenario",["normal","supplier_shortage","combined_shock","demand_surge","deadlock"])
def test_business_replay(scenario):
    def replay():
        scene=load(scenario)
        ledger=plan(scene)
        if scene.demo_shock:
            disrupt(ledger,scene.demo_shock)
        state=ledger.snapshot()
        return ([(b.ids,b.quantity,b.delivery_day,b.status) for b in state["bundles"]],
                [(a.type,a.quantity,a.unit_price_paise,a.delivery_day,a.status)
                 for a in state["agreements"]],
                [(e["type"],e["sender_id"],e["receiver_id"],e["payload"].get("reason_code"))
                 for e in state["events"]])
    assert replay()==replay()


def test_release_limits():
    from app.live import solver_slots

    async def check(client,path,send):
        assert (await client.get(path)).headers["cache-control"]=="no-store"
        large=await client.post(path+"/start",json={"command_id":"x"*33000})
        assert large.status_code==413
        with solver_slots, solver_slots:
            response=await client.post(path+"/benchmark",json={
                "command_id":"busy","expected_revision":0,"snapshot":"current"})
            assert response.status_code==429
        assert (await client.get(path)).json()["revision"]==0
    exercise(check)


def test_dashboard_consistent_cursor():
    async def check(client,path,send):
        await send("start")
        state = await send("step",max_events=20)
        data = (await client.get(path+"/dashboard?limit=7")).json()
        assert data["state"]["revision"] == state["revision"] == data["metrics"]["revision"]
        assert data["has_more"] and data["next_cursor"]==7
        assert "session_token" not in json.dumps(data)
        for field in ("agreements","agents","bundles"):
            view = "agents" if field=="agents" else "agreements"
            assert data[field]==(await client.get(path+"/"+view)).json()[field]
        rest = (await client.get(path+"/dashboard?after=7")).json()
        assert rest["events"][0]["sequence"]==8 and not rest["has_more"]
        assert rest["next_cursor"]==state["latest_event_sequence"]
    exercise(check)


def test_parallel_demos():
    async def check():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                     base_url="http://localhost") as c:
            root="/api/v1/simulations"
            replies=await asyncio.gather(*(c.post(root+"/demo",json={}) for _ in range(10)))
            data=[r.json() for r in replies]
            assert len({x["session_token"] for x in data})==10
            assert len({x["state"]["simulation_id"] for x in data})==10
            for i,d in enumerate(data):
                sid=d["state"]["simulation_id"]
                assert d["metrics"]["simulation_id"]==d["result"]["simulation_id"]==sid
                assert d["result"]["metrics"]["simulation_id"]==sid
                assert d["metrics"]["planned_fulfillment_units"]==180
                url=root+"/"+sid
                wrong={"Authorization":"Bearer "+data[i-1]["session_token"]}
                assert (await c.delete(url,headers=wrong)).status_code==401
                auth={"Authorization":"Bearer "+d["session_token"]}
                assert (await c.delete(url,headers=auth)).status_code==200
                assert (await c.get(url,headers=auth)).status_code==404
    asyncio.run(check())
