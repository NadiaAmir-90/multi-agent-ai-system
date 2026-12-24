# Improvement roadmap

Use the [restaurant and jewelry examples](README.md#generate-a-website), a larger supported sitemap and a replay of a failed page. Exercise a question, a literal heading change, a theme change and an added page. Run both cold and warm builds, recording approval wait separately from compute time.

| Measure | Existing source | Add next |
| --- | --- | --- |
| LLM cost | Project usage API and [usage tracking](app/utils/usage.py) | Input and output percentiles by model, agent, page count, retries and missing usage |
| Build speed | Project phase, task times and page attempts | Queue delay, global design time, per-role duration, join and QA duration |
| Reliability | QA, edit outcomes and [queue smoke test](tests/queue_smoke.py) | Duplicate deliveries, stale locks, failed commits and recovery time |
| Consistency | Wireframe validation and checked snapshots | Page-order, shared theme, navigation and unchanged-file comparisons |

### Set output limits by role

[Model settings](app/utils/llm.py) currently allow 2,048 output tokens for the fast model and 4,096 for research and structured calls. The [wireframe agent](app/agents/execution_agents/wireframe.py) overrides the structured limit to 12,000. Output limits do not reduce input size.

1. Record actual completions, schema failures and truncation by task. Keep the current limits as a control.
2. Trial 512–1,024 tokens for routing and small edit plans, 1,024–2,048 for short proposals and 2,048–4,096 for detailed page outputs. Scale wireframes by page and section count within the existing ceiling.
3. Allow one bounded increase on confirmed truncation. Reject incomplete structured data. Keep changes behind settings until the fixtures pass.

### Send less context between agents

- Build on [page contexts](app/graphs/generation_graphs/context_builder.py). Provide only the relevant sections, brand constraints, stable IDs and required cross-page destinations for each role.

### Extend the offline demo

Demo already uses predefined templates. Run with `STUDIO_MODE=demo`, `STUDIO_EXECUTOR=local` and `STUDIO_PHOTOS=offline` for the zero-provider path.
- Add versioned demo fixtures for a service business and a larger catalog. Include brand revision, ambiguity, failed QA and successful recovery.
- Add an optional replay mode for the live graph with recorded synthetic agent outputs. Keep fixtures separate from live caches and make replay fail clearly on an unknown fixture.
- Run the browser walkthrough in CI with external provider and image traffic blocked.

### Bound retries and improve error handling

- Distinguish rate limits, transient transport failures, authentication errors, malformed output and permanent validation errors. Retry transient failures with exponential backoff, jitter and provider retry hints.
- Coordinate SDK, graph and job retries under one time and attempt budget. Keep `STUDIO_PAGE_ATTEMPTS` as the page guard. Preserve safe failure details for selective resume.
- Show the affected page, stage and next action in the UI. Keep raw provider errors out of public responses.


## Cache, scale and maintain

| Area | Proposed change | Verification |
| --- | --- | --- |
| Cache correctness | Extend the existing agent input hashes with explicit prompt, model, schema and renderer versions where missing. Coalesce simultaneous identical work within an owner and project. Add expiry and size limits. | Warm runs reuse valid data. A changed brief, brand or prompt invalidates dependent results. Cross-owner cache tests pass. |
| Persistence | Back up the database and generated files as a consistent set. Add retention rules for orphaned candidates and expired demo sessions. | Restore on a clean host and compare preview, ZIP and rollback hashes. |
