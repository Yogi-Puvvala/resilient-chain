# ResilientChain — product requirements (v1.1)

## Vision and judging experience
A judge loads a normal supply-chain scenario, starts negotiation, follows actual agent messages and accepted agreements, injects a shortage during the run, follows cascading renegotiation, then compares revised outcomes to the original and a genuine centralized planner. The system must expose partial fulfillment and failure, not promise full recovery when impossible.

## Official PS-05 requirements (paraphrased and checked against PDF p. 7)
| ID | Official requirement | P0 implementation and acceptance |
|---|---|---|
| R1 | At least three distinct agent roles, goals, constraints and policies | Four roles with distinct local decisions; show each participating in normal planning |
| R2 | Offer/counteroffer/bid protocol affects allocations | Real messages; accepted terms correspond to committed quantities/prices; rejected terms allocate nothing |
| R3 | Measurable mechanism | Utility-based evaluation and deterministic concession policy; trace real reason codes |
| R4 | Judge changes supply, demand, cost or delivery capacity during run | Apply stock, demand, cost and capacity modifications to current session; generate new negotiation/replanning events |
| R5 | History, accepted/rejected offers, allocations, metrics | Display ordered event history, final agreement table, planned fulfillment, resource cost, retailer fairness, delay |
| R6 | Each agent has private information not directly visible to others | Local reservation price, cost and utility preferences; policies only get own state and public info; public API omits private values |
| R7 | Termination/fallback and frequency | Bound negotiations/recovery; try alternatives/reduced offers or record unresolved shortage; show actual fallback rate |
| R8 | Compare centralized baseline on cost, fulfillment and fairness | Run actual solver on equivalent scenario, independent state; compare all three metrics with disclosed information and price assumptions |
| R9 | Multi-agent shock and chain of renegotiation | Apply supplier and logistics shock in one batch; show affected material/product/transport commitments and revised decisions |

Common requirements (PDF p. 13): functional responsive app and backend as needed; working public URL; genuinely executing algorithm; judge controls and at least 3 meaningful scenarios; assumptions/data/model limitations and measured metrics; GitHub repo, setup instructions, architecture overview, sample data and short explanation. Persistent storage is only needed when use case requires it; active MVP sessions are ephemeral and this limitation is disclosed.

## User stories
- Operator: choose scenario, initialize/start/pause/step/resume/reset, inspect agent network and committed agreements, change conditions during the active session.
- Judge: observe which agent sent each offer and why its receiver accepted/rejected, inspect before/after metrics and unresolved shortages.
- Judge: change multiple resources together, see material/product/transport impact and recovery.
- Analyst: run independent centralized planner, compare cost, fulfillment, fairness, runtime; understand information-access assumptions.
- Tester: run deterministic scenarios and verify all constraints, termination and private-state boundaries.

## Priorities
| Priority | Scope |
|---|---|
| P0 | R1–R9, four role policies, genuine negotiation, atomic order bundles, bounded event processing, stock/demand/cost/capacity shocks, fallback rate, comparison solver, actual event log and usable UI, ≥3 scenarios, public deployment + README |
| P1 | More adaptive urgency, partial-bundle preservation, richer utility explanations without exposing private details, visual event animation, scenario replay/export |
| P2 | SQLite history, optional LLM explanation of computed results, extra negotiation strategies, reports or theme customization |

Explicitly out of scope: multi-SKU production, live company APIs, hardware, payments, blockchain, complex authentication, deep/RL training, microservices, real-world accuracy claims.

## Definition of done (P0)
- Initial normal fixture negotiates valid material/product/transport bundles with all four roles.
- Mid-run supplier stock reduction and simultaneous supplier/logistics shock revise actual allocations, preserve valid commitments where possible and show the event chain.
- Incompatible reservations terminate with a recorded fallback and unresolved demand if no alternatives exist.
- Central planner runs and reports real status; identical metric definitions for both.
- No feasible committed allocation exceeds stock, production, transport, demand, budgets or deadline constraints. Invalid old agreements never count as feasible.
- Public API returns no private reservation prices, costs, budgets, weights or thresholds; aggregate resource cost is permitted as a metric.
- UI is operable on judge's laptop without manual code edits, clearly labels planned fulfillment and solver/engine limitations.
- Three or more scenarios tested; public URL, repo, README, architecture, sample data included.

## Engineering targets (not official thresholds)
Core planning/recovery should feel interactive (target <3 seconds of compute for default fixture, excluding playback and network); all operations bounded; zero unresolved hard constraint violations in terminal states; deterministic business results for same seed and commands; independent session state. Never claim achieved targets until tested.
