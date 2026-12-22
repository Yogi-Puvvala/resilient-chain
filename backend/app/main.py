from pathlib import Path
from typing import Literal
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from .accounts import router as accounts
from .live import router, error
from fastapi.exceptions import RequestValidationError
from .scenarios import Summary, catalog

app = FastAPI(title="ResilientChain")


@app.middleware("http")
async def request_limits(request, call_next):
    if request.method == "POST":
        size = request.headers.get("content-length")
        if size is None or not size.isdecimal():
            return error(411, "LENGTH_REQUIRED")
        if len(size)>6 or int(size)>32768:
            return error(413, "BODY_TOO_LARGE")
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/v1/health")
def health() -> dict[str, Literal["ok"]]:
    return {"status":"ok"}


@app.get("/api/v1/scenarios")
def scenarios() -> dict[str, list[Summary]]:
    return {"scenarios":[Summary.model_validate(s) for s in catalog()["scenarios"]]}


app.include_router(router)
app.include_router(accounts)


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    return error(422,"INVALID_REQUEST")


dist = Path(__file__).resolve().parents[2] / "frontend/dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True))
