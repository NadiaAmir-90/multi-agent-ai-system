# Website Studio

Website Studio turns a business brief into a multi-page static website. Review the proposed brand, approve the build, then use chat or select an element in the preview to make changes. Download the checked site as a ZIP.

The Python backend uses FastAPI and LangGraph. The editor uses Next.js and TypeScript. Start with the **offline demo** for a walkthrough without API keys, PostgreSQL or Redis. Live generation uses OpenRouter, Tavily and PostgreSQL. Redis and Celery can run builds and edits in the background.

[Architecture diagrams](PLANNED.md) · [Improvement roadmap](IMPROVEMENTS.md) · [Local API explorer](http://127.0.0.1:8000/docs)

[Technical audit and test evidence](AUDIT.md) · [Production deployment](DEPLOYMENT.md)

## What you can do

- Analyze a niche, audience, competition and search opportunities in live mode.
- Revise the brand before generation. Specify required pages or let the planner choose them.
- Generate page content, design and image plans concurrently against a shared sitemap and theme. Retry failed tasks and inspect progress and usage.
- Preview desktop and phone layouts, ask questions about existing content, change text or styles, replace images and add sections or pages.
- Check the rendered site, inspect versions, undo changes and export HTML, CSS, assets and manifests.

## Run the demo locally

Install Git, uv, Python 3.12 and Node.js 22 with npm. Run the following from PowerShell. The repository URL below follows the configured Git remote. If you already have the project, start in the directory containing `pyproject.toml` and skip the first two commands.

```powershell
git clone https://github.com/NadiaAmir-90/multi-agent-ai-system.git
Set-Location -LiteralPath multi-agent-ai-system
uv sync --frozen --no-install-project
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run check
npm.cmd --prefix frontend run build
```

Start the API from that same directory. These session settings override live mode and keep photos offline.

```powershell
$env:STUDIO_MODE = "demo"
$env:STUDIO_EXECUTOR = "local"
$env:STUDIO_PHOTOS = "offline"
.\.venv\Scripts\python.exe -m uvicorn app.api:app --host 127.0.0.1 --port 8000
```

Open [Website Studio](http://127.0.0.1:8000). Check [health](http://127.0.0.1:8000/api/health) if the UI does not appear. Stop the API with Ctrl+C.

FastAPI serves the static export from `frontend/out`. Rebuild it after UI changes. For frontend development, leave FastAPI running and use `npm.cmd --prefix frontend run dev` in another terminal. Open [the development UI](http://127.0.0.1:3000). Its API requests are forwarded to port 8000.

On Linux or macOS use `npm`, `.venv/bin/python` and `export STUDIO_MODE=demo` style environment assignments in place of the PowerShell equivalents.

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

At brand review, a new explicit list such as `Pages: Home, Menu, Contact.` replaces the earlier list. Approve the revised brand to continue. The live build plan expands into page tasks once the wireframe is available.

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

For requests such as “Add testimonials below the homepage hero”, provide approved quotes when the editor asks. Clarifications and unchanged values do not create a site revision.

## Live mode and background workers

Use a fresh shell so earlier demo overrides do not take priority over `.env`. The [configuration template](.env.example) lists supported settings. Create a local copy only if you do not already have one.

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

The launcher selects Celery, starts workers and serves the UI on port 8000. To demonstrate the queue without model calls, use `STUDIO_MODE=demo` and `STUDIO_PHOTOS=offline` with the same launcher. For live Windows development without a queue, use `STUDIO_EXECUTOR=local` and start `.\.venv\Scripts\python.exe -m uvicorn app.api:app --loop asyncio:SelectorEventLoop`.

| Setting | Default | Scope |
| --- | --- | --- |
| `STUDIO_WORKERS` | 1 | Concurrent projects started by the launcher. Windows uses separate solo workers. Other platforms use prefork. |
| `STUDIO_LLM_CONCURRENCY` | 2 | Simultaneous model requests per process. |
| `STUDIO_LLM_RPM` | 15 | Model request starts per minute per process. |
| `STUDIO_PAGE_ATTEMPTS` | 3 | Attempts per page task within a generation round. |
| `STUDIO_STRUCTURED_MODEL` | `openai/gpt-4o-mini` | Structured response model. |

Keep the combined worker limits within your provider quota. Run the API and workers from the **same project root** with matching settings. Queue identity depends on the resolved project store path and mode. After upgrading, restart both services and update any standalone Celery command to `app.background_tasks.queueing:celery_app`.

### Optional semantic search

PostgreSQL full-text search works without embeddings. Live startup applies [edit_index.sql](app/database/edit_index.sql). For semantic search, install pgvector on the server, enable it in the project database and restart Studio.

```sql
CREATE EXTENSION IF NOT EXISTS vector;
```

Set `STUDIO_EMBEDDING_API_KEY` only if project content may be sent to the embedding provider. The default model is `text-embedding-3-small`. A custom `STUDIO_EMBEDDING_URL` and `STUDIO_EMBEDDING_MODEL` must support input arrays and 1,536-dimensional vectors. Current source hashes allow reuse of existing embeddings. Demo and literal lookups need no embedding key.

## HTTP API

The local base URL is `http://127.0.0.1:8000`. Start with `GET /api/session` and retain the `studio` cookie across calls. Send JSON on POST requests. Replace `{pid}` with the returned project ID. See [Swagger UI](http://127.0.0.1:8000/docs) or the [OpenAPI schema](http://127.0.0.1:8000/openapi.json) for request and response fields.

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

### Request sequence

1. Submit `{"text":"Name: Spice Garden | Niche: Restaurant | Description: Family dining in Sylhet."}` to `POST /api/projects`.
2. Poll the project while `running`. For `clarify` supply details. At `review` send `{"action":"approve","revision":1}` to the reply endpoint or revise with feedback. Always substitute the actual revision. Use `resume` after a recoverable `error`.
3. When `ready`, send a request like this to the edit endpoint. The last two fields are optional.

```json
{
  "message": "Set the homepage hero heading to A Taste of Sylhet",
  "revision": 2,
  "request_id": "68475047-a3f5-474a-9982-3db10c362b90",
  "active_page_id": "home",
  "selected_element_id": "home-hero-heading"
}
```

A completed local demo edit returns 200. For 202, poll the project until `edit.outcome` changes from `pending`. The last checked preview remains available. Reuse the same UUID and payload for a transport retry. Give a new action a new UUID. On 409, refresh the project and check the revision and current step. On 422, check the request fields. On 503, inspect health and worker logs.

## Tests

Run in a fresh PowerShell terminal from the project root. The provider calls are mocked. The test keys below allow live modules to load without reading your real settings.

```powershell
$env:PYTHON_DOTENV_DISABLED = "1"
$env:STUDIO_MODE = "demo"
$env:STUDIO_EXECUTOR = "local"
$env:STUDIO_PHOTOS = "offline"
$env:OPENROUTER_API_KEY = "test"
$env:TAVILY_API_KEY = "test"
$env:DATABASE_URL = "postgresql://localhost/offline"
.\.venv\Scripts\python.exe -m unittest discover -s tests
npm.cmd --prefix frontend run check
npm.cmd --prefix frontend run build
```

Database tests skip without `TEST_CHECKPOINT_DSN`. For integration coverage set it to a **disposable PostgreSQL database** with pgvector available. The queue smoke test also needs `redis-server` on PATH. It starts temporary loopback services, simulates a failure, resumes work and checks rollback and duplicate edit delivery.

```powershell
$env:DATABASE_URL = $env:TEST_CHECKPOINT_DSN
.\.venv\Scripts\python.exe -c "import asyncio,unittest,sys; asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy()); sys.exit(not unittest.TextTestRunner().run(unittest.defaultTestLoader.discover('tests')).wasSuccessful())"
.\.venv\Scripts\python.exe tests\queue_smoke.py
```

For a manual browser check, repeat the [editing walkthrough](#edit-a-website), reload the preview and download the ZIP.

## Single-host deployment

For a native Linux installation using the Studio launcher and systemd, see [DEPLOYMENT.md](DEPLOYMENT.md). It includes the authenticated gateway, model configuration, database role and extension setup, migrations, queue monitoring and acceptance checks. The commands below describe a private manual installation. Run `python -m app.database.initialize` in the configured virtual environment before starting separate services.

No public live demo URL is documented. The [local demo](http://127.0.0.1:8000) is available after startup.

1. Clone the project on a Linux host. Run `uv sync --frozen --no-install-project`, `npm --prefix frontend ci` and `npm --prefix frontend run build`.
2. Configure live mode, Celery, PostgreSQL and a private Redis instance as above. Use a shared working directory, user and environment for both services. Persist `.studio/` and `generated_sites/`. Back up those files with PostgreSQL.
3. Run the following as separate supervised processes with restart policies. Adjust concurrency for your provider budget.

```bash
.venv/bin/python -m celery -A app.background_tasks.queueing:celery_app worker --pool=prefork --concurrency=2 --loglevel=INFO
```

```bash
.venv/bin/python -m uvicorn app.api:app --host 127.0.0.1 --port 8000
```

4. Verify `/api/health`, a complete build, an edit and ZIP download. Keep the service private until access controls are in place. FastAPI accepts `localhost`, `127.0.0.1` and `testserver` as host names. A reverse proxy should validate the external host, terminate TLS, enforce access controls and forward the expected internal Host header. The browser session cookie alone is insufficient for public accounts.

## Future improvements

The [roadmap](IMPROVEMENTS.md) prioritizes per-agent token budgets, smaller contexts, replayable demo fixtures, page concurrency benchmarks, shared quotas, queue recovery and multi-host storage. See [PLANNED.md](PLANNED.md) for the graph boundaries and persistence model.
