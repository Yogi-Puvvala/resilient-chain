# Frozen domain, event and API contracts (v1.1)
This contract supersedes illustrative Phase 4 JSON where inconsistent. Implement minimal schemas from this document first. All examples are illustrative, not engine outputs. Keep Python domain objects and API DTOs distinct. The frontend uses TypeScript equivalents.

## Conventions
Identifiers strings; within simulation S1/M1/L1/R1, unique offer/session/agreement/bundle IDs; integer quantity; all money keys ending _paise are integer INR minor units; day numbers nonnegative integers; ratios 0–1, percentage fields 0–100, runtimes milliseconds; snake_case. null = undefined/not applicable. No currency formatting until UI.

Enums:
- AgentRole: SUPPLIER, MANUFACTURER, LOGISTICS, RETAILER.
- AgreementType: MATERIAL, PRODUCT, TRANSPORT.
- SimulationStatus: READY, RUNNING, PAUSED, REPLANNING, COMPLETED, FAILED.
- NegotiationStatus: OPEN, ACCEPTED, COMMITTED, REJECTED, EXPIRED, FAILED.
- AgreementStatus: PROVISIONAL, COMMITTED, AT_RISK, SUPERSEDED, CANCELLED.
- ReservationStatus: HELD, COMMITTED, RELEASED.
- MessageType: REQUEST, OFFER, COUNTER_OFFER, ACCEPT, REJECT, COMMIT, CANCEL, RENEGOTIATE.
- DisruptionType: STOCK_CHANGE, DEMAND_CHANGE, COST_CHANGE, CAPACITY_CHANGE, DELIVERY_DELAY.

## Domain objects
| Object | Required fields |
|---|---|
| Scenario | scenario_id, name, seed, agents (private+public configs), allowed links, benchmark terms, initial changes if any |
| Simulation | simulation_id, scenario_id, status, revision, logical_clock (event steps), latest_event_sequence, phase, pending_events, seed |
| PublicAgent | agent_id, role, name, status (ACTIVE, AFFECTED, RENEGOTIATING), resource_kind (STOCK, PRODUCTION, TRANSPORT, DEMAND), total_units, held_units, committed_units, available_units, deficit_units, advertised_unit_price_paise (null permitted), lead_time_days (null permitted) |
| PrivateAgent | own cost, reservation/target prices, allowed buying maxima, budget, margin, utility weights, concession thresholds/beta; no global state access |
| AgentRequest | negotiation_id, buyer_id, seller_id, type, quantity, earliest_day, latest_day, public counterpart data and own resource view |
| Offer | offer_id, negotiation_id, sender_id, receiver_id, buyer_id, seller_id, agreement_type, quantity, unit_price_paise, delivery_day, round, previous_offer_id (nullable) |
| Decision | action (ACCEPT, COUNTER_OFFER, REJECT), offer_id, reason_code, counteroffer (nullable), internal utility (not in public DTO) |
| Negotiation | negotiation_id, bundle_id, buyer_id, seller_id, agreement_type, status, round, max_rounds, current_offer_id, fallback_invoked |
| Agreement | agreement_id, bundle_id, negotiation_id, type, seller_id, buyer_id, quantity, unit_price_paise, delivery_day, status, version, supersedes_id (nullable) |
| Bundle | bundle_id, supplier_id, manufacturer_id, logistics_id, retailer_id, quantity, material_agreement_id, product_agreement_id, transport_agreement_id, status, delivery_day, prior_bundle_id (nullable); transport buyer=M, seller=L |
| Resource | resource_id, owner_id, type (STOCK, PRODUCTION, TRANSPORT, DEMAND, PROCUREMENT_BUDGET, RETAIL_BUDGET), total, held, committed, available, deficit |
| Reservation | reservation_id, bundle_id, agreement_id, resource_id, amount, status |
| Dependency | upstream_agreement_id, downstream_agreement_id, supported_quantity; bundle linkage required |
| Disruption | disruption_id, type, agent_id, old_value, new_value |
| Event | event_id, simulation_id, sequence, type, logical_clock, correlation_id, causation_id (nullable), negotiation_id (nullable), sender_id (nullable), receiver_id (nullable), payload |
| MetricsSnapshot | see API definition below |
| BenchmarkResult | see API definition below |

Available units = max(0,total-held-committed); deficit = max(0,held+committed-total); never use clamping to conceal invalid terminal commitments. Resources for budgets use paise amounts rather than units. Deduplicate commands, commit operations and releases.

## REST API
Base /api/v1. JSON. Session creation returns opaque session_token; send Authorization: Bearer <session_token> on subsequent session endpoints. Do not log tokens. Use secure random token if deployed. API state uses revision starting at 0 and increasing on each successful mutation. Every mutation after creation accepts command_id (client-generated unique string), expected_revision integer. Repeat same command_id and identical request returns cached result (no repeated effects); same ID with different data returns 409. Reject stale revision before processing, except exact cached retry. Under session lock. GET endpoints are readonly.

| Method | Path | Request | Response |
|---|---|---|---|
| GET | /health | None | {status:"ok"} |
| GET | /scenarios | None | {scenarios:[{scenario_id,name,description}]} (public summary only) |
| POST | /simulations | {scenario_id, seed?, config?} | 201 State + session_token |
| GET | /simulations/{id} | None | State |
| POST | /simulations/{id}/start | command envelope | State; enqueue real initial planning |
| POST | /simulations/{id}/pause | command envelope | State; stop autoplay/progression at boundary |
| POST | /simulations/{id}/resume | command envelope | State; resume current planning/recovery mode |
| POST | /simulations/{id}/step | envelope + max_events (1..50) | State + processed_events |
| POST | /simulations/{id}/reset | command envelope | State, initial scenario restored; clear UI cursors/history |
| GET | /simulations/{id}/agents | None | {revision, agents:PublicAgent[]} |
| GET | /simulations/{id}/negotiations | None | {revision, negotiations:Negotiation[]} |
| GET | /simulations/{id}/agreements | None | {revision, agreements:Agreement[], bundles:Bundle[]} |
| GET | /simulations/{id}/events?after=0&limit=100 | cursor, limit <=200 | {events:Event[],next_cursor,has_more} |
| POST | /simulations/{id}/disruptions | envelope + disruptions[] | State + disruption_ids, affected_agent_ids |
| GET | /simulations/{id}/metrics | None | MetricsSnapshot + snapshots array (name, revision, metrics) |
| POST | /simulations/{id}/benchmark | envelope + snapshot:"current" | BenchmarkResult |
| GET | /simulations/{id}/benchmark | None | {result:BenchmarkResult or null} |

State = {simulation_id, scenario_id, status, phase:"INITIAL"|"RECOVERY", revision, logical_clock, latest_event_sequence, pending_events}. Status transitions: READY → RUNNING → COMPLETED; pause/resume permitted while pending; PAUSED step can advance one bounded batch while otherwise staying paused; any terminal no-work status is COMPLETED. Disruption can be injected during RUNNING/PAUSED or after COMPLETED within same session; transition to REPLANNING, invalidate old reservations and queue recovery; frontend continues stepping. No actual wall clock shipping. RESET restores base + scenario initial changes (if any), clears history and increments revision; event sequences never reuse so stale cursors cannot confuse new run. GUI clears history and loads latest state on reset. If episode exceeds event limit, safely terminate with explicit reason, clean incomplete holds.

### Example: simulation creation
Request:
```json
{"scenario_id":"normal","seed":42,"config":{"max_negotiation_rounds":10,"max_recovery_passes":5,"recovery_mode":"targeted"}}
```
Response:
```json
{"simulation_id":"sim_001","session_token":"example-token","scenario_id":"normal","status":"READY","phase":"INITIAL","revision":0,"logical_clock":0,"latest_event_sequence":0,"pending_events":0}
```
### Example: advance
```json
{"command_id":"cmd_02","expected_revision":1,"max_events":10}
```
```json
{"simulation_id":"sim_001","scenario_id":"normal","status":"RUNNING","phase":"INITIAL","revision":2,"logical_clock":10,"latest_event_sequence":18,"pending_events":4,"processed_events":10}
```
### Example: simultaneous shock
```json
{"command_id":"cmd_03","expected_revision":12,"disruptions":[{"type":"STOCK_CHANGE","agent_id":"S1","new_value":30},{"type":"CAPACITY_CHANGE","agent_id":"L1","new_value":60}]}
```
```json
{"simulation_id":"sim_001","scenario_id":"normal","status":"REPLANNING","phase":"RECOVERY","revision":13,"logical_clock":44,"latest_event_sequence":95,"pending_events":3,"disruption_ids":["dis_001","dis_002"],"affected_agent_ids":["S1","L1"]}
```
Disruption values are nonnegative integers. STOCK_CHANGE only supplier; DEMAND_CHANGE only retailer; CAPACITY_CHANGE only manufacturer/logistics; COST_CHANGE changes private unit operating/resource cost in paise for supplier/manufacturer/logistics; DELIVERY_DELAY sets the modeled lead/transit/processing duration in days to new value for supplier/manufacturer/logistics. No duplicate resource changes in batch. A cost shock changes future policy, not automatically old fixed-price terms. Public disruption event may report affected role and type but omit private cost values.

### Example: public agent and agreement
```json
{"revision":24,"agents":[{"agent_id":"S1","role":"SUPPLIER","name":"Supplier A","status":"AFFECTED","resource_kind":"STOCK","total_units":30,"held_units":0,"committed_units":30,"available_units":0,"deficit_units":0,"advertised_unit_price_paise":10000,"lead_time_days":2}]}
```
```json
{"revision":24,"agreements":[{"agreement_id":"agr_101","bundle_id":"b_101","negotiation_id":"neg_101","type":"MATERIAL","seller_id":"S1","buyer_id":"M1","quantity":30,"unit_price_paise":10000,"delivery_day":2,"status":"COMMITTED","version":1,"supersedes_id":null}],"bundles":[]}
```
The second example is an abbreviated collection; real committed bundles must have all supporting agreements.

### Event envelope and payload
```json
{"event_id":"evt_19","simulation_id":"sim_001","sequence":19,"type":"COUNTER_OFFER_CREATED","logical_clock":10,"correlation_id":"b_101","causation_id":"evt_18","negotiation_id":"neg_101","sender_id":"M1","receiver_id":"S1","payload":{"offer_id":"o_12","agreement_type":"MATERIAL","quantity":30,"unit_price_paise":9500,"delivery_day":2,"round":2,"reason_code":"PREFERENCE_MISMATCH"}}
```
Emit at least SIMULATION_STARTED, REQUEST_CREATED, OFFER_CREATED, COUNTER_OFFER_CREATED, OFFER_ACCEPTED, OFFER_REJECTED, NEGOTIATION_EXPIRED, RESOURCE_RESERVED, RESOURCE_RELEASED, AGREEMENT_COMMITTED, AGREEMENT_AT_RISK, AGREEMENT_CANCELLED, AGREEMENT_SUPERSEDED, DISRUPTION_APPLIED, RECOVERY_STARTED, FALLBACK_TRIGGERED, RECOVERY_COMPLETED, METRICS_UPDATED, SIMULATION_COMPLETED, SIMULATION_RESET. Use public reason codes such as PRICE_UNACCEPTABLE, CAPACITY_UNAVAILABLE, DEADLINE_INFEASIBLE, UTILITY_BELOW_THRESHOLD, ACCEPTABLE, ROUND_LIMIT, NO_ALTERNATIVE, CONSTRAINT_CONFLICT. Do not send exact confidential thresholds/costs or private utility breakdown to competitors or public logs; aggregate metrics are fine. Shock/recovery events include affected agreement/bundle/agent IDs and causation; commitment includes agreement ID(s), bundle ID, q, terms. All payloads JSON serializable; sequence strictly increasing. API returns cursor = last returned sequence or requested cursor if no events.

### MetricsSnapshot
```json
{"simulation_id":"sim_001","revision":24,"demand_units":180,"planned_fulfillment_units":160,"unfulfilled_units":20,"fulfillment_rate":88.8889,"total_system_cost_paise":1740000,"procurement_spending_paise":null,"cost_per_fulfilled_unit_paise":10875,"retailer_fairness_index":0.999802,"retailer_fulfillment":[{"agent_id":"R1","demand_units":100,"fulfilled_units":90},{"agent_id":"R2","demand_units":80,"fulfilled_units":70}],"average_satisfaction":null,"satisfaction_coverage":null,"average_delivery_day":4,"average_delay_days":0,"negotiation_success_rate":75,"average_rounds":4.2,"fallback_rate":25,"fallback_count":1,"replanning_time_ms":142,"agreement_preservation_rate":66.67,"constraint_violations":0}
```
Numbers above are illustrative schema placeholders, not measured application results. The fairness value is computed from the displayed retailer allocations. Compute metrics from state per ARCHITECTURE; keep full precision internally; round for display. Costs are integer paise except per-unit ratio may be float. Fairness undefined for all-zero fulfillment. GET metrics returns these fields plus snapshots[] with name INITIAL_PLAN, AFTER_SHOCK, AFTER_RECOVERY and nested metric records without recursive snapshots.

### Benchmark result
```json
{"benchmark_id":"bench_001","simulation_id":"sim_001","revision":24,"solver_status":"TIMEOUT","information_model":"FULL_INFORMATION_FIXED_PRICES","stage1_status":"TIMEOUT","stage2_status":null,"runtime_ms":5000,"allocations":[],"metrics":null,"limitations":["Illustrative response when no validated incumbent is available."]}
```
Use solver_status OPTIMAL, FEASIBLE_NOT_PROVEN, INFEASIBLE, TIMEOUT or ERROR. In a real optimal response metrics must be populated. Validate incumbent on timeout; no valid incumbent → allocations empty and metrics null. Benchmark is independent and cannot mutate simulation commercial state. It stores a result tagged with compared revision, no revision increment for read-only calculation. If scenario subsequently changes, mark benchmark stale (revision mismatch); no misleading cross-revision comparison.

### Error
```json
{"error":{"code":"STALE_REVISION","message":"Simulation revision changed","details":{"current_revision":13}}}
```
400 invalid command, 401/403 missing or wrong session token, 404 unknown scenario/session, 409 stale/invalid concurrent command, 422 input validation, 429 limit, 500 unexpected fault. Business failure belongs in events/results, not HTTP 500. Validate and sanitize all error messages.
