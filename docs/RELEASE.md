# ResilientChain release · PS-05

## Scope and gates

[Live dashboard](https://resilient-chain.onrender.com/) · [Public repository](https://github.com/Yogi-Puvvala/resilient-chain)

 The organizer requirements used here are the v1.1 PRD summaries. No original organizer PDF or external tester report is included in this checkout.

| Gate | Evidence to inspect |
|---|---|
| R1 · T01 | test_b.test_normal verifies four linked roles. Policy receives one participant's snapshot and the request. |
| R2 · T02 | test_trace, test_counter_changes_commit and test_normal connect offers to actual terms. Failed requests hold no active allocation. |
| R3 · T03 | test_utility checks 0.625, endpoints, flat price and hard rejection. |
| R4 · T04–05 | test_live, test_individual, test_cost_and_repeat, test_atomic exercise live shocks and batch rejection. |
| R5 · T06 | test_workflow and test_api check the browser, revision-tagged snapshots, stale comparisons and ledger visibility. |
| R6 · T07 | test_public and test_negotiation_publication check DTOs, auth and private fields. Commercial offers and approved aggregate metrics are public to that session. |
| R7 · T08 | test_fallback and test_mobile_deadlock check bounded failure, 18 fallback triggers in 72 terminal sessions and no leaked reservations. |
| R8 · T09–10 | test_oracles and test_one_path check real CBC, independent inputs, cost, capacity, budget and fairness. |
| R9 · T11–12 | test_cascade, test_impossible_and_restore and test_interruption check batch invalidation, preservation and fresh negotiations. |
| T13–15 | test_concurrency_and_cancel, test_rollback, test_every_initial_boundary and test_interrupted_negotiation check rollback, stale offers and hold release. |
| T16–19 | test_changed_command_payload, test_session_isolation_and_conflict, test_atomic, test_live and test_business_replay cover retry identity, reset, validation and reproducibility. |
| T20 | test_zero, test_timeout, test_partial and test_bad_incumbent. Failure paths use controlled solver responses. |
| T21 | Clean checkout, pinned dependencies, frozen UI lockfile, preflight, backend and browser tests. |
| T22 | Hosted Chrome judge workflow passed on Render, including pause, step, resume, history, combined recovery, stale benchmark detection, fresh CBC results and reset. Repeat the full suite after each deployment. |
| T23 | Public main branch, README, architecture, sample fixtures and Render HTTPS origin verified. |

## Single-service deployment

Build from the source repository root on a Linux x86-64 Docker host. The multi-stage Dockerfile builds the dashboard with Node, installs pinned Python packages and tests CBC as a non-root user. The final image serves FastAPI and frontend/dist together. The container image must pass its build and health checks before public rollout. Guest simulations run without a database. To enable accounts and saved runs on Render, set RC_DATABASE_URL privately to the PostgreSQL connection URI and leave RC_DB unset. Local accounts default to SQLite. Mount a persistent volume if using SQLite in Docker.

```sh
docker build --platform linux/amd64 -t resilientchain:rc .
docker run --rm -p 127.0.0.1:8000:8000 -e PORT=8000 resilientchain:rc
```

For a native host, build the UI as in the README, install backend/requirements.txt, then from backend run `python -m app.preflight` and `python -m app.serve`. The server binds to RC_HOST (default 0.0.0.0) and PORT (default 8000). Set one replica with one worker. Route the public HTTPS root to that port and use GET /api/v1/health for readiness. Preserve Authorization headers. POST commands require Content-Length and accept up to 32 KiB. Avoid caching API responses. Configure host request throttling and restrict deployment access to the release owner. Keep request bodies and tokens out of logs.

Only frontend/dist is static. Never publish the repository root as a static site. Synthetic source fixtures expose private test inputs to repository readers. The privacy boundary is inside simulation decisions and session APIs. Sessions expire after one idle hour. The service caps concurrent solver calls at two. Restart or replacement clears active simulations. Saved run summaries persist in the configured database. A 429 means the service reached a limit. Retry later with the same command ID if nothing changed. This is a demo service with no availability guarantee.

## Verify a hosted revision

Once authorized and online, run from backend with the QA environment, Chrome and Playwright installed. Set RC_TEST_URL to the exact HTTPS origin of the deployed candidate. This creates test sessions and runs CBC. Only target your own deployment.

```powershell
$env:RC_TEST_URL="https://resilient-chain.onrender.com"
Invoke-RestMethod "$env:RC_TEST_URL/api/v1/health"
& $py -m pytest -q browser
```

Confirm the root serves the dashboard and the API reports the same revision for an up-to-date benchmark. Record browser, URL, commit and test output. Recheck T22 and T23. If the build, CBC or judge workflow fails, return to the previous working image and restart the demo from a fresh session. Local sessions cannot be migrated.

## Local fallback

Launch the extracted Windows demo with 64-bit CPython 3.14 on Windows from a short writable path using `./run-local.ps1` in PowerShell. The offline archive contains the compiled UI and pinned Windows wheels. Its first run creates an isolated environment. The source-only archive instead requires network access for initial setup. The UI is at http://127.0.0.1:8000/. Keep the terminal open. Stop with Ctrl+C.

Follow the README judge workflow. The essential evidence is the S1/L1 combined batch, cancellation of all three unsupported agreements, preserved commitments, new negotiated terms and 20 unfilled units. The centralized objective prioritizes fulfillment, then resource cost. Multiple optimal retailer splits are possible. Demonstrate the incompatible-reservations fixture to explain why bounded failure is necessary. No physical deliveries are executed.
