# ResilientChain · IGNITE 2026 PS-05

[Open the live dashboard](https://resilient-chain.onrender.com/) · [GitHub repository](https://github.com/Yogi-Puvvala/resilient-chain) · [Health check](https://resilient-chain.onrender.com/api/v1/health)

The free Render instance sleeps when idle. The first request may take longer while it starts. The first visit computes a fresh normal plan with fictional businesses. Choose **Run crisis demo** to disrupt S1 and L1 and automatically compare the recovery against CBC. Open **Benchmark** to inspect both allocations. Use **Fast** playback for long traces.

Four autonomous roles bargain over material, products and freight. A shared ledger protects linked commitments during live disruptions. Compare planned units, resource cost and retailer fairness with an independent two-stage CBC model.

[Release matrix, hosting and rollback](docs/RELEASE.md) · [Architecture](docs/ARCHITECTURE.md) · [REST contract](docs/CONTRACTS.md) · [Sample scenarios](fixtures/scenarios.json)

For a Windows demo with 64-bit Python 3.14 run `./run-local.ps1` in PowerShell. The Windows offline archive includes the compiled dashboard and dependency wheels. The source checkout also needs Node and pnpm.

## Reproducible source setup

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

Open http://127.0.0.1:8000/ for the interactive React dashboard. Check /api/v1/health and /api/v1/scenarios. Build before starting FastAPI. Never serve the repository root.

## Judge workflow

1. Inspect the populated Normal operations dashboard. Choose Replay to see negotiation from the beginning. Pause to advance one event with Step, then resume. Slow publishes one event at a time, 1× publishes ten and Fast publishes up to fifty. Requests are serialized.
2. Select an agent to inspect available, held and committed units. Open Negotiations to filter history and follow causes. Open Agreements for the three linked terms per bundle.
3. Once planning finishes, run Benchmark. In Disruption lab choose Combined shock and apply the batch. S1 stock becomes 30 and L1 capacity becomes 60. The engine automatically negotiates replacements. For a live interruption apply the batch while paused.
4. Review Plan history and run Benchmark again. A revision change invalidates the previous comparison. N/A indicates an undefined metric. All quantities represent planned units.
5. Change the scenario to Incompatible reservations and use Fast playback to inspect fallback. Choosing a scenario or reloading opens a new isolated session. Supplier shortage, combined shock and demand surge open with their batch editor preset. Apply the batch explicitly after starting. Reset restores the selected fixture.

The app uses same-origin API calls. Session tokens stay in memory. Retry refreshes server state before continuing, so inspect the revision before repeating an interrupted manual command. Use localhost or HTTPS for browser command IDs.

## Browser regression tests

After the production build, from backend with the Python environment above and Chrome installed, run

```powershell
& $py -m pip install -r browser/requirements.txt
& $py -m pytest -q tests browser
```

The browser suite starts its own loopback server and isolated headless Chrome. Set BROWSER_CHANNEL to msedge for Edge. The tests use live FastAPI sessions and CBC, including a deliberately aborted step to verify error recovery. Set RC_SHOTS to an existing directory for optional screenshots. The default pytest command runs only the Python regression and integration suite.

## QA

Compare the two CLI traces for S3 and M1. Inspect alternating senders, linked offer IDs and final decision. Normal should end in provisional acceptance, deadlock in expiration after ten prices. IDs vary. No accepted terms consume resources. Run tests/test_a.py from backend with python -m pytest -q for T03 and partial T01/T02/T06/T07/T08/T19/T21 coverage.

app/scenarios.py loads fresh v1.1 data and separates public summaries. app/bargain.py constructs local policies from individual snapshots. Each offer consumes a round. Both parties evaluate at that round. Prices round to nearest paise with ties to even. Each side tries its earliest day then the previous day offered, with quantity limited by the last offer and own resources. Supplier floor includes operating cost. See docs/ARCHITECTURE.md for formulas.

## Four-role integration

From backend run python -m app.planner normal for JSON with the full public trace and bundles. Inspect the final SIMULATION_COMPLETED payload for planned units and shortage. Compare with deadlock. Use python -m pytest -q tests/test_b.py for integration tests including competing requests, rollback, cancellation and changed inputs.

app/planner.py orders retailers by ID and manufacturers, suppliers and carriers by advertised price then ID. The ledger checks route timing before bargaining. Each path requests the smallest remaining physical capacity. Product, material and transport negotiate separately. Transport day means arrival, with pickup no earlier than material arrival plus production time. A quantity mismatch rolls back and retries the product at the negotiated smaller quantity where attempts remain. Other failures may halve the request. At most two attempts per pair per pass and five passes. This greedy policy does not guarantee optimality.

app/ledger.py owns the scenario copy. One lock covers each attempt. Holds are transaction-local, so snapshots never expose half a bundle. Six reservations publish together after acceptance and margin checks. Available amounts derive from committed reservations. A repeated bundle ID with identical input returns the current result without new events. Cancellation releases once. Reservation amounts are internal. The normal CLI trace contains no budget balances.

## Live recovery and QA

Run from backend with the environment above.

```powershell
& $py -m pytest -q tests/test_c.py
& $py -m app.planner supplier_shortage --shock
& $py -m app.planner combined_shock --shock
& $py -m app.planner demand_surge --shock
& $py -m app.planner deadlock
```

The CLI applies demo_shock only with --shock. Read snapshots for initial, before, invalidated and recovered units. Filter bundles by COMMITTED before summing. Units are planned commitments. The deadlock fixture starts with incompatible reservations.

Use POST /api/v1/simulations with {"scenario_id":"normal"} and keep the returned session_token private. Send Authorization Bearer credentials per docs/CONTRACTS.md on the session URL. POST start, pause, resume, step, disruptions and reset with a fresh command_id and expected_revision. GET the session, agents, negotiations, agreements and events. Negotiation history records the original commit decision. The agreements endpoint reports subsequent cancellations. The authenticated GET /api/v1/simulations/{id}/dashboard?after=0&limit=200 combines state, metrics, agents, agreements, bundles, benchmark result and one event page at a single revision. Subsequent event pages use the events cursor. A step publishes up to max_events records. Pending includes the queued generator continuation. Internally one attempt is computed ahead. The first commit event publishes all three agreements atomically. Interruption discards unpublished work and releases exposed holds. A disruption can close the remaining notifications for an already committed transaction before applying the batch. Reset advances the event cursor.

For an executable API example see test_live in backend/tests/test_c.py. It injects S1 and L1 changes during paused work, retries commands, verifies pagination, and checks reservation conservation.

Recovery validates the entire batch, checks promised dates and prioritizes oversubscribed resources shared by fewer bundles, newest first within a resource. Each unsupported bundle loses all three agreements. Fixed-price deals survive cost changes. Replacement negotiations target outstanding demand and retain valid commitments. A failed primary bundle attempt records fallback once against its last negotiation, tries a smaller quantity when allowed and searches other paths. Episode fallback percentage divides distinct triggered primary sessions by all terminal bilateral sessions including retries, or null without negotiations. The planner caps passes at five, pair attempts at two per pass and episode events at 5000. It can leave feasible demand unserved.

POST /api/v1/simulations/demo creates an isolated normal plan. Only the proven CBC solution for the identical built-in starting inputs is cached per process. Use Run benchmark for a fresh solve. Each tab owns a distinct token. Switching scenarios and closing a tab request authenticated session cleanup. Missed cleanup falls back to idle expiry. This supports independent visitors, not shared editing. The in-memory service requires one worker. Sessions expire after one idle hour or a restart. The service caps sessions at 64 and commands at 10000 per session.

## Independent CBC comparison

From backend, install requirements.txt in the active environment. PuLP 3.3.0 includes the CBC binary on the tested Windows x64 platform. Verify availability and run the suite with

```powershell
& $py -c "import pulp; print(pulp.listSolvers(onlyAvailable=True))"
& $py -m pytest -q
& $py -m app.compare > comparison.json
& $py -m app.compare combined_shock
```

app.compare runs each fixture, applies its demo batch when present and reports both plans at the same revision. Runtime and identifiers vary. app/optimizer.py receives a deep copy of current scene totals, independent of held or committed amounts. Each integer path uses one supplier, manufacturer, carrier and retailer. Admission checks links, timing, seller floors, buyer ceilings and margin using fixed fixture benchmark prices. Procurement and purchase budget constraints use those transfers. CBC minimizes shortage, then fixes the proven minimum and minimizes resource cost. Both stages have five-second solver limits each. A validated first-stage plan can be returned as FEASIBLE_NOT_PROVEN if the cost stage fails. Inspect both stage statuses. A missing solution has null metrics.

GET /api/v1/simulations/{id}/metrics returns current metrics and revision-tagged snapshots. POST /api/v1/simulations/{id}/benchmark with the regular command envelope and "snapshot" set to "current" runs CBC without advancing revision. GET the same URL for the stored result. Compare revisions before display. Stale results keep their original revision and include a warning. Reset clears the stored result. See tests/test_d.py for authenticated requests.

Both plans use integer paise for total supplier, conversion and carrier operating cost. Procurement spending is the separate material transfer total. Jain fairness uses fulfillment fractions for positive-demand retailers. Tied optima can give different splits. Average satisfaction is the mean of active agents' quantity-weighted bilateral utilities at acceptance. Coverage is their share of all agents. Per-agent scores stay internal. Negotiation rates and rounds cover the current episode. Preservation measures the fraction of previously active bundles still active, equivalent to counting their three linked agreements. Recovery time sums command processing, excluding idle time. CBC runtime includes model creation and solver startup. Cost changes revalue current resource use while signed prices stay fixed. Undefined ratios are null.

### Accounts and concession strategies

Guest simulations remain independent. Sign in or create an account (3–32 letters, digits, hyphens or underscores and a 12–128 character password). Open My runs after completion to save a summary. The latest 50 summaries show units, system cost, rounds, strategy and revision. Saving the same revision twice creates one record. Live simulations and event streams remain in memory. Refresh requires another login. Account tokens expire after one hour.

SQLite defaults to ~/.resilientchain/accounts.sqlite3. Set RC_DB to an absolute private database file path to override. Mount persistent storage at /data for Docker, writable by UID 10001. On Render, accounts stay disabled until RC_DB is set. Use a persistent disk with RC_DB=/data/accounts.sqlite3, HTTPS and one worker. Back up that disk privately. Do not store the database under frontend/dist. The single-process login throttle allows 20 attempts per client address per minute. Check proxy address handling before public use.

Changing the strategy starts a fresh session. Save completed results before switching. Linear, early and late concessions use normalized round progress raised to 1, 0.5 and 2 respectively to adjust price and acceptance thresholds. Feasibility checks and deadlines remain unchanged. First-round agreements can be identical. Try the deadlock scenario to inspect counteroffers.
For managed PostgreSQL set RC_DATABASE_URL as a private Render environment variable with a dedicated PostgreSQL connection URI and leave RC_DB unset. The service uses SSL and creates the three tables on first access. Local SQLite data is not uploaded.
