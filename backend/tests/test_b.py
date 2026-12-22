from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import pytest

from app.ledger import Ledger, Path
from app.planner import plan
from app.scenarios import load

P = Path("S1","M1","L1","R1")


def changed(key, **values):
    scene = load()
    scene.agents[key] = scene.agents[key].model_copy(update=values)
    return scene


def test_normal():
    scene = load()
    before = scene.model_dump()
    ledger = plan(scene)
    state = ledger.snapshot()
    events = state["events"]
    assert scene.model_dump() == before
    assert [e["sequence"] for e in events] == list(range(1,len(events)+1))
    assert events[-1]["payload"]["planned_fulfillment_units"] == 180
    offers = {e["payload"]["offer_id"]:e["payload"] for e in events
              if e["type"] in ("OFFER_CREATED","COUNTER_OFFER_CREATED")}
    accepted = {e["negotiation_id"]:offers[e["payload"]["offer_id"]]
                for e in events if e["type"]=="OFFER_ACCEPTED"}
    deals = {a.agreement_id:a for a in state["agreements"]}
    assert len(deals) == 3*len(state["bundles"])
    usage = Counter()
    for b in state["bundles"]:
        s,m,l,r = [scene.agents[k] for k in b.ids]
        raw,prod,ship = [deals[k] for k in (b.material_agreement_id,b.product_agreement_id,
                                           b.transport_agreement_id)]
        assert b.valid(scene.allowed_links)
        assert raw.quantity == prod.quantity == ship.quantity == b.quantity
        assert raw.delivery_day >= s.lead_time_days
        assert raw.delivery_day+m.production_days+l.transit_days <= ship.delivery_day
        assert ship.delivery_day <= prod.delivery_day <= r.deadline_days
        assert prod.unit_price_paise >= (raw.unit_price_paise+m.unit_conversion_cost_paise
                                         +ship.unit_price_paise+m.min_margin_paise)
        for a,x,y in [(raw,s,m),(prod,m,r),(ship,l,m)]:
            assert a.status == "COMMITTED" and a.bundle_id == b.bundle_id
            assert (a.seller_id,a.buyer_id)==(x.agent_id,y.agent_id)
            offer = accepted[a.negotiation_id]
            assert offer["agreement_type"] == a.type
            for key in ("quantity","delivery_day","unit_price_paise","seller_id","buyer_id"):
                assert offer[key] == getattr(a,key)
        for k in b.ids:
            usage[k] += b.quantity
        usage[m.agent_id+".procurement_budget_paise"] += b.quantity*raw.unit_price_paise
        usage[r.agent_id+".purchase_budget_paise"] += b.quantity*prod.unit_price_paise
    assert usage["R1"]==100 and usage["R2"]==80
    for k,(_,units,_) in ledger.public().items():
        assert units >= 0 and units+usage[k] == Ledger(scene).public()[k][1]
    actual = Counter()
    for h in state["reservations"]:
        assert h.status == "COMMITTED"
        actual[h.resource_id] += h.amount
    for k,v in usage.items():
        if "." in k:
            owner,field = k.split(".")
            assert actual[k] == v <= getattr(scene.agents[owner],field)
    for secret in ("sell_min","buy_max","threshold","unit_cost","utility_weights"):
        assert secret not in json.dumps(events)


@pytest.mark.parametrize("key,changes",[
    ("S1",dict(stock_units=0)), ("M1",dict(production_capacity_units=0)),
    ("L1",dict(transport_capacity_units=0)), ("R1",dict(demand_units=0)),
    ("M1",dict(procurement_budget_paise=0)), ("R1",dict(purchase_budget_paise=0)),
    ("R1",dict(deadline_days=3)), ("L1",dict(transit_days=3)),
    ("L1",dict(transport_capacity_units=70)),
    ("M1",dict(min_margin_paise=5500))])
def test_rollback(key,changes):
    ledger = Ledger(changed(key,**changes))
    initial = ledger.public()
    assert ledger.attempt("a",P,100) is None
    state = ledger.snapshot()
    assert ledger.public()==initial
    assert not any(state[k] for k in ("agreements","bundles","reservations"))
    def ids(kind):
        return Counter(e["payload"]["reservation_id"] for e in state["events"] if e["type"]==kind)
    assert ids("RESOURCE_RESERVED")==ids("RESOURCE_RELEASED")
    assert ledger.attempt("a",P,100) is None
    assert ledger.snapshot()==state


def test_concurrency_and_cancel():
    ledger = Ledger(load())
    initial = ledger.public()
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda k:ledger.attempt(k,P,100),["a","b"]))
    winner, = [b for b in results if b]
    state = ledger.snapshot()
    assert ledger.attempt(winner.bundle_id,P,100)==winner
    assert ledger.snapshot()==state
    with pytest.raises(ValueError):
        ledger.attempt(winner.bundle_id,P,99)
    assert ledger.cancel(winner.bundle_id)
    assert not ledger.cancel(winner.bundle_id)
    assert ledger.public()==initial
    assert ledger.attempt(winner.bundle_id,P,100).status=="CANCELLED"
    assert ledger.attempt("new",P,100)
    assert ledger.public()["S1"][1]==0


def test_disconnected():
    scene = load()
    scene.allowed_links["logistics_retailer"]=[]
    assert not plan(scene).snapshot()["bundles"]
    with pytest.raises(ValueError):
        Ledger(scene).attempt("a",P,10)


def test_deadlock():
    state = plan(load("deadlock")).snapshot()
    assert not state["bundles"] and not state["reservations"]
    assert state["events"][-1]["payload"]["unfulfilled_units"]==180
    assert len(state["events"]) <= 5000


def test_counter_changes_commit():
    state = plan(changed("M1",sell_target_paise=21000)).snapshot()
    assert any(e["type"]=="COUNTER_OFFER_CREATED" for e in state["events"])
    assert any(a.type=="PRODUCT" and a.seller_id=="M1" and a.unit_price_paise!=21000
               for a in state["agreements"])


def test_exact_budget():
    ledger = Ledger(changed("M1",procurement_budget_paise=1000000))
    assert ledger.attempt("a",P,100)
    assert ledger.attempt("b",Path("S2","M1","L1","R2"),1) is None
    assert ledger.cancel("a")
    assert ledger.attempt("c",P,100)

def test_slow_supplier_does_not_consume_partner_attempts():
    result = plan(changed("S1",lead_time_days=20)).snapshot()
    assert sum(b.quantity for b in result["bundles"]) == 140

def test_reduced_input_reopens_product():
    state = plan(changed("M1",procurement_budget_paise=700000)).snapshot()
    first = state["bundles"][0]
    assert first.quantity == 70
    assert sum(b.quantity for b in state["bundles"]) == 170
    requests = [e for e in state["events"] if e["type"]=="REQUEST_CREATED"
                and e["payload"]["agreement_type"]=="PRODUCT"]
    assert [e["payload"]["quantity"] for e in requests[:2]] == [100,70]
    assert requests[0]["correlation_id"] != first.bundle_id == requests[1]["correlation_id"]
    assert not any(h.bundle_id==requests[0]["correlation_id"] for h in state["reservations"])


def test_episode_limit():
    scene = load()
    scene.config["max_events_per_episode"] = 60
    state = plan(scene).snapshot()
    assert len(state["events"]) <= 60
    assert state["events"][-1]["payload"]["reason_code"] == "EVENT_LIMIT"
    assert all(h.status=="COMMITTED" for h in state["reservations"])
