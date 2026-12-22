"""Session boundary. Publish one trace event at a time, with atomic bundle visibility."""
import json
from copy import deepcopy
from secrets import compare_digest, token_urlsafe
from threading import BoundedSemaphore, RLock
from time import monotonic
from typing import Literal

from fastapi import APIRouter, Header, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from .ledger import Ledger, UNITS, Refused
from .planner import episode
from .metrics import negotiated
from .optimizer import benchmark
from .recovery import invalidate, validate
from .scenarios import load

router = APIRouter(prefix="/api/v1/simulations")
sessions = {}
registry = RLock()
solver_slots = BoundedSemaphore(2)


strategies = {"linear": 1.0, "early": 0.5, "late": 2.0}


class Create(BaseModel):
    model_config = ConfigDict(extra="forbid",strict=True)
    scenario_id: str
    seed: int | None = None
    config: dict = Field(default_factory=dict)


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid",strict=True)
    command_id: str = Field(min_length=1,max_length=128)
    expected_revision: int = Field(ge=0)
    snapshot: Literal["current"] = "current"
    max_events: int = Field(default=1,ge=1,le=50)
    disruptions: list[dict] = Field(default_factory=list,max_length=64)


def error(status, code):
    return JSONResponse({"error":{"code":code,"message":code.replace("_"," ").title(),
                                  "details":{}}},status_code=status)


class Session:
    def __init__(self, scene):
        self.last_used = monotonic()
        self.base = scene
        self.token = token_urlsafe(32)
        self.lock = RLock()
        self.revision = 0
        self.cache = {}
        self.ledger = Ledger(scene)
        self.reset()

    def reset(self):
        old = self.ledger
        self.ledger = Ledger(self.base)
        self.ledger.simulation_id = old.simulation_id
        self.ledger.offset = old.offset + len(old._events)
        self.latest_benchmark = None
        self.history = []
        self.prior_ids = set()
        self.recovery_ms = None
        self.phase = "INITIAL"
        self.status = "READY"
        self.work = None
        self.staged = None
        self.cursor = 0

    def state(self):
        l = self.ledger
        return dict(simulation_id=l.simulation_id,scenario_id=self.base.scenario_id,
                    status=self.status,phase=self.phase,revision=self.revision,
                    logical_clock=self.cursor,latest_event_sequence=l.offset+self.cursor,
                    pending_events=len(l._events)-self.cursor+int(self.work is not None))

    def step(self, n):
        l = self.ledger
        start = self.cursor
        while self.cursor-start < n:
            if self.cursor == len(l._events):
                if self.work is None:
                    break
                # Preserve the last published state until the transaction commits.
                self.staged = {k:getattr(l,k).copy() for k in (
                    "_bundles","_agreements","_reservations","_attempts","_reduced","snapshots")}
                self.staged["prior"] = deepcopy(l.prior)
                self.boundary = self.cursor
                next(self.work, None)
                if l._events[-1]["type"]=="SIMULATION_COMPLETED":
                    self.work = None
            self.cursor += 1
            if l._events[self.cursor-1]["type"] in ("AGREEMENT_COMMITTED","RECOVERY_COMPLETED","BUNDLE_REJECTED","METRICS_UPDATED"):
                self.staged = None
            if self.cursor == len(l._events):
                self.staged = None
                if self.work is None:
                    self.status = "COMPLETED"
                    break
        return self.cursor-start

    def shock(self, changes):
        l = self.ledger
        validate(l._scene,changes)
        if self.staged:
            # Roll back uncommitted work and explicitly close exposed holds.
            trace = l._events[self.boundary:self.cursor]
            for k,v in self.staged.items():
                setattr(l,k,v)
            del l._events[self.cursor:]
            held = {}
            for e in trace:
                if e["type"]=="RESOURCE_RESERVED":
                    held[e["payload"]["reservation_id"]] = e
                elif e["type"]=="RESOURCE_RELEASED":
                    held.pop(e["payload"]["reservation_id"],None)
            for e in held.values():
                l._emit(e["correlation_id"],"RESOURCE_RELEASED",e["payload"])
            if trace:
                last = next((e for e in reversed(trace) if e["negotiation_id"]),None)
                if last and last["type"] in ("REQUEST_CREATED","OFFER_CREATED","COUNTER_OFFER_CREATED"):
                    l._emit(last["correlation_id"],"NEGOTIATION_EXPIRED",
                            dict(reason_code="DISRUPTION",offer_id=last["payload"].get("offer_id")),
                            last["negotiation_id"])
                e = trace[-1]
                l._emit(e["correlation_id"],"BUNDLE_REJECTED",{"reason_code":"DISRUPTION"},
                        e["negotiation_id"])
            self.staged = None
        result = invalidate(l,changes)
        self.cursor = len(l._events)
        self.phase,self.status = "RECOVERY","REPLANNING"
        self.work = episode(l,True)
        return result

    def metrics(self):
        return negotiated(self.ledger, self.revision, staged=self.staged, cursor=self.cursor,
                          elapsed=self.recovery_ms, prior=self.prior_ids)

    def capture(self, name):
        self.history.append(dict(name=name,revision=self.revision,metrics=self.metrics()))

    def negotiations(self):
        """Project public decisions up to the cursor, including atomic commits."""
        rows = {}
        transitions = {"OFFER_ACCEPTED":"ACCEPTED", "OFFER_REJECTED":"REJECTED",
                       "NEGOTIATION_EXPIRED":"EXPIRED"}
        failed = set()
        for event in self.ledger._events[:self.cursor]:
            kind = event["type"]
            if kind == "BUNDLE_REJECTED":
                failed.add(event["correlation_id"])
            nid = event["negotiation_id"]
            if not nid:
                continue
            p = event["payload"]
            if kind == "REQUEST_CREATED":
                rows[nid] = dict(negotiation_id=nid, bundle_id=event["correlation_id"],
                    buyer_id=p["buyer_id"], seller_id=p["seller_id"],
                    agreement_type=p["agreement_type"], status="OPEN", round=0,
                    max_rounds=self.ledger.rules.max_negotiation_rounds,
                    current_offer_id=None, fallback_invoked=False)
            elif kind in ("OFFER_CREATED", "COUNTER_OFFER_CREATED"):
                rows[nid].update(round=p["round"], current_offer_id=p["offer_id"])
            elif kind in transitions:
                rows[nid]["status"] = transitions[kind]
            elif kind == "FALLBACK_TRIGGERED":
                rows[nid]["fallback_invoked"] = True
        published = self.staged or vars(self.ledger)
        for a in published["_agreements"].values():
            rows[a.negotiation_id]["status"] = "COMMITTED"
        for row in rows.values():
            if row["bundle_id"] in failed and row["status"] in ("OPEN","ACCEPTED"):
                row["status"] = "FAILED"
        return list(rows.values())

    def mutate(self, action, cmd):
        signature = (action, json.dumps(cmd.model_dump(exclude_unset=True),sort_keys=True))
        if cmd.command_id in self.cache:
            old,result = self.cache[cmd.command_id]
            return result if old==signature else error(409,"COMMAND_CONFLICT")
        fields = cmd.model_fields_set - {"command_id","expected_revision"}
        if fields - {"benchmark":{"snapshot"},"step":{"max_events"},"disruptions":{"disruptions"}}.get(action,set()):
            return error(422,"INVALID_COMMAND")
        if cmd.expected_revision != self.revision:
            return error(409,"STALE_REVISION")
        if len(self.cache)>=10000:
            return error(429,"COMMAND_LIMIT")
        if action=="benchmark":
            if "snapshot" not in fields:
                return error(422,"INVALID_SNAPSHOT")
            if not solver_slots.acquire(blocking=False):
                return error(429,"SOLVER_BUSY")
            try:
                result = benchmark(self.ledger._scene,self.ledger.simulation_id,self.revision)
            finally:
                solver_slots.release()
            self.latest_benchmark = result
            self.cache[cmd.command_id]=(signature,result)
            return result
        started = monotonic()
        extra = {}
        if action=="start" and self.status=="READY":
            self.status="RUNNING"
            self.work=episode(self.ledger)
        elif action=="pause" and self.status in ("RUNNING","REPLANNING"):
            self.status="PAUSED"
        elif action=="resume" and self.status=="PAUSED":
            self.status="RUNNING" if self.phase=="INITIAL" else "REPLANNING"
        elif action=="step" and self.status in ("RUNNING","REPLANNING","PAUSED"):
            extra["processed_events"]=self.step(cmd.max_events)
        elif action=="disruptions" and self.status!="READY":
            try:
                prior = {b.bundle_id for b in (self.staged or vars(self.ledger))["_bundles"].values()
                         if b.status=="COMMITTED"}
                before = self.metrics()
                extra=self.shock(cmd.disruptions)
                if not self.history or self.history[-1]["revision"]!=self.revision:
                    self.history.append(dict(name="INITIAL_PLAN" if not self.history else "BEFORE_SHOCK",
                                             revision=self.revision,metrics=before))
                self.prior_ids = prior
                self.recovery_ms = 0
            except ValueError:
                return error(422,"INVALID_BATCH")
            except Refused:
                return error(429,"EVENT_LIMIT")
        elif action=="reset":
            self.reset()
            self.ledger._emit(self.ledger.simulation_id,"SIMULATION_RESET",{})
            self.cursor=1
        else:
            return error(409,"INVALID_STATE")
        self.revision+=1
        if self.phase=="RECOVERY" and action in ("step","disruptions"):
            self.recovery_ms += (monotonic()-started)*1000
        if action=="disruptions":
            self.capture("AFTER_SHOCK")
        if action=="step" and self.status=="COMPLETED":
            self.capture("INITIAL_PLAN" if self.phase=="INITIAL" else "AFTER_RECOVERY")
        result=self.state() | extra
        self.cache[cmd.command_id]=(signature,result)
        return result


@router.post("",status_code=201)
def create(body:Create):
    try:
        scene=load(body.scenario_id)
    except ValueError:
        return error(404,"UNKNOWN_SCENARIO")
    for k,v in body.config.items():
        if k == "strategy" and isinstance(v, str) and v in strategies:
            scene.config["beta"] = strategies[v]
            continue
        if k=="recovery_mode" and v=="targeted":
            continue
        if type(v)!=int or not 1<=v<={"max_negotiation_rounds":10,"max_recovery_passes":5}.get(k,0):
            return error(422,"INVALID_CONFIG")
        scene.config[k]=v
    if body.seed is not None:
        scene.seed=body.seed
    with registry:
        now = monotonic()
        for sid in list(sessions):
            if now - sessions[sid].last_used >= 3600:
                del sessions[sid]
        if len(sessions)>=64:
            return error(429,"SESSION_LIMIT")
        s=Session(scene)
        sessions[s.ledger.simulation_id]=s
    return s.state() | {"session_token":s.token}


def authenticated(sid,auth):
    with registry:
        s=sessions.get(sid)
    if not s or monotonic()-s.last_used>=3600:
        return error(404,"UNKNOWN_SESSION")
    if not compare_digest(auth.encode(),("Bearer "+s.token).encode()):
        return error(401,"UNAUTHORIZED")
    s.last_used = monotonic()
    return s


# Only the immutable normal fixture uses the shared CBC result. Negotiations,
# reservations, histories and all custom benchmarks are always session-local.
normal_result = None
normal_lock = RLock()


@router.post("/demo",status_code=201)
def demo():
    global normal_result
    initial = create(Create(scenario_id="normal"))
    if isinstance(initial,JSONResponse):
        return initial
    with registry:
        s = sessions[initial["simulation_id"]]
    with s.lock:
        s.mutate("start",Command(command_id=token_urlsafe(),expected_revision=0))
        for _ in range(100):
            if s.status=="COMPLETED":
                break
            s.mutate("step",Command(command_id=token_urlsafe(),expected_revision=s.revision,max_events=50))
        if s.status=="COMPLETED":
            with normal_lock:
                if normal_result is None and solver_slots.acquire(blocking=False):
                    try:
                        result = benchmark(s.ledger._scene,"normal",0)
                        if result["solver_status"]=="OPTIMAL":
                            normal_result = result
                    finally:
                        solver_slots.release()
                if normal_result:
                    model = deepcopy(normal_result)
                    for record in (model, model["metrics"]):
                        record.update(simulation_id=s.ledger.simulation_id,revision=s.revision)
                    model["benchmark_id"] = token_urlsafe()
                    model["limitations"].append("Initial CBC solution reused for identical normal inputs. Runtime is the original solve time.")
                    s.latest_benchmark = model
        return dict(_view(s,"dashboard",0,200),session_token=s.token)


@router.delete("/{sid}")
def close_session(sid:str,authorization:str=Header("")):
    with registry:
        s = authenticated(sid,authorization)
        if not isinstance(s,Session):
            return s
        sessions.pop(sid,None)
    return {"closed":True}


@router.post("/{sid}/{action}")
def command(sid:str,action:str,cmd:Command,authorization:str=Header("")):
    s=authenticated(sid,authorization)
    if not isinstance(s,Session):
        return s
    with s.lock:
        return s.mutate(action,cmd)


@router.get("/{sid}")
@router.get("/{sid}/{view}")
def read(sid:str,view:str="",after:int=Query(0,ge=0),limit:int=Query(100,ge=1,le=200),
         authorization:str=Header("")):
    s=authenticated(sid,authorization)
    if not isinstance(s,Session):
        return s
    with s.lock:
        return _view(s,view,after,limit)


def _view(s,view,after,limit):
    """The caller holds the session lock for the entire read."""
    if view=="dashboard":
        deals=_view(s,"agreements",after,limit)
        return dict(state=s.state(), agents=_view(s,"agents",after,limit)["agents"],
                    agreements=deals["agreements"], bundles=deals["bundles"],
                    metrics=_view(s,"metrics",after,limit),
                    result=_view(s,"benchmark",after,limit)["result"],
                    **_view(s,"events",after,limit))
    l=s.ledger
    if not view:
        return s.state()
    if view=="metrics":
        return dict(s.metrics(), snapshots=s.history.copy())
    if view=="benchmark":
        result = s.latest_benchmark
        if result is not None and result["revision"]!=s.revision:
            result = dict(result, limitations=result["limitations"]+[
                "Stale benchmark. Run again for the current revision."])
        return dict(result=result)
    if view=="events":
        start=max(0,after-l.offset)
        events=l._events[start:min(s.cursor,start+limit)]
        return dict(events=events,next_cursor=events[-1]["sequence"] if events else after,
                    has_more=start+limit<s.cursor)
    if view=="negotiations":
        return dict(revision=s.revision, negotiations=s.negotiations())
    if view=="agreements":
        source=s.staged or vars(l)
        return dict(revision=s.revision,agreements=list(source["_agreements"].values()),
                    bundles=list(source["_bundles"].values()))
    if view=="agents":
        rows=[]
        held={}
        if s.staged:
            for event in l._events[s.boundary:s.cursor]:
                payload=event["payload"]
                if event["type"] in ("OFFER_CREATED","COUNTER_OFFER_CREATED"):
                    qty=payload["quantity"]
                elif event["type"]=="RESOURCE_RESERVED":
                    held[payload["resource_id"]]=qty
                elif event["type"]=="RESOURCE_RELEASED":
                    held.pop(payload["resource_id"],None)
        for key,a in l._scene.agents.items():
            field=UNITS[a.role]
            total=getattr(a,field)
            committed=sum(b.quantity for b in (s.staged or vars(l))["_bundles"].values()
                          if b.status=="COMMITTED" and key in b.ids)
            rows.append(dict(agent_id=key,role=a.role,name=a.name,status="ACTIVE",
                resource_kind=field.split("_")[0].upper(),total_units=total,held_units=held.get(f"{key}.{field}",0),
                committed_units=committed,available_units=total-committed-held.get(f"{key}.{field}",0),deficit_units=0,
                advertised_unit_price_paise=getattr(a,"advertised_unit_price_paise",None),
                lead_time_days=getattr(a,"lead_time_days",None)))
        return dict(revision=s.revision,agents=rows)
    return error(404,"UNKNOWN_VIEW")
