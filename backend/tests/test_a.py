import pytest
import httpx
import asyncio
from app.main import app
from app.scenarios import load
from app.bargain import Policy, Rules, Terms, Request, material


def request(**kwargs):
    return Request(**(dict(seller_id="S3", buyer_id="M1", quantity=60,
                           earliest_day=1, latest_day=3) | kwargs))


def test_trace():
    scene = load()
    before = scene.model_dump()
    req = request()
    events = list(material(scene, req))
    assert events == list(material(load(), req))
    assert scene.model_dump() == before
    assert events[-1].type == "OFFER_ACCEPTED"
    assert events[2].type == "COUNTER_OFFER_CREATED"
    assert events[-1].payload["offer_id"] == events[-2].payload["offer_id"]
    previous = None
    for i, event in enumerate(events[1:-1], 1):
        payload = event.payload
        assert payload["round"] == i
        assert payload["previous_offer_id"] == previous
        assert event.sender_id == ("S3" if i%2 else "M1")
        previous = payload["offer_id"]
        assert not any(k in str(payload) for k in ("threshold","budget","cost","utility","sell_min"))
    assert 10500 <= events[-2].payload["unit_price_paise"] <= 13000
    assert events[-2].payload["delivery_day"] >= 2


def test_utility():
    scene = load()
    agent = scene.agents["S2"].model_copy(update=dict(sell_min_paise=9000,sell_target_paise=13000))
    policy = Policy(agent, scene.utility_weights[agent.role], Rules())
    req = request(seller_id="S2",quantity=100,latest_day=5)
    t = Terms(quantity=80,unit_price_paise=11000,delivery_day=3)
    assert policy.evaluate(req,t,1) == (.625,"UTILITY_BELOW_THRESHOLD")
    assert policy.evaluate(req,t,10) == (.625,"ACCEPTABLE")
    assert policy.evaluate(req,t.model_copy(update={"unit_price_paise":8999}),10)[0] is None
    assert policy.schedule(1) == (13000,.8)
    assert policy.schedule(10) == (9000,.4)
    fixed = agent.model_copy(update={"sell_target_paise":9000})
    p = Policy(fixed, policy.weights, Rules(max_negotiation_rounds=1))
    assert p.schedule(1) == (9000,.4)
    assert p.evaluate(req,t,1)[0] == .875


def test_expiry():
    scene = load("deadlock")
    events = list(material(scene,request()))
    assert len(events) == 12
    assert events[-1].type == "NEGOTIATION_EXPIRED"
    assert load().agents["S3"].sell_min_paise == 10500
    assert load("combined_shock").agents["S1"].stock_units == 100


def test_budget():
    scene = load()
    a = scene.agents["M1"]
    for amount, ok in [(10000,True),(9999,False)]:
        p = Policy(a.model_copy(update={"procurement_budget_paise":amount}),
                   scene.utility_weights[a.role], Rules())
        t = Terms(quantity=1,unit_price_paise=10000,delivery_day=1)
        assert (p.evaluate(request(quantity=1),t,10)[1]=="ACCEPTABLE") == ok


def test_window_and_capacity():
    assert list(material(load(),request(latest_day=1)))[-1].type == "OFFER_REJECTED"
    events = list(material(load(),request(quantity=81,seller_id="S2")))
    assert events[1].payload["quantity"] == 80
    assert len(list(material(load(),request(quantity=80,seller_id="S2")))) == 3


@pytest.mark.parametrize("qty",[True,0,-1,1.5])
def test_invalid(qty):
    with pytest.raises(ValueError):
        request(quantity=qty)


def test_public():
    async def check():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://local") as c:
            assert (await c.get("/api/v1/health")).json() == {"status":"ok"}
            rows = (await c.get("/api/v1/scenarios")).json()["scenarios"]
            assert len(rows)==5
            for row in rows:
                assert set(row)=={"name","description","scenario_id"}
                assert len(load(row["scenario_id"]).agents)==9
            assert (await c.get("/fixtures/scenarios.json")).status_code==404
    asyncio.run(check())
