import os
from pathlib import Path
import socket
import threading
import time

from playwright.sync_api import sync_playwright, expect
import pytest
import uvicorn
from app.main import app


@pytest.fixture(scope="module")
def browser():
    target = os.getenv("RC_TEST_URL")
    if target:
        with sync_playwright() as pw:
            chrome = pw.chromium.launch(channel=os.getenv("BROWSER_CHANNEL","chrome"),headless=True)
            try:
                yield chrome, target.rstrip("/")+"/"
            finally:
                chrome.close()
        return
    with socket.socket() as sock, sync_playwright() as pw:
        sock.bind(("127.0.0.1",0))
        server=uvicorn.Server(uvicorn.Config(app,log_level="error"))
        thread=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
        thread.start()
        for _ in range(100):
            if server.started:
                break
            time.sleep(.05)
        assert server.started
        try:
            chrome=pw.chromium.launch(channel=os.getenv("BROWSER_CHANNEL","chrome"),headless=True)
            yield chrome,"http://127.0.0.1:"+str(sock.getsockname()[1])
            chrome.close()
        finally:
            server.should_exit=True
            thread.join(5)


@pytest.fixture
def page(browser):
    chrome,url=browser
    p=chrome.new_page(viewport={"width":1440,"height":960})
    hosted = bool(os.getenv("RC_TEST_URL"))
    p.set_default_timeout(30000 if hosted else 7000)
    p.set_default_navigation_timeout(90000 if hosted else 30000)
    expect.set_options(timeout=30000 if hosted else 5000)
    errors=[]
    p.on("pageerror",lambda e:errors.append(str(e)))
    p.on("response",lambda r:errors.append(str(r.status)) if r.status>=400 else None)
    p.goto(url)
    assert not errors,errors
    complete(p)
    expect(p.locator(".cards")).to_contain_text("₹18,280")
    click(p,"Reset")
    expect(p.get_by_role("status")).to_have_text("Ready")
    yield p
    p.close()
    assert not errors


def click(p,name):
    p.get_by_role("button",name=name,exact=True).click()


def complete(p):
    expect(p.get_by_role("status")).to_have_text("Completed",timeout=120000 if os.getenv("RC_TEST_URL") else 30000)


def shot(p,name):
    if os.getenv("RC_SHOTS"):
        p.screenshot(path=str(Path(os.environ["RC_SHOTS"])/(name+".png")),full_page=True)


def test_workflow(page):
    p=page
    shot(p,"ready")
    click(p,"Start")
    click(p,"Pause")
    expect(p.get_by_role("status")).to_have_text("Paused")
    rev=p.locator(".sub").inner_text()
    click(p,"Step")
    expect(p.locator(".sub")).not_to_have_text(rev)
    click(p,"Resume")
    complete(p)
    expect(p.locator(".cards")).to_contain_text("₹18,280")
    expect(p.locator(".node")).to_have_count(9)
    p.locator(".node").first.click()
    expect(p.locator(".legend")).to_contain_text("100 committed")
    click(p,"Negotiations")
    p.get_by_label("Event type").select_option("OFFER_ACCEPTED")
    expect(p.locator("details")).to_have_count(12)
    p.locator("summary").first.click()
    click(p,"Show negotiation")
    expect(p.locator("details")).to_have_count(4)
    click(p,"Agreements")
    expect(p.locator("details")).to_have_count(4)
    p.locator("summary").first.click()
    expect(p.locator("details[open] tbody tr")).to_have_count(3)
    click(p,"Benchmark")
    click(p,"Run benchmark")
    expect(p.locator("main")).to_contain_text("OPTIMAL",timeout=20000)
    click(p,"Disruption lab")
    click(p,"Combined shock")
    click(p,"Add change")
    expect(p.get_by_role("button",name="Apply batch")).to_be_disabled()
    click(p,"Remove change 3")
    click(p,"Apply batch")
    expect(p.get_by_role("status")).to_have_text("Replanning")
    complete(p)
    expect(p.locator("main")).to_contain_text("After recovery")
    click(p,"Benchmark")
    expect(p.locator("main")).to_contain_text("Stale benchmark")
    click(p,"Run benchmark")
    expect(p.locator(".charts")).to_contain_text("₹17,400",timeout=20000)
    expect(p.locator(".charts")).to_contain_text("₹17,700")
    for chart in p.locator(".charts>div").all():
        colors=chart.locator("i b").evaluate_all("bars => bars.map(b=>getComputedStyle(b).backgroundColor)")
        assert len(set(colors))==2
    shot(p,"benchmark")
    click(p,"Overview")
    expect(p.locator(".cards")).to_contain_text("88.89%")
    shot(p,"overview")
    click(p,"Reset")
    expect(p.get_by_role("status")).to_have_text("Ready")
    expect(p.locator(".cards")).to_contain_text("₹0")
    click(p,"Agreements")
    expect(p.locator("details")).to_have_count(0)


def test_mobile_deadlock(page):
    p=page
    p.set_viewport_size({"width":390,"height":844})
    p.get_by_label("Scenario").select_option("deadlock")
    expect(p.get_by_label("Scenario")).to_have_value("deadlock")
    p.get_by_label("Playback speed").select_option("50")
    click(p,"Start")
    complete(p)
    expect(p.locator(".diagnostics")).to_contain_text("25%")
    shot(p,"mobile")
    for name in ["Overview","Negotiations","Agreements","Disruption lab","Benchmark"]:
        click(p,name)
        if name=="Negotiations":
            p.get_by_label("Event type").select_option("FALLBACK_TRIGGERED")
            expect(p.locator("details")).to_have_count(18)
        if name=="Benchmark":
            click(p,"Run benchmark")
            expect(p.locator(".charts")).to_contain_text("N/A",timeout=20000)
        assert p.evaluate("document.documentElement.scrollWidth <= innerWidth"),name


def test_interruption(page):
    p=page
    p.get_by_label("Playback speed").select_option("1")
    click(p,"Start")
    expect(p.locator(".feed")).to_contain_text("Offer created")
    click(p,"Pause")
    click(p,"Disruption lab")
    click(p,"Combined shock")
    p.get_by_label("Playback speed").select_option("50")
    click(p,"Apply batch")
    complete(p)
    click(p,"Overview")
    expect(p.locator(".cards")).to_contain_text("160")




@pytest.mark.parametrize("scenario,expected",[
    ("supplier_shortage","₹19,480"),("demand_surge","₹23,160"),("combined_shock","₹17,700")])
def test_presets(page,scenario,expected):
    p=page
    p.get_by_label("Scenario").select_option(scenario)
    expect(p.get_by_label("Scenario")).to_have_value(scenario)
    p.get_by_label("Playback speed").select_option("50")
    click(p,"Start")
    complete(p)
    click(p,"Disruption lab")
    click(p,"Apply batch")
    complete(p)
    expect(p.locator("main")).to_contain_text("After recovery")
    click(p,"Overview")
    expect(p.locator(".cards")).to_contain_text(expected)


def test_failed_step(page):
    p=page
    p.route("**/step",lambda route:route.abort(),times=1)
    p.get_by_label("Playback speed").select_option("50")
    click(p,"Start")
    expect(p.get_by_role("alert")).to_be_visible()
    click(p,"Retry")
    complete(p)
    expect(p.locator(".cards")).to_contain_text("₹18,280")


def test_exact_cause(page):
    p=page
    p.get_by_label("Playback speed").select_option("50")
    click(p,"Start")
    complete(p)
    click(p,"Negotiations")
    p.get_by_label("Event type").select_option("OFFER_CREATED")
    p.locator("summary").last.click()
    p.locator("details[open] button").last.click()
    expect(p.locator("details")).to_have_count(1,timeout=1500)


def test_independent_demos(browser):
    chrome,url=browser
    p=chrome.new_page(viewport={"width":1440,"height":960})
    other=chrome.new_page()
    try:
        p.goto(url)
        other.goto(url)
        complete(p)
        complete(other)
        expect(p.locator(".brief")).to_contain_text("12 committed agreements")
        expect(p.locator(".brief")).to_contain_text("₹18,280")
        shot(p,"review")
        p.get_by_label("Playback speed").select_option("50")
        click(p,"Run crisis demo")
        expect(p.locator(".brief")).to_contain_text("80 units restored",timeout=90000)
        expect(p.locator(".brief")).to_contain_text("₹17,400",timeout=30000)
        expect(p.locator(".cards")).to_contain_text("₹17,700")
        shot(p,"review-shock")
        click(other,"Benchmark")
        click(other,"Run benchmark")
        expect(other.locator(".charts")).to_contain_text("₹18,280")
        click(other,"Overview")
        expect(other.locator(".cards")).to_contain_text("100%")
        click(other,"Replay")
        click(other,"Pause")
        expect(other.get_by_role("status")).to_have_text("Paused")
        expect(p.locator(".cards")).to_contain_text("₹17,700")
    finally:
        p.close()
        other.close()

@pytest.mark.skipif(bool(os.getenv("RC_TEST_URL")), reason="isolated local database")
def test_private_runs(page, tmp_path, monkeypatch):
    monkeypatch.setenv("RC_DB", str(tmp_path/"browser.db"))
    page.get_by_label("Negotiation strategy").select_option("early")
    expect(page.get_by_label("Negotiation strategy")).to_have_value("early")
    click(page,"Start")
    complete(page)
    click(page,"Sign in")
    page.get_by_label("Username").fill("demo-user")
    page.get_by_label("Password").fill("sample browser password")
    click(page,"Create account")
    click(page,"Save current run")
    expect(page.locator(".account article")).to_contain_text("Early")
    click(page,"Sign out")
    expect(page.get_by_label("Username")).to_be_visible()
