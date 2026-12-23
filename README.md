# ResilientChain

ResilientChain is a supply-chain simulator built for IGNITE 2026 (PS-05). Suppliers, manufacturers, carriers, and retailers negotiate prices, quantities, and delivery dates. When inventory or transport capacity drops, the system preserves feasible commitments and renegotiates affected bundles.

[Live dashboard](https://resilient-chain.onrender.com/) · [Architecture](docs/ARCHITECTURE.md) · [API contract](docs/CONTRACTS.md)

## Try the crisis demo

1. Open the dashboard. It starts with a completed plan for 180 units across nine simulated businesses. The free Render service may take a moment to wake up.
2. Click **Run crisis demo** to reduce supplier S1 stock to 30 units and carrier L1 capacity to 60 units. Open **Disruption lab** to follow recovery, or **Agreements** to inspect the linked material, product, and transport commitments.
3. Open **Benchmark**. Both the recovered plan and CBC fulfill 160 units in this scenario. The negotiated plan costs ₹17,700 in operating costs, compared with ₹17,400 for CBC.
4. Sign in and select **My runs → Save current run** to keep the completed summary. Guest access is available for the demo.

To see the effect of **Linear concessions**, **Concede early**, and **Concede late**, switch to **Incompatible reservations**, run the simulation, and inspect counteroffers in **Negotiations**. Changing strategy opens a fresh simulation.

## Run locally

Install 64-bit Python 3.14, Node 24 and pnpm 11. On Windows, run `./run-local.ps1` from the checkout in PowerShell. The script installs dependencies, builds the dashboard if needed, and serves it at [localhost:8000](http://127.0.0.1:8000/).

For manual setup, create and activate a Python virtual environment, then run these commands from the repository root.

```sh
python -m pip install -r backend/requirements.txt
cd frontend
pnpm install --frozen-lockfile
pnpm build
cd ../backend
python -m app.preflight
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

## Test

From `backend/`, run `python -m pytest -q tests` for regression and integration tests. After building the dashboard, install `browser/requirements.txt` into the same environment and run `python -m pytest -q browser` with Chrome installed. Set `BROWSER_CHANNEL=msedge` to use Edge.

## Storage and deployment

Active simulations and event history live in one FastAPI worker. Accounts and saved summaries use SQLite locally and Neon PostgreSQL on the public deployment. Restarting clears active simulations. See the [release guide](docs/RELEASE.md) for configuration and hosted verification.

The [requirements](docs/PRD.md), [verification matrix](docs/RELEASE.md), and [scenario fixtures](fixtures/scenarios.json) document the expected behavior. Fixture businesses and resource values are synthetic.
