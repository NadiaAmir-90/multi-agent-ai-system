# Improvement roadmap

Keep the existing generation and edit graphs as the baseline. Measure each change against the same briefs, revisions and provider fixtures. The targets below are proposed acceptance criteria.

## Baseline and measurement

Use the [restaurant and jewelry examples](README.md#generate-a-website), a larger supported sitemap and a replay of a failed page. Exercise a question, a literal heading change, a theme change and an added page. Run both cold and warm builds, recording approval wait separately from compute time.

| Measure | Existing source | Add next |
| --- | --- | --- |
| LLM cost | Project usage API and [usage tracking](app/utils/usage.py) | Input and output percentiles by model, agent, page count, retries and missing usage |
| Build speed | Project phase, task times and page attempts | Queue delay, global design time, per-role duration, join and QA duration |
| Reliability | QA, edit outcomes and [queue smoke test](tests/queue_smoke.py) | Duplicate deliveries, stale locks, failed commits and recovery time |
| Consistency | Wireframe validation and checked snapshots | Page-order, shared theme, navigation and unchanged-file comparisons |

Use synthetic fixtures in continuous integration. Keep live benchmarks opt-in and capped by a spending limit. Exclude prompts, credentials and private content from monitoring.

## Priority 1 — Lower cost while preserving quality

### Set output limits by role

[Model settings](app/utils/llm.py) currently allow 2,048 output tokens for the fast model and 4,096 for research and structured calls. The [wireframe agent](app/agents/execution_agents/wireframe.py) overrides the structured limit to 12,000. Output limits do not reduce input size.

1. Record actual completions, schema failures and truncation by task. Keep the current limits as a control.
2. Trial 512–1,024 tokens for routing and small edit plans, 1,024–2,048 for short proposals and 2,048–4,096 for detailed page outputs. Scale wireframes by page and section count within the existing ceiling.
3. Allow one bounded increase on confirmed truncation. Reject incomplete structured data. Keep changes behind settings until the fixtures pass.

**Acceptance** — Reduce median total tokens per successful fixture by 20% without reducing page coverage or first-pass QA success. Include retries in the comparison.

### Send less context between agents

- Build on [page contexts](app/graphs/generation_graphs/context_builder.py). Provide only the relevant sections, brand constraints, stable IDs and required cross-page destinations for each role.
- Pass compact evidence and target IDs to edit specialists. Keep full research, prior files and unrelated chat out of simple requests.
- Measure payload sizes at graph boundaries. Test that every CTA still resolves and specialists can recover necessary context.

**Acceptance** — A literal heading change uses no model calls. A copy change leaves unrelated files byte-identical. Missing evidence produces clarification.

### Extend the offline demo

Demo already uses predefined templates. Run with `STUDIO_MODE=demo`, `STUDIO_EXECUTOR=local` and `STUDIO_PHOTOS=offline` for the zero-provider path.

- Add versioned demo fixtures for a service business and a larger catalog. Include brand revision, ambiguity, failed QA and successful recovery.
- Add an optional replay mode for the live graph with recorded synthetic agent outputs. Keep fixtures separate from live caches and make replay fail clearly on an unknown fixture.
- Run the browser walkthrough in CI with external provider and image traffic blocked.

**Acceptance** — A fresh demo builds, edits, rolls back and exports with no credentials, external requests or database. Replay produces the same file hashes on repeated runs.

## Priority 2 — Improve throughput and recovery

### Tune parallel page generation after wireframing

[Generation](app/graphs/generation_graphs/website_generation.py) already runs one global design step, then dispatches independent page and role tasks through LangGraph. Keep this single scheduler for page work.

- Benchmark concurrency of 1, 2 and 4 with fixed provider latency. Measure peak memory, queue delay, model throttling and join time.
- Limit in-flight tasks for large sites and schedule fairly across projects. Keep shared design immutable and aggregate by wireframe order.
- Inject a slow page, an invalid image response and an exhausted retry. Reuse successful outputs only when the plan and inputs match.

**Acceptance** — Independent tasks overlap. Completion order never changes page order, brand tokens or navigation. Retrying one failure leaves successful page tasks untouched.

### Coordinate Redis, Celery and provider quotas

The [queue](app/background_tasks/queueing.py) currently uses late acknowledgements, single-task prefetch, bounded waits and revision checks. Model concurrency and rate limits apply per process. Adding workers can multiply total traffic.

- Track queue age, worker availability and task duration by build and edit. Consider separate queues only if short edits wait behind long builds.
- Add shared Redis quota accounting per provider with expiring reservations. Retain local limits. Test multiple workers against the same quota and decide how to pause paid calls during a Redis outage.
- Reconcile pending database records with queue delivery after a crash. Evaluate a transactional outbox for live dispatch. Keep revision and request checks on redelivery.
- Compare the two-hour visibility timeout with observed worst-case runtime. Test worker death during rendering and after commit, broker restart, duplicate delivery and expired queued work.

**Acceptance** — Two workers respect one provider budget. Each accepted edit publishes at most one revision. A restart leaves a recoverable state and a usable previous preview.

### Bound retries and improve error handling

- Distinguish rate limits, transient transport failures, authentication errors, malformed output and permanent validation errors. Retry transient failures with exponential backoff, jitter and provider retry hints.
- Coordinate SDK, graph and job retries under one time and attempt budget. Keep `STUDIO_PAGE_ATTEMPTS` as the page guard. Preserve safe failure details for selective resume.
- Show the affected page, stage and next action in the UI. Keep raw provider errors out of public responses.

**Acceptance** — Simulated rate limits back off, invalid credentials stop immediately and no failure publishes a partial site.

## Priority 3 — Cache, scale and maintain

| Area | Proposed change | Verification |
| --- | --- | --- |
| Cache correctness | Extend the existing agent input hashes with explicit prompt, model, schema and renderer versions where missing. Coalesce simultaneous identical work within an owner and project. Add expiry and size limits. | Warm runs reuse valid data. A changed brief, brand or prompt invalidates dependent results. Cross-owner cache tests pass. |
| Persistence | Back up the database and generated files as a consistent set. Add retention rules for orphaned candidates and expired demo sessions. | Restore on a clean host and compare preview, ZIP and rollback hashes. |
| Multiple hosts | Replace local file locks with durable revision checks and leases. Move checked assets into shared versioned storage and make queue identity independent of local paths. | Two hosts can contend for one project without publishing conflicting revisions. |
| Maintainability | Automate Python tests, frontend type checking, static build, browser smoke, migration checks and OpenAPI diffs. Add import checks for graph boundaries. | A clean checkout passes CI without paid services. A removed endpoint or invalid import fails CI. |
| Public access | Add explicit public host configuration, authentication, per-user quotas, secure session settings and audit events before wider deployment. | Verify project isolation, authenticated downloads, abuse limits and secret redaction in staging. |

Ship changes independently. Keep the [existing demo and API walkthrough](README.md) as the regression check after each step.
