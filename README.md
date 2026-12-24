# Website Studio

An autonomous AI website builder that uses LangGraph and specialized AI agents to research businesses, create brand guidelines and wireframes, and generate complete, responsive websites.
It also supports human-in-the-loop approvals, parallel page generation, persistent memory, and conversational website editing using FastAPI, Next.js, PostgreSQL, and pgvector.

Start with the **offline demo** for a walkthrough without API keys, PostgreSQL or Redis. Live generation uses OpenRouter, Tavily and PostgreSQL. Redis and Celery can run builds and edits in the background.

## What you can do

- Analyze a niche, audience, competition and search opportunities in live mode.
- Revise the brand before generation. Specify required pages or let the planner choose them.
- Generate page content, design and image plans concurrently against a shared sitemap and theme. Retry failed tasks and inspect progress and usage.
- Preview desktop and phone layouts, ask questions about existing content, change text or styles, replace images and add sections or pages.
- Check the rendered site, inspect versions, undo changes and export HTML, CSS, assets and manifests.

## Run the demo locally

```powershell
git clone https://github.com/NadiaAmir-90/multi-agent-ai-system.git
Set-Location -LiteralPath multi-agent-ai-system
uv sync --frozen --no-install-project
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run check
npm.cmd --prefix frontend run build
```
```powershell
$env:STUDIO_MODE = "demo"
$env:STUDIO_EXECUTOR = "local"
$env:STUDIO_PHOTOS = "offline"
.\.venv\Scripts\python.exe -m uvicorn app.api:app --host 127.0.0.1 --port 8000
- for linux :.venv/bin/python -m uvicorn app.api:app --host 127.0.0.1 --port 8000
```
Open [http://127.0.0.1:8000]


## Generate a website

Paste one brief into a new chat. Answer any clarification, review the brand and click **Approve and build**. Wait for the preview and check the pages in the picker. The header shows up to four primary links. The footer provides access to the full sitemap.

**Restaurant with six requested pages**

```text
Name: Spice Garden | Niche: Restaurant | Description: Family dining in Sylhet. We serve biryani and grilled fish. Pages: Home, Menu, About Us, Services, FAQ, Contact Us.
```

**Jewelry shop with automatic page planning**

```text
Name: Rupa Bangles | Niche: Jewelry | Description: Handcrafted bangles from Dhaka for celebrations and everyday wear.
```

Demo uses niche templates, including a Shop page for jewelry. Live planning uses the brief, research and approved brand. Review generated business claims before publishing.


## Edit a website

Try these prompts on the restaurant example once it is ready.

| Goal | Prompt or action | Expected behavior |
| --- | --- | --- |
| Ask a question | “Which dishes are mentioned on the Menu page?” | See an answer with evidence and keep the same revision. |
| Edit selected text | Click **Select element**, click the homepage hero heading and send “Set the heading to A Taste of Sylhet” | Check the new heading in the preview. |
| Adjust styling | Switch to **Phone** and send “Make it 48px and dark green.” | Inspect the selected heading on a narrow screen. |
| Add a page | “Add a Gallery page using the current brand.” | Open Gallery and check the existing pages. |
| Replace a photo | “Replace only the Gallery cover image.” | Check the new image and changed files. |
| Update metadata | “Improve only the Menu page's SEO title and meta description.” | Inspect the Menu metadata. |
| Undo | “Undo the last edit.” | Restore the preceding checked version as a new revision. |

## Live mode and background workers

```powershell
if (-not (Test-Path -LiteralPath .env)) { Copy-Item .env.example .env }
```

1. Create a PostgreSQL database and a role that can create the project and checkpoint tables. Set `DATABASE_URL` to its connection URI, such as `postgresql://studio:password@127.0.0.1:5432/studio`.
2. Set `OPENROUTER_API_KEY` and `TAVILY_API_KEY`. Live provider calls may incur charges. Keep secrets out of source control.
3. Set `STUDIO_MODE=live` and `STUDIO_EXECUTOR=celery`. Choose `STUDIO_PHOTOS=offline` for bundled assets or `auto` to allow remote image fallback.
4. Set `REDIS_URL` to a running Redis instance, for example `redis://127.0.0.1:6379/0`. Alternatively leave it unset and make `redis-server` available on PATH. The launcher then starts a loopback instance on port 6388.
5. Start the stack and check health from another terminal.

```powershell
.\.venv\Scripts\python.exe -m app.studio
```

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
```


| Setting | Default | Scope |
| --- | --- | --- |
| `STUDIO_WORKERS` | 1 | Concurrent projects started by the launcher. Windows uses separate solo workers. Other platforms use prefork. |
| `STUDIO_LLM_CONCURRENCY` | 2 | Simultaneous model requests per process. |
| `STUDIO_LLM_RPM` | 15 | Model request starts per minute per process. |
| `STUDIO_PAGE_ATTEMPTS` | 3 | Attempts per page task within a generation round. |
| `STUDIO_STRUCTURED_MODEL` | `gemini-embedding-001` | Structured response model. |

Keep the combined worker limits within your provider quota. Run the API and workers from the **same project root** with matching settings. Queue identity depends on the resolved project store path and mode. After upgrading, restart both services and update any standalone Celery command to `app.background_tasks.queueing:celery_app`.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/session` | Start or reuse a session and read mode, executor and sample pages. |
| GET | `/api/health` | Check service health and, with Celery, Redis, worker count and queue depth. |
| POST | `/api/projects` | Submit a brief in `text`. Returns 202 and a project. |
| GET | `/api/projects/{pid}` | Poll status, phase, revision, messages, pages, edit outcome and QA. |
| GET | `/api/projects/{pid}/agents` | Inspect saved outputs and structural checks after the current step. |
| GET | `/api/projects/{pid}/task` | Inspect the current build step and available Celery state. |
| POST | `/api/projects/{pid}/reply` | Submit `action` and `revision`. Include `text` for `clarify` or `revise`. Returns 202. |
| POST | `/api/projects/{pid}/edit` | Ask a question or change a ready site. See the example below. |
| POST | `/api/projects/{pid}/style` | Apply a direct style with `target`, `text` and `revision`. |
| GET | `/api/projects/{pid}/usage` | Read model calls and totals. Demo usage is empty. |
| GET | `/api/projects/{pid}/versions` | List checked versions. |
| POST | `/api/projects/{pid}/rollback` | Restore `target_revision` against the current `revision`. |
| GET | `/api/projects/{pid}/download` | Download the checked website ZIP. |
| GET | `/api/sites/{pid}/{asset}` | Read a current page or asset. |
| GET | `/api/sites/{pid}/v/{revision}/{asset}` | Read the specified revision for a consistent preview. |



## Single-host deployment

- Deployment link: [Paste your live application URL here]


## Future improvements

The [roadmap](IMPROVEMENTS.md) prioritizes per-agent token budgets, smaller contexts, replayable demo fixtures, page concurrency benchmarks, shared quotas, queue recovery and multi-host storage. See [PLANNED.md](PLANNED.md) for the graph boundaries and persistence model.
