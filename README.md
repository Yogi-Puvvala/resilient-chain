# ResilientChain · Milestone B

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
& $py -m app.planner normal > normal.json
& $py -m app.planner deadlock > deadlock.json
& $py -m uvicorn app.main:app --workers 1
```

Open http://127.0.0.1:8000/ for the read-only React catalog. Check /api/v1/health and /api/v1/scenarios. Build before starting FastAPI. Never serve the repository root.

## QA

Compare the two CLI traces for S3 and M1. Inspect alternating senders, linked offer IDs and final decision. Normal should end in provisional acceptance, deadlock in expiration after ten prices. IDs vary. No accepted terms consume resources. Run tests/test_a.py from backend with python -m pytest -q for T03 and partial T01/T02/T06/T07/T08/T19/T21 coverage.

app/scenarios.py loads fresh v1.1 data and separates public summaries. app/bargain.py constructs local policies from individual snapshots. Each offer consumes a round. Both parties evaluate at that round. Prices round to nearest paise with ties to even. Each side tries its earliest day then the previous day offered, with quantity limited by the last offer and own resources. Supplier floor includes operating cost. See docs/ARCHITECTURE.md for formulas.

## Four-role integration

From backend run python -m app.planner normal for JSON with the full public trace and bundles. Inspect the final SIMULATION_COMPLETED payload for planned units and shortage. Compare with deadlock. Use python -m pytest -q tests/test_b.py for integration tests including competing requests, rollback, cancellation and changed inputs.

app/planner.py orders retailers by ID and manufacturers, suppliers and carriers by advertised price then ID. The ledger checks route timing before bargaining. Each path requests the smallest remaining physical capacity. Product, material and transport negotiate separately. Transport day means arrival, with pickup no earlier than material arrival plus production time. A quantity mismatch rolls back and retries the product at the negotiated smaller quantity where attempts remain. Other failures may halve the request. At most two attempts per pair per pass and five passes. This greedy policy does not guarantee optimality.

app/ledger.py owns the scenario copy. One lock covers each attempt. Holds are transaction-local, so snapshots never expose half a bundle. Six reservations publish together after acceptance and margin checks. Available amounts derive from committed reservations. A repeated bundle ID with identical input returns the current result without new events. Cancellation releases once. Reservation amounts are internal. The normal CLI trace contains no budget balances.

This is a synchronous in-memory Python engine. The web shell remains read-only. No live shock handling, formal fallback metrics, simulation REST controls, benchmark, interactive dashboard or deployment yet. Planned units represent commitments only.
