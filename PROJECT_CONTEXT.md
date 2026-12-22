# ResilientChain — project context (v1.1)

**Problem:** IGNITE 2026 Hard PS-05, Real-Time Multi-Agent Supply Chain Negotiation and Dynamic Replanning Engine (official PDF pp. 7 and 13). Businesses with conflicting goals and private information must negotiate price, quantity, delivery windows and capacity, then revise commitments after changing conditions.

**Solution:** ResilientChain, powered by ChainNexus: independent utility-based agents exchange structured offers and counteroffers. A ledger validates linked agreements atomically. Disruptions invalidate affected bundles and trigger actual multi-role renegotiation. A separate centralized optimization baseline measures trade-offs.

**Users:** operators (configure scenario, observe and inject shocks) and judges (inspect decisions, agreements, results and fallback). Synthetic simulation only.

## Frozen MVP decisions for two laptops
- 4 roles, default 9 agents: 3 suppliers, 2 manufacturers, 2 logistics providers, 2 retailers.
- One raw material and one product; 1:1 conversion; integer quantities; planning horizon in integer days; monetary fields are integer paise (INR, 100 paise = ₹1).
- A bundle covers one supplier, one manufacturer, one carrier, one retailer and one quantity. Three linked bilateral agreements: material, product, transport. Split orders across multiple bundles. This simplifies the earlier multi-supplier bundle model without losing split sourcing.
- Product price is landed retailer payment to manufacturer; manufacturer pays material and freight. Manufacturer margin must cover material price + conversion cost + freight.
- Planned commitments are the output; no physical shipment execution or inventory replenishment in MVP. Day 0 planning; steps represent negotiation events, not passage of physical days.
- Negotiation protocol: bounded alternating offers, role-specific private policy, hard constraints then utility, structured decision reasons. Real quantity, price and delivery changes.
- In-memory isolated sessions; one worker; REST, incremental events and client-driven steps. API contract in docs/CONTRACTS.md.
- Basic cascading recovery is P0. Cancel/replace only unsupported bundles, keep feasible bundles when practical; optimize partial preservation in P1. If targeted recovery blocks progress, use full-network renegotiation clearly labelled, showing causal chain.
- Centralized baseline: path-indexed integer allocation, maximize feasible planned units then minimize true modeled resource cost, fixed disclosed benchmark transfer prices.
- Comparable primary fairness: Jain index over retailer fulfillment fractions; agent utility/satisfaction is a separate diagnostic metric where comparable. This intentionally clarifies the earlier ambiguous cross-role utility fairness proposal.
- No LLM API, live supplier integration, training or vector DB is necessary.

## Stack
Python 3.11+, FastAPI, Pydantic, PuLP/CBC, Pytest; React+TypeScript+Vite, CSS/Tailwind, optional React Flow/Recharts. Standard Python collections for dependency traversal; NetworkX optional. Polling/step-based updates, not WebSocket infrastructure. Render or another available host; prefer one service serving compiled frontend and API.

## Team
Yogi/Codex: implement and integrate production code. Friend/Gemini: independently calculate test oracles, review changes, execute tests and report defects. One shared Git repo; no competing production implementations.

## Source of truth
PRD = goals, P0/P1/P2 and official traceability. ARCHITECTURE = algorithms, module boundaries, deployment. CONTRACTS = interfaces and units. TEST_PLAN = independently computed expectations. fixtures/scenarios.json = synthetic inputs to implement and validate. Do not confuse fixture expectations with measured performance.
