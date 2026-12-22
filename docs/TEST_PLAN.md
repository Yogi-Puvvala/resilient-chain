# Independent QA plan — Gemini laptop
## Purpose and procedure
Test the actual app at a pinned commit. Do not rely on screenshots, model claims or generated tests that have not executed. Review official PS-05 requirements in PRD. Use fixtures/scenarios.json; check implementation against independent math. Clone repository and use README instructions. If UI/backend are not ready, design tests and review domain files; label checks NOT RUN. When available run backend unit tests (e.g. from backend with python -m pytest -q), API integration, frontend build/tests, and release browser smoke test. Keep the production developer informed immediately of P0 blockers.

## Independently calculated oracles
Default fixture: total stock 240, manufacturing 220, transport 240, demand 180. Complete links; lead + conversion + transport <=5 days; benchmark price/budget feasibility holds. Thus centralized maximum 180. Cheapest supply allocation: S1 100*₹65 + S2 80*₹75 = ₹12,500. Cheapest manufacturing M1 120*₹25 + M2 60*₹30 = ₹4,800. Logistics L1 140*₹5 + L2 40*₹7 = ₹980. Total ₹18,280 (1,828,000 paise). A feasible path assignment must exist, e.g. split 100 S1/M1/L1/R1, 20 S2/M1/L1/R2, 20 S2/M2/L1/R2, 40 S2/M2/L2/R2. Full demand fairness = 1.0. Negotiation may differ on prices/costs or fulfillment due to local policy; never exceed 180.

Combined shock S1 stock 100→30 and L1 capacity 140→60: stock=170, transport=160, demand=180. Upper bound 160; shortage at least 20. With equal benchmark eligibility, optimal material cost = 30*65+80*75+50*85=₹12,200; production=120*25+40*30=₹4,200; freight=60*5+100*7=₹1,000; total ₹17,400 (1,740,000 paise). A feasible assignment is 30 S1/M1/L1/R1, 30 S2/M1/L1/R1, 20 S2/M1/L2/R1, 30 S2/M1/L2/R2, 10 S3/M1/L2/R2, 40 S3/M2/L2/R2. Retail fulfillment split is not unique; calculate Jain from the solver's actual split, not a fixed expected fairness value. Recovered negotiated units may be <160 due to policy; report actual outcome and constraints.
Single recoverable stock change S1 100→40: stock 180, production 220, transport 240, demand 180. Feasible centralized max 180, minimum cost ₹(40*65+80*75+60*85+120*25+60*30+140*5+40*7)=₹19,480. Check shock actually touches a committed supplier; if not, choose a supplier with committed stock and reduce below commitment.
Demand surge total 260: upper bound 220, shortage at least 40. Deadline/private terms may reduce attainable plan; optimization expected <=220 and exact if all paths/budgets allow. Fixture budgets were deliberately ample.
Deadlock fixture: all supplier material reservation floors ₹160, all manufacturer material maxima ₹130. No acceptable material deal; planned fulfillment 0, no surviving material/product/transport commitment. Failure bounded, fallback >0 if attempts made. Centralized fixed terms below floors → no eligible material paths, max 0; fairness undefined.

Utility hand check: seller p_min=90, target=130, p=110 → price satisfaction .5. Quantity 80/100=.8; delivery 3 with ideal=1 latest=5 → .5; stability 1. Supplier utility .5*.5+.25*.8+.15*.5+.1=0.625. If price <90, reject independently of utility. With R=10, beta=1, r=1 gives target, r=10 gives reservation. Check R=1, equal target/reservation and all zero demand.
Jain fairness for retailer fulfillment fractions [1, .75] = 1.75² / (2*(1+.75²)) = 0.98. [0,0] undefined. With both full it is 1. Resource cost excludes internal selling prices; 10 units costing 65+25+5 each = ₹950 even if buyer paid ₹1900.

## P0 acceptance matrix
| Test | Requirement | Procedure | Pass criteria |
|---|---|---|---|
| T01 | R1 | Normal run, inspect participants and source | All four roles, actual distinct policies; not central assignment disguised as agents |
| T02 | R2 | Inspect requests, offers, counteroffers, acceptance, commits | Terms and quantities match actual linked bundle; reject allocates nothing; vary price to change result |
| T03 | R3 | Hand-check utility, thresholds, round concessions | Expected scores; private limits precede utility; no scripted outputs |
| T04 | R4 | Lower stock during run or after first plan without reset | New revision, actual recovery and changed feasible plan |
| T05 | R4 | Test demand, cost, manufacturing/logistics capacity changes individually | Valid batch accepted, invalid value rejected, future cost policy changes; fixed old terms not silently rewritten |
| T06 | R5 | Inspect event history, agreements, metrics | Accepted/rejected events visible, planned fulfillment matches valid bundles, nulls labelled, Jain recomputed |
| T07 | R6 | Inspect inputs to agent policy and public API/event JSON | No other agent private values; no private data in graph/log payloads |
| T08 | R7 | Run deadlock | No infinite loop, terminal result with reason, fallback count/rate correct, no leaked holds |
| T09 | R8 | Execute central optimizer normal and combined shock | Actual solver proven optimal or accurately labelled; normal 180 and ₹18,280, combined 160 and ₹17,400 under fixture assumptions |
| T10 | R8 | Baseline after decentralized commitments | Uses total current resources independent of reserved/held state; same cost/fairness definitions |
| T11 | R9 | Apply S1/L1 simultaneous shock in same command | Both applied before recovery; actual cross-role causal events and revised bundles, no stale feasibility |
| T12 | R9 | Impossible recovery/disconnected paths | Explicit shortages, terminal state, unrelated feasible bundles remain for targeted mode |
| T13 | Reliability | Two competing requests exceed stock | No over-allocation, provisional holds not counted as final |
| T14 | Reliability | Failed bundle, repeated cancellation/commit | Rollback exactly once, no negative resources, no duplicate allocation |
| T15 | Reliability | Shock invalidates an outstanding offer/hold | Cannot commit stale offer; clean holds and replan |
| T16 | Reliability | Duplicate command and stale revision | Retry idempotent, changed payload/stale revision rejected |
| T17 | Reliability | Separate sessions + reset | No cross-session changes; reset restores fixture; no stale cursor/state |
| T18 | Validation | Negative qty/cost, incorrect role for shock, invalid batch | Structured 4xx, no partial mutation |
| T19 | Reliability | Repeat same seed and event commands | Same business decisions, quantities/terms, not necessarily IDs/timings |
| T20 | Evaluation | Zero demand/fulfillment; timeout | null undefined ratios; actual solver status, no invented values |
| T21 | General | Clean clone/start, dependency install, tests and build | Reproducible instructions work; correct solver installed |
| T22 | General | Browser judge workflow at public URL | Clean session, normal→shock→recover→benchmark, no mocks, visible history/control, no crashes |
| T23 | General | Public submission | URL, repository, instructions, architecture, sample scenarios, method/limitations |

Also verify exact budget arithmetic, deadline feasibility for each path, rounding units, session token isolation and no secret data via static files. During active recovery, AT_RISK bundles are excluded from metrics; after terminal recovery no overcommitted active resources. If actual fixture differs, recompute expectations independently and record why; do not move oracles to match bugs.

## Run evidence template
Commit SHA:
Environment / Python / Node / solver:
Scenario and exact commands:
Test IDs attempted:
PASS / FAIL / BLOCKED / NOT RUN counts:
Evidence (terminal output/response/screenshot/log):
Known limitations:
Release blockers:

## Defect report (send to Yogi)
ID and severity (Critical/High/Medium/Low):
Test ID and official requirement:
Commit SHA:
Input / initial state:
Exact reproduction steps:
Expected result (formula or contract):
Actual result and evidence:
First inconsistent event or violated invariant:
Minimal proposed fix (optional):
Regression test:
Retest commit / status:

Severity: Critical = core requirement broken, impossible/invalid plan, private info leak, app unusable. High = significant correctness/interaction failure. Medium = nonblocking loss of clarity or secondary behavior. Low = cosmetic. P0 release blockers must be fixed or explicitly disclosed; never mark a requirement complete without execution evidence.

## Final judge rehearsal (5 minutes)
1. Define the real problem and independent goals.
2. Initialize normal scenario; run real messages; show provisional vs committed terms and metrics.
3. While session remains active, reduce a committed supplier stock + a carrier capacity; show causal chain and new negotiations.
4. Explain 160 maximum and at least 20-unit shortage for the reference combined shock (if exact fixture used), then compare actual results to central solver.
5. Show deadlock fallback, privacy design and actual test evidence. Deliver live URL and local backup.
