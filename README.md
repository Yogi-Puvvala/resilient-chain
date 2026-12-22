# ResilientChain · Milestone A

Tested with Python 3.14, Node 24 and pnpm 11 on Windows. From the repository root in PowerShell run

```powershell
python -m venv .venv
$py = (Resolve-Path .venv/Scripts/python.exe)
& $py -m pip install -r backend/requirements.txt
Set-Location frontend
pnpm.cmd install --frozen-lockfile
pnpm.cmd run build
Set-Location ../backend
& $py -m pytest -q
& $py -m app.bargain normal
& $py -m app.bargain deadlock
& $py -m uvicorn app.main:app --workers 1
```

Open http://127.0.0.1:8000/ for the read-only React catalog. Check /api/v1/health and /api/v1/scenarios. Build before starting FastAPI. Never serve the repository root.

## QA

Compare the two CLI traces for S3 and M1. Inspect alternating senders, linked offer IDs and final decision. Normal should end in provisional acceptance, deadlock in expiration after ten prices. IDs vary. No accepted terms consume resources. Run tests/test_a.py from backend with python -m pytest -q for T03 and partial T01/T02/T06/T07/T08/T19/T21 coverage.

app/scenarios.py loads fresh v1.1 data and separates public summaries. app/bargain.py constructs local policies from individual snapshots. Each offer consumes a round. Both parties evaluate at that round. Prices round to nearest paise with ties to even. Each side tries its earliest day then the previous day offered, with quantity limited by the last offer and own resources. Supplier floor includes operating cost. See docs/ARCHITECTURE.md for formulas.

Only material negotiations run, via CLI or Python. Messages are inputs for future session event envelopes. No ledger, commitments, fallback orchestration, shocks, metrics, optimizer, interactive dashboard or deployment yet. Milestone B must pass remaining resources and validate linked terms atomically before counting any planned units.
