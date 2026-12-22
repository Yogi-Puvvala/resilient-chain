import asyncio
import httpx
from app.main import app
from app.live import sessions, strategies
from app.bargain import Request, material


def test_accounts(tmp_path, monkeypatch):
    monkeypatch.setenv("RC_DB", str(tmp_path/"test.db"))

    async def exercise():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                     base_url="http://test/api/v1/") as c:
            credentials = dict(username="alice", password="a test password")
            async def register(name):
                response = await c.post("accounts/register", json=credentials | dict(username=name))
                return {"X-Account": response.json()["token"]}
            a = await register("alice")
            b = await register("bob")
            assert (await c.post("accounts/login", json=credentials | dict(password="wrong password"))).status_code == 401
            demo = (await c.post("simulations/demo", json={})).json()
            path = "accounts/runs/" + demo["state"]["simulation_id"]
            assert (await c.post(path, headers=a)).status_code == 401
            for _ in range(2):
                assert (await c.post(path, headers=a | {"Authorization":"Bearer "+demo["session_token"]})).status_code == 200
            assert (await c.get("accounts/runs", headers=b)).json() == []
            await c.post("accounts/logout", headers=a)
            assert (await c.get("accounts/runs", headers=a)).status_code == 401
            login = await c.post("accounts/login", json=credentials)
            runs = (await c.get("accounts/runs", headers={"X-Account":login.json()["token"]})).json()
            assert len(runs) == 1 and runs[0]["cost"] == 1828000
            prices = set()
            for strategy in strategies:
                response = await c.post("simulations", json=dict(scenario_id="normal", config=dict(strategy=strategy)))
                scene = sessions[response.json()["simulation_id"]].base
                req = Request(seller_id="S3",buyer_id="M1",quantity=60,earliest_day=1,latest_day=3)
                prices.add(tuple(m.model_dump()["payload"].get("unit_price_paise") for m in material(scene, req)))
            assert len(prices) == 3
    asyncio.run(exercise())
