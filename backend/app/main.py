from pathlib import Path
from typing import Literal
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from .live import router, error
from fastapi.exceptions import RequestValidationError
from .scenarios import Summary, catalog

app = FastAPI(title="ResilientChain")


@app.get("/api/v1/health")
def health() -> dict[str, Literal["ok"]]:
    return {"status":"ok"}


@app.get("/api/v1/scenarios")
def scenarios() -> dict[str, list[Summary]]:
    return {"scenarios":[Summary.model_validate(s) for s in catalog()["scenarios"]]}


app.include_router(router)


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    return error(422,"INVALID_REQUEST")


dist = Path(__file__).resolve().parents[2] / "frontend/dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True))
