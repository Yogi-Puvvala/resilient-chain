# Architecture & algorithms (v1.1)
## 1. High-level design
Browser dashboard (React) → FastAPI REST → per-session SimulationEngine (step + ordered events) → autonomous agents / NegotiationEngine → atomic AgreementLedger → RecoveryEngine. Independent CentralizedOptimizer and MetricsEngine read immutable snapshots. Scenario fixtures initialize state; no runtime database required. One worker so in-memory sessions remain consistent.

## 2. Suggested repository layout
```
resilientchain/
  AGENTS.md
  PROJECT_CONTEXT.md
  START_HERE.md
  AI_PROMPTS.md
  docs/{PRD,ARCHITECTURE,CONTRACTS,TEST_PLAN}.md
  fixtures/scenarios.json
  backend/
    app/
      main.py
      domain/{models,enums,schemas}.py
      agents/{base,supplier,manufacturer,logistics,retailer}.py
      negotiation/{engine,utility,concession}.py
      agreements/{ledger,manager,dependencies}.py
      simulation/{engine,events,sessions,scenarios}.py
      recovery/{disruptions,replanner}.py
      evaluation/{optimizer,metrics}.py
      api/{simulation,benchmark}.py
    tests/
    requirements.txt
  frontend/
    src/{components,pages,services,types,hooks}/
    package.json
  README.md
  Dockerfile
  .gitignore
```
Consolidate files if helpful. Domain models depend on no web framework. Agents do not import orchestrator or optimizer. Ledger validates only; it does not choose commercial terms. Backend API serializes public DTOs; UI does not compute allocations. Metrics and baseline use readonly snapshots.

## 3. Agents and decisions
Supplier sells material: private cost/reservation, stock; aims at profit and utilization. Manufacturer buys input and transport, sells finished goods: budget, capacity, private cost, reservation, margin. Logistics sells shipments: private cost/minimum rate, capacity, transit duration. Retailer buys landed products: private maximum price and budget, demand, deadline.
Base interface: public_state(), propose(request, local_snapshot, round), evaluate(offer, local_snapshot, round) → ACCEPT, COUNTER_OFFER or REJECT; on_disruption and on_commit receive only local information. A sender must endorse its own proposed offer (hard-constraint valid, utility acceptable for that round). Receiver independently decides. The orchestrator never reads a counterparty's private terms to select its bargaining price. Internal evaluator/ledger may access privileged needed inputs only for feasibility/accounting; no private details in outgoing messages.

## 4. Utility and concession
For feasible offer o, U = wp*P + wq*Q + wt*T + ws*S, with nonnegative weights summing to one. Clip each score to [0,1]. Seller price P = clip((p-min)/(target-min)); buyer P = clip((max-p)/(max-target)). If denominator is zero, use 1 for acceptable price, else 0. Q = clip(q/desired_session_quantity), require desired > 0. T = clip((latest-delivery)/(latest-ideal)), with binary score if equal. S = 1 for new agreements; during replacement S = 1-clip(abs(new_q-old_q)/max(old_q,1)). Price/margin/quantity/budget/deadline hard constraints take precedence. Seller product floor can be estimated locally from their own expected inputs, but final bundle validates actual aggregate margin.
Weights (price, qty, time, stability): supplier (.50,.25,.15,.10), manufacturer (.35,.30,.25,.10), logistics (.50,.30,.15,.05), retailer (.35,.35,.25,.05).
Round r=1..R, R=10 default (R=1 treated as final concession): f=((r-1)/(R-1))^beta; beta=1 default. Seller scheduled price target-(target-min)*f, buyer target+(max-target)*f. Round money to integer paise inside acceptable range. Threshold = start-(start-floor)*f. Defaults 0.80 to 0.40; urgency may lower beta (P1) but never hard limits. Candidate sender price may also use last counterparty offer if feasible and acceptable to sender. For quantity and timing choose candidate requested/capacity-clipped/reduced quantities and feasible delivery options derived from own state and public offers. Evaluate local feasibility and utility, reject identical previously sent terms; if no qualifying candidate, yield or reject with reason. No expectation of universal convergence.

## 5. Negotiation pseudocode
- Make session with buyer, seller, agreement type, requested quantity, earliest/latest feasible delivery window and fixed desired quantity. Start REQUEST, then seller OFFER; if unable to propose, terminate.
- For each delivered offer: receiver checks local hard restrictions, calculates utility/threshold, emits ACCEPT or policy-generated COUNTER_OFFER/REJECT. Each offer references unique ID and superseded offer. Only accept the current offer. Record sender/receiver/terms and sanitized decision reason.
- Bound by 10 offer rounds; skip duplicates; expire at limit. Acceptance creates provisional terms, not a delivery promise. Only ledger can emit COMMIT.
- On failure try a bounded alternate partner or smaller feasible request; record FALLBACK_TRIGGERED once for each failed primary negotiation. Do not force acceptance.
- Keep state incremental; each step advances one or more real decision events. No scripted sample dialogue in production.

## 6. Planning and reservations
Use single supplier + manufacturer + logistics + retailer per bundle; split retailer demand into multiple bundles. All paths allowed in default fixture, other fixtures may restrict paths. Retailer chooses manufacturer from advertised prices/capacities; manufacturer estimates input and freight and negotiates provisional PRODUCT terms, then MATERIAL and TRANSPORT; if quantity differs, renegotiate matching product quantity. Per bundle quantities and timing must agree and all prices be accepted. End-to-end day = material lead + conversion days + freight duration (start day 0). Negotiate feasible promised delivery within deadline, not imaginary accelerated transit. Material delivery day >= lead, product delivery >= material delivery + production + freight; transport pickup >= material delivery + production.
- Ledger tracks total and active holds/committed reservations per supplier stock, M production capacity & procurement budget, L transport capacity, R demand & purchasing budget. Available = total - holds - committed. Budgets reserve material payment for M, product payment for R. Freight and conversion paid out of manufacturer margin; no independent cash constraint modeled. All money in paise.
- Holds scoped to bundle ID; held provisional material/transport/retail resources must be released if bundle fails. Only active validated complete bundles count in fulfillment. Commit all 3 agreements + reservations atomically under per-session lock, after validating versions, matching q, legal links, timing, price limits, actual margin, budgets, capacity, demand. Reject duplicate commits; release once. Avoid lock reentry deadlock: one top-level command lock or reentrant lock.
- Stable tie-break agent IDs. Eligible partners chosen using public estimates only. Attempt each pair <=2 per recovery pass, max 5 passes, <=5000 total events per planning/recovery episode. Report unmet demand. Cost computed from committed bundles only. The MVP models planning, not actual execution or consumption.

## 7. Disruption & recovery
Apply validated batch as one transaction to resource totals; if any item invalid reject whole batch. Invalidate in-flight offers/holds touching changed resources before proceeding. Compare active reservations to new capacity/demand; deterministic rule (newest commitments first, stable ID) mark bundles that make resources overcommitted. Change cost for future proposals; existing fixed-price contracts not automatically void unless infeasible under modeled rules. Track explicit reason. For impacted bundle, mark all 3 linked agreements AT_RISK, exclude from planned fulfillment, release affected bundle reservations exactly once, then cancel or mark superseded after replacements. Keep unrelated feasible commitments. Traverse graph (bundle dependencies or BFS over agreement IDs; O(V+E)) and emit events linking original material/product/transport commitments. Initiate genuine replacement negotiations for unmet retailer demand using current resources. Use max passes/events and fallback; explicitly report unresolved shortages. P1 may preserve unaffected quantities within a bundle; P0 complete bundle revision is sufficient. Snapshot original plan before shock, after invalidation, and after recovery. If full-network rebuild is needed as fallback, disclose the policy and show dependency/renegotiation chain.

## 8. Centralized baseline
Path p=(s,m,l,r) is feasible if allowed links exist, lead+conversion+freight <= retailer deadline, fixed transfer prices respect reservations and manufacturer margin. Let integer x_p>=0; retailer shortage u_r>=0 integer. Use the current total capacities/budgets and demand copied independently from scene, NOT unreserved remainder after decentralized commitments. Model all four resource totals:
- sum x_p for each supplier <= stock; each M <= production; each L <= transport; each R + u_r = demand.
- sum x_p*material_transfer_price_s for each M <= procurement_budget; sum x_p*product_transfer_price_m for each R <= purchase_budget.
- Each unit uses one raw and one product, so path variable enforces material conservation. Exclude paths not meeting time or price feasibility. Use fixed public benchmark terms specified in fixture; full information is used for cost and eligibility.
Stage 1 minimize sum u_r. If proven optimal, Stage 2 fix sum u_r at that optimum and minimize sum x_p*(supplier unit resource cost + conversion cost + logistics unit resource cost). Use PuLP CBC; verify solver present early, 5s per stage target timeout. If timeout/non-optimal, report status; only validated feasible incumbent can be shown, no optimality claims; if none return null metrics. Use deterministic secondary tie handling where practical. No private-state access from agents to benchmark. Use same physical constraints as agent plan; explicitly disclose fixed transfer prices vs negotiated terms.

## 9. Metrics (same definitions for both)
planned_fulfillment_units = sum of active valid bundles or baseline path x; fulfillment_rate = 100*units/total demand (null for zero demand); shortage = demand-units. System cost = sum quantity*(supplier cost+conversion cost+freight operating cost), not commercial transfers; also show procurement spending separately. Cost per unit = null when zero units. Delay: quantity-weighted positive lateness relative to deadline; null if none fulfilled; with hard deadlines it should be 0, so also expose delivery lead time. Retailer fairness Jain = (sum f_r)^2 /(n*sum f_r^2), f_r=served_r/demand_r for retailers with positive demand; null if no positive demand or all zero. Also report each fulfillment fraction. Agent satisfaction diagnostic = quantity-weighted utility of valid accepted agreements per agent; no agreement/null when not applicable; disclose coverage; centralized agent utility only if identical term scores available, otherwise null. Primary fairness is retailer fairness, not mean agent utility. Negotiation success rate = committed sessions / terminated sessions*100; fallback rate = distinct failed primary sessions invoking fallback / terminated sessions*100; null if denominator zero. Count rounds, compute-only runtime, agreement preservation, constraint violations (ignore cancelled records, mark at-risk separately).
Snapshot metrics before shock, after invalidation and after recovery; benchmark revision and snapshot must match what is compared.

## 10. Frontend
One dashboard with Overview, Negotiations, Agreements, Disruption Lab, Benchmark views/tabs. Fixed role-colored graph; real active edges from agreements and offer events; selectable nodes with role and public resource state. KPIs: planned fulfillment, cost, retailer fairness, shortage, fallback, recovery runtime. Scenario select, Start/Pause/Resume/Step/Reset controls; bounded autoplay calls one step at a time and fetches events/state, no overlapping requests. Shock form accepts several changes in one batch; compare snapshots; benchmark chart and real solver status. Empty/loading/errors shown clearly; null → N/A. No production mock values. Verification: desktop and smaller screen, no horizontal clipping of core controls.

## 11. Deployment and privacy
Prefer one Docker/native service hosting FastAPI and compiled frontend, one worker, same-origin /api/v1, bind to provider port; health endpoint. Dev mode can use limited origin list and frontend proxy. Configure dependency versions after actual install/tests and include local instructions. Keep local backup. In-memory sessions expire; process restart loses history; disclose. Session token required on session endpoints; never expose private agent values or full fixture JSON via API/static hosting. Restrict maximum sessions, input size, event limits and rate; no environment secrets in frontend. Simulator privacy within one process is a modeling boundary, not enterprise security. Optional SQLite persists scenario/event snapshots only after stable MVP.
