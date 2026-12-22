# ResilientChain — start here
**IGNITE 2026 • PS-05 • Two-laptop workflow • Specification v1.1**

This is a documentation-only starter pack, not an application. Copy its contents into the root of one shared GitHub repository. The documents consolidate Phases 1–5 and resolve implementation ambiguities for a two-person workflow. The original 25-hour event duration is known; actual remaining time is not.

## On laptop 1 — Yogi / Codex (developer)
1. Create an empty repository named `resilientchain` (or use your existing project; do not overwrite unrelated files).
2. Copy this pack into the root. Commit the documents first.
3. Open that repository in Codex. Paste the **Codex kickoff prompt** in AI_PROMPTS.md.
4. Ask Codex to work through one milestone at a time: implement, run tests, report evidence, commit only verified increments. You own integration, implementation and release. Start with an actual two-agent negotiation, not UI screenshots.
5. Push each working milestone to the shared remote. Give your friend the exact commit SHA and run instructions.

## On laptop 2 — friend / Gemini (independent tester)
1. Clone the same repository or obtain the current source ZIP and exact tested commit SHA. Read PROJECT_CONTEXT.md, docs/PRD.md, docs/ARCHITECTURE.md, docs/CONTRACTS.md, docs/TEST_PLAN.md and fixtures/.
2. Paste the **Gemini QA kickoff prompt** from AI_PROMPTS.md. Prepare tests while development starts.
3. Pull the latest agreed testable commit. Run the application and tests on your laptop. Gemini reviews code and writes test cases; you actually execute the tests. Never report a pass merely because Gemini says it should pass.
4. Send every defect using the template in docs/TEST_PLAN.md. Re-test the exact fixed commit and regression cases. Do not patch production modules in parallel unless Yogi explicitly delegates them.

## Repository workflow
- Yogi owns production code; friend owns independent test reports and optional QA-only tests.
- Use `main` for stable versions; Yogi develops on `dev` or short task branches. Friend tests a pinned commit and may use `qa/tests` for test-only changes.
- Never commit credentials, virtual environments or node_modules. No secrets are needed by the core simulation.
- A task is done only when code runs, tests pass, requirements are traceable, and the integrated workflow works with real results.
- Keep a local demo backup even after deployment. A public URL remains a mandatory submission requirement.

## Documents in this pack
| File | Purpose |
|---|---|
| AGENTS.md | Persistent repository instructions for Codex |
| PROJECT_CONTEXT.md | Compact single source of truth |
| docs/PRD.md | Product scope, official requirements, acceptance criteria |
| docs/ARCHITECTURE.md | Engine design, algorithms, optimization, UI and deployment |
| docs/CONTRACTS.md | Domain objects, events and complete REST contract |
| docs/TEST_PLAN.md | Independent QA protocol, test matrix, oracles, bug template |
| fixtures/scenarios.json | Proposed deterministic synthetic source data and scenario changes |
| AI_PROMPTS.md | Copy-paste implementation, review, debugging prompts for both laptops |

## Work in vertical slices using remaining time
| Remaining time fraction | Developer (Codex) | Independent tester (Gemini) |
|---|---|---|
| 0–10% | Foundation: initialize repo, API shell, schema, environment, smoke build | Check official requirements; independently compute fixture expectations |
| 10–35% | Agents, bilateral bargaining, ledger, full normal order bundle | Unit tests for utility, negotiation, reservation; reproduce failures |
| 35–55% | Four-role simulation, disruptions, fallback, event history | End-to-end normal/shock/deadlock, state isolation |
| 55–70% | Centralized MILP and metrics; integrate minimal dashboard | Verify solver, fairness, plan validity, API/UI agreement |
| 70–85% | Complete UI, public deployment, fix critical issues | Independent browser/API validation, all R1–R9 |
| 85–100% | Freeze features, rehearse demo, submit | Release checklist, regression, test public URL and backup |

If time runs short: cut animations, persistence, extra strategies, LLM features and custom scenario editors first. Use simple CSS and a network with fixed positions; use step-driven HTTP rather than real-time sockets. Never cut the solver, actual negotiation, privacy, multi-agent shock, bounded failure or judge interaction. Reserve the final quarter for integration/release; start deployment early.
