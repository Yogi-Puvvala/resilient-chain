# ResilientChain repository instructions

Read PROJECT_CONTEXT.md, docs/PRD.md, docs/ARCHITECTURE.md, docs/CONTRACTS.md, docs/TEST_PLAN.md and fixtures/scenarios.json before implementation. Those files are the authoritative specification; original organizer requirements are summarized and mapped in the PRD. If contradictory, preserve official requirements first, then contracts, then architectural recommendations. Flag conflicts and update documentation with user approval before breaking interfaces.

## Working rules
- Build and test incrementally. Begin with the smallest end-to-end vertical slice. Inspect existing files; do not overwrite working modules or rewrite unrelated code.
- Core algorithm is real mathematical bargaining between autonomous agents, not LLM conversation or hardcoded data. No runtime paid AI API.
- Backend owns all business decisions; frontend only requests commands and renders actual outputs.
- Agents receive their own private state and public/messaged information only. Never pass a full simulation with other agents' secrets to a policy.
- Resource accounting has a single authoritative ledger. Provisional acceptances never count as fulfillment. Atomic bundle commitments, rollback and idempotency are mandatory.
- Hard constraints are never softened by utility/concessions. Bound offers, retries, recovery passes and event count. Report fallback and shortage transparently.
- Baseline must solve real optimization on an independent copy of identical conditions, not on leftover reservations. Use the same physical constraints and cost/fairness definitions.
- Planned delivery is not actual physical delivery. Never fabricate solver status, outcomes, tests, metrics or demo logs.
- Use integer paise and integer units/days, snake_case JSON, explicit enums, and null for undefined metrics. Do not silently alter contracts.
- Keep dependencies minimal. Prefer a single-process FastAPI app, React/TypeScript, in-memory sessions, PuLP/CBC. Do not add infrastructure without a reason.
- Maintain README with reproducible setup, commands and limitations. Test install/build on a clean environment; use a single deployed worker with in-memory state.
- Never store secrets in code, browser bundles, logs or Git. No destructive commands or deployment actions without the owner's approval.

## Milestone reporting
For each task, list changed files, requirements addressed, commands executed and raw pass/fail summary, known limitations, and next integration step. If a test was not executed, explicitly say so. Fix critical defects before polishing the UI. Provide testable commit SHA to the independent tester.
