"""One HTTP worker for the entire in-memory simulation service."""
import os
import uvicorn

if __name__ == "__main__":
    uvicorn.run("app.main:app", host=os.environ.get("RC_HOST","0.0.0.0"),
                port=int(os.environ.get("PORT","8000")),workers=1,
                access_log=False,limit_concurrency=64)
