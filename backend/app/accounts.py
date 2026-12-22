"""Optional accounts. Active simulations retain their own bearer credentials."""
import hashlib
import os
import secrets
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from fastapi import Request, APIRouter, Header, HTTPException
from pydantic import BaseModel, Field, SecretStr

from .live import Session, authenticated, strategies

router = APIRouter(prefix="/api/v1/accounts")
slots = threading.BoundedSemaphore(2)


class Credentials(BaseModel):
    username: str = Field(pattern=r"^[A-Za-z0-9_-]{3,32}$")
    password: SecretStr = Field(min_length=12, max_length=128)


_schema_lock = threading.Lock()
_initialized = None


class Postgres:
    def __init__(self, connection):
        self.connection = connection

    def execute(self, sql, args=()):
        return self.connection.execute(sql.replace("?", "%s"), args)


@contextmanager
def database():
    global _initialized
    path = os.getenv("RC_DB")
    url = None if path else os.getenv("RC_DATABASE_URL")
    if not (url or path) and os.getenv("RENDER"):
        raise HTTPException(503, "Account storage is not configured on this host.")
    try:
        if url:
            db = psycopg.connect(url, row_factory=dict_row, connect_timeout=10,
                                 prepare_threshold=None, sslmode="require")
        else:
            path = Path(path or Path.home() / ".resilientchain/accounts.sqlite3")
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            db = sqlite3.connect(path)
            db.row_factory = sqlite3.Row
        try:
            with db:
                with _schema_lock:
                    if _initialized != (url or path):
                        db.execute("""CREATE TABLE IF NOT EXISTS users(
                            name TEXT PRIMARY KEY, salt BYTEA, digest BYTEA)""")
                        db.execute("""CREATE TABLE IF NOT EXISTS sessions(
                            digest BYTEA PRIMARY KEY, owner TEXT, expires BIGINT)""")
                        db.execute("""CREATE TABLE IF NOT EXISTS runs(
                            owner TEXT, simulation TEXT, revision INTEGER, scenario TEXT,
                            strategy TEXT, units INTEGER, demand INTEGER, cost BIGINT,
                            rounds REAL, saved BIGINT, PRIMARY KEY(owner,simulation,revision))""")
                        db.commit()
                        _initialized = url or path
                yield Postgres(db) if url else db
        finally:
            db.close()
    except (sqlite3.Error, psycopg.Error, OSError) as exc:
        raise HTTPException(503, "Account storage unavailable.") from exc

def fingerprint(token):
    return hashlib.sha256(token.encode()).digest()


def owner(db, token):
    row = db.execute("SELECT owner FROM sessions WHERE digest=? AND expires>?",
                     (fingerprint(token), time.time())).fetchone()
    if not row:
        raise HTTPException(401, "Please sign in again.")
    return row["owner"]


attempts = {}
attempt_lock = threading.Lock()


def throttle(request):
    host = request.client.host if request.client else "unknown"
    minute = int(time.monotonic() // 60)
    with attempt_lock:
        if minute != attempts.get("minute"):
            attempts.clear()
            attempts["minute"] = minute
        attempts[host] = attempts.get(host, 0) + 1
        if attempts[host] > 20:
            raise HTTPException(429, "Too many attempts. Retry in one minute.")


@router.get("/availability")
def availability():
    return {"enabled": bool(os.getenv("RC_DB") or os.getenv("RC_DATABASE_URL") or not os.getenv("RENDER"))}


def access(body, register):
    name = body.username.lower()
    with database() as db:
        row = db.execute("SELECT * FROM users WHERE name=?", (name,)).fetchone()
        salt = row["salt"] if row else secrets.token_bytes(16)
        if not slots.acquire(False):
            raise HTTPException(429, "Please retry shortly.")
        try:
            digest = hashlib.scrypt(body.password.get_secret_value().encode(),
                                    salt=salt, n=32768, r=8, p=3, maxmem=67108864)
        finally:
            slots.release()
        if register:
            if not db.execute("INSERT INTO users VALUES(?,?,?) ON CONFLICT DO NOTHING",
                              (name, salt, digest)).rowcount:
                raise HTTPException(409, "Username unavailable.")
        elif not row or not secrets.compare_digest(row["digest"], digest):
            raise HTTPException(401, "Incorrect username or password.")
        token = secrets.token_urlsafe(32)
        db.execute("DELETE FROM sessions WHERE expires<=?", (time.time(),))
        db.execute("INSERT INTO sessions VALUES(?,?,?)",
                   (fingerprint(token), name, int(time.time()) + 3600))
        return dict(username=name, token=token)


@router.post("/register")
def register(body: Credentials, request: Request):
    throttle(request)
    return access(body, True)


@router.post("/login")
def login(body: Credentials, request: Request):
    throttle(request)
    return access(body, False)


@router.post("/logout")
def logout(x_account: str = Header("")):
    with database() as db:
        db.execute("DELETE FROM sessions WHERE digest=?", (fingerprint(x_account),))
    return {"ok": True}


@router.get("/runs")
def history(x_account: str = Header("")):
    with database() as db:
        return [dict(row) for row in db.execute(
            """SELECT scenario,strategy,units,demand,cost,rounds,saved,revision
               FROM runs WHERE owner=? ORDER BY saved DESC,revision DESC,simulation DESC LIMIT 50""",
            (owner(db, x_account),))]


@router.post("/runs/{sid}")
def save(sid: str, authorization: str = Header(""), x_account: str = Header("")):
    with database() as db:
        user = owner(db, x_account)
        session = authenticated(sid, authorization)
        if not isinstance(session, Session):
            return session
        with session.lock:
            if session.status != "COMPLETED":
                raise HTTPException(409, "Finish the run before saving.")
            metrics = session.metrics()
            strategy = next(k for k,v in strategies.items() if v == session.base.config["beta"])
            db.execute("INSERT INTO runs VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING",
                       (user, sid, session.revision, session.base.scenario_id, strategy,
                        metrics["planned_fulfillment_units"], metrics["demand_units"],
                        metrics["total_system_cost_paise"], metrics["average_rounds"], int(time.time())))
    return {"ok": True}
