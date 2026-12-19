# Netr QuickShelf | Peakfuel analytics take-home

Netr QuickShelf is a local, single-page analytics dashboard for a Peakfuel brand manager. It turns observed store/keyword search results into visibility, stock, coverage, competitor, and keyword reporting. A separate Zepto research workflow contains an offline-audited product-search snapshot; it is not connected to the QuickShelf analytics database.

Read the [ChatGPT conversation summary](AI_CHAT_LOGS/ChatGPT_Summary.md) or browse the [AI development logs](AI_CHAT_LOGS/README.md).

See [visual checks](ZEPTO.md#visual-cross-check-of-product-cards) for the later browser comparison and why its ad evidence was kept separate.

## Part 1 · Zepto

Start with the [half-page method and findings](Zepto-Method.md), [submission CSV](zepto_submission.csv) and [rank coverage](zepto_depth.csv). Run `python verify_depth.py` to reproduce the coverage table. The first unobserved rank marks a gap or the boundary of the saved data. It does not prove that a further result exists.

## Reviewer walkthrough

After installing the dependencies, run **`python verify_project.py`** from the project root in the virtual environment. This checks a temporary copy of the included SQLite snapshot, tests the dashboard API and runs the kill-and-restart demonstration on a local mock server. It makes no Zepto or model-provider calls. For the recorded results see [20 reviewer questions](reviewer_results.txt), [crawl audit](audit.txt) and [recovery test](restart_check.txt).

After installing the requirements, start with `python run.py`. Open http://127.0.0.1:8000 and ask “How did we do on protein bar this week?” The included snapshot shows organic share falling from 41.77% to 35.71%. All 77 current first screens were measured, but only 72 searches completed. Treat stock comparisons with caution. This is QuickShelf simulation data, separate from the Zepto research.

| Check | Command | What to inspect |
|---|---|---|
| Restart | `python verify_restart.py` | Runs the supplied mock on a temporary local port, kills only its own crawler, restarts it and checks for repeat requests. Uses a separate database. |
| Question scope | `python reviewer_checks.py` | 20 offline cases covering filters, unsupported questions, coverage and fixture metrics. |
| Answer accuracy | `python evaluate.py` | Three independent database comparisons. For offline use run before creating .env, with no provider keys set. |
| Zepto evidence | `python verify_samples.py` | Checks rank, name, brand, price, stock, quantity, store and ad interpretation for all 90 sampled listings. |
| Comparable visibility | `python verify_visibility.py` | Verifies every top-20 position across 30 searches and counts brands at two depths. |
| Per-search evidence | `python verify_coverage.py` | Reconciles all 30 CSV groups with the snapshot audit. See [coverage table](zepto_coverage.csv). |
| Regression suite | `python -m unittest -q` | 52 checks with mocked external providers. |

**Limitations.** General sponsorship cannot be verified from the Flywheel-specific flag. The requested yes/no field remains blank where unknown. Pagination is incomplete. The AI records include the 12-exchange Copilot export, [two later responses](AI_CHAT_LOGS/Copilot_Followups.md), selected ChatGPT messages and a separately labelled retrospective summary. They cover part of the development history.

## Architecture

```mermaid
flowchart LR
  Browser["Responsive dashboard<br/>static HTML, CSS, JavaScript"]
  API["FastAPI<br/>/api, /ask, /static"]
  DB[("SQLite<br/>shelf.db")]
  Mock["QuickShelf mock API"]
  Crawler["Durable crawler"]
  Provider["Gemini / OpenAI<br/>filter interpretation only"]
  Zepto["Zepto offline data workflow"]
  Raw["Private raw responses"]
  Export["CSV and sanitized samples"]

  Browser --> API
  API --> DB
  API --> Provider
  Provider -->|"validated JSON filters"| API
  Mock --> Crawler
  Crawler --> DB
  Zepto --> Raw
  Raw --> Zepto
  Zepto --> Export
```

## Technology and design decisions

- Python 3.10+, FastAPI, Uvicorn, httpx, SQLite, python-dotenv, and Playwright for the optional visible-browser Zepto workflow.
- The dashboard is plain HTML/CSS/JavaScript served from `static/`; it has no Node toolchain or frontend build.
- SQLite is the local source of truth. Crawler pages are committed independently so interrupted work can resume without discarding validated pages.
- Gemini/OpenAI classify question filters. Python validates the response and computes all numeric answers from SQLite; the language model does not generate metrics or SQL.
- The Zepto collection and audit are a separate workstream. Its private raw responses are gitignored; only sanitized samples and documented, partial exports are intended for sharing.

## Installation and execution

**First launch** — The included QuickShelf snapshot provides immediate results. For a clean restart test, set `$env:SHELF_DB = "$PWD/fresh.db"` before running the launcher. Stop with Ctrl+C and rerun with the same path. Use `Remove-Item Env:SHELF_DB` to return to the included snapshot. Keep the terminal open while the crawler collects 2,016 simulated searches. Allow about 10 minutes or longer for pagination and retries. Refresh the dashboard as results arrive. Wait for the valid / unresolved pages summary before running `evaluate.py`. Early evaluation may be inconclusive. The included `audit.txt` and `evaluation.txt` record the original local run.

Run these commands from the project root in Windows PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). `run.py` checks the mock API health endpoint with a bounded timeout, starts the local mock if the default local endpoint is unavailable or times out, retries health, starts the crawler, then serves the dashboard. A non-default endpoint that fails health checks is reported clearly. Child processes are stopped on normal exit; use Ctrl+C to stop the launcher.

For optional Zepto browser setup, run `python -m playwright install chromium` inside the activated environment. The QuickShelf dashboard and tests do not need a browser installation; Playwright and its Chromium browser are only needed for the Zepto visible-browser workflow. On macOS/Linux, create the environment with `python3 -m venv .venv`, install with `.venv/bin/python -m pip install -r requirements.txt`, and install the browser with `.venv/bin/python -m playwright install chromium`.

To run components separately, use three terminals:

```powershell
.\.venv\Scripts\python.exe quickshelf_mock.py
.\.venv\Scripts\python.exe crawl.py
.\.venv\Scripts\python.exe -m uvicorn app:app
```

`shelf.db` is reused by default. To isolate a run, set `SHELF_DB` to a new path in each process. Do not run multiple crawler writers against the same database.

## Browser and provider verification

- Run `python -m playwright install chromium` and then `python verify_ui.py` in the activated environment. To use a local Chromium binary instead, set `CHROMIUM_PATH` to its full path. This check uses a temporary database copy and offline mode. See [five viewport results](ui_results.txt). Inter Latin is bundled under the [SIL Open Font License](static/Inter-LICENSE.txt) so the dashboard works without Google Fonts.
- For one optional live Gemini call, run `python verify_gemini.py` after setting your key locally. To use an existing private configuration outside this folder, run `python verify_gemini.py --env-file "path/to/.env"`. Nonempty environment variables take precedence. This sends the test question and filter choices to Gemini and may consume quota. It checks provider mode, scope, answer and SQLite evidence. Missing credentials, offline answers and incorrect results cannot pass. The packaged browser results do not include a live provider run.

## Gemini configuration

The application loads local `.env` values with python-dotenv. If `.env` does not already exist, copy the example and edit it locally; do not overwrite an existing `.env`:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Set `GEMINI_API_KEY` locally. `GEMINI_MODEL` defaults to `gemini-3.5-flash-lite`. Environment variables take precedence over `.env`. Gemini is preferred when configured; existing OpenAI-compatible support remains available when Gemini is not configured. If neither provider key is configured, the assistant uses offline keyword mode. The interface identifies the active mode, and provider errors are not disguised as offline answers.

Keep `.env` private. `.env.example` contains a placeholder key and non-secret model defaults; `.env` is ignored by Git. Never paste keys into source, chat, logs, screenshots, or submitted files.

## Data pipeline and restart recovery

`crawl.py` fetches store and keyword metadata, then validates and commits each search page to SQLite. Its primary key prevents duplicate pages. A restart reloads completed pages and skips them; unresolved pages can be retried. HTTP 429 handling accepts `Retry-After` delta-seconds and HTTP-date values; if that instruction is missing or malformed, the crawler uses a conservative 15-minute pause rather than retrying quickly. `run.py` starts the mock API and crawler as child processes and stops them when the launcher exits.

The supplied mock API is a take-home fixture, not a live retail feed. The schema and calculations are documented in the source and tests. Current dashboard metrics use the available database snapshot; missing observations are represented as incomplete coverage, not as zero performance.

## Dashboard and AI answer verification

The dashboard filters by city, store, and keyword. Those selections scope `/api`; the chat question has a separate, explicit question-derived scope. The static client uses accessible native controls, DOM `textContent` for response content, aborts stale filter requests, and has responsive CSS breakpoints at 900px and 560px with reduced-motion support.

For `/ask`, the provider is asked for a constrained JSON filter object. The application validates those filters, obtains the date span and evidence from database-backed analytics, and returns both with the answer. Values are not accepted from the model. The evaluation script compares selected answers against separate direct database calculations.

Run unit and route tests:

```powershell
.\.venv\Scripts\python.exe -m unittest -v
```

The tests mock provider HTTP calls and do not require a live model. To run `evaluate.py` without making a provider request, explicitly override both provider keys with empty environment values first (an unset value could otherwise be loaded from `.env`):

```powershell
$env:GEMINI_API_KEY = ''
$env:OPENAI_API_KEY = ''
.\.venv\Scripts\python.exe evaluate.py
```

The evaluation is a targeted regression check for a populated QuickShelf database and selected questions, not a general language-understanding benchmark. In the 2026-11-14 readiness run, six supported questions and one unsupported question were also sent to the live `/ask` endpoint. Supported answers returned in Gemini AI mode and their numeric evidence was checked independently against SQLite. The endpoint does not expose Gemini's raw HTTP status or echoed model name; the configured request model was `gemini-3.5-flash-lite`. See [FINAL_VERIFICATION_REPORT.md](./FINAL_VERIFICATION_REPORT.md) for results and limitations.

## Zepto data quality and methodology

See [Zepto-Method.md](./Zepto-Method.md), [DATA_QUALITY_REPORT.md](./DATA_QUALITY_REPORT.md), and [ZEPTO.md](./ZEPTO.md). The offline snapshot contains 1,317 validated product records across 54 saved pages and all 30 locality-keyword combinations. Pagination remains incomplete: 29 searches lack a confirmed end state, and the one end-flagged search has a returned-count mismatch. The 1,317-row partial export preserves positions and repeated records; it is not a complete catalog.

The submission CSV uses the required 11 columns and leaves general sponsored status blank where evidence is unavailable. The raw payload's `is_fly_wheel_ad` flag is specific to Flywheel ads and cannot establish that an item is not sponsored by any other mechanism. Price conversion is based on the saved `sellingPrice` field and the supplied browser comparisons (7900 to Rs 79 and 6300 to Rs 63). The samples in `samples/` are sanitized copies; original raw files remain private and unchanged. No Zepto network requests were made for this audit.

## Known limitations and trade-offs

- QuickShelf's local mock data is a demonstration fixture; it is not evidence of live market conditions.
- The dashboard has a 14-day reporting horizon. Coverage and matched cohorts affect comparability; missing data is not imputed.
- Offline question interpretation is intentionally limited. Gemini/OpenAI availability depends on locally supplied credentials and network/model access.
- The Zepto export is incomplete, some product-level store IDs differ from the locality's dominant ID, and sponsorship is not fully observable. Do not interpret blank sponsored values as "no."
- No scheduler, multi-user authentication, deployment setup, or production alerting is included.

## Scaling to 40 stores, 150 keywords, four crawls per day

That schedule represents 24,000 store-keyword observations per day before pagination and retries. Use a durable queue partitioned by store and crawl window, enforce provider-wide rate limits, persist run IDs and observation timestamps, and make each store/keyword/run/page key idempotent. Put raw payloads in object storage and move time-series observations to partitioned PostgreSQL. Precompute versioned analytics aggregates, monitor crawler lag and coverage, and route persistent failures to a replay queue. Keep LLM interpretation separate from metric computation and evaluate filter extraction against a reviewed question set.

## Where I disagreed with the AI

I challenged the suggestion to submit while collection gaps remained. I kept the observed ranks and documented the missing pages. I also rejected treating a green test run as proof that the package worked. Extracting the ZIP exposed a missing CSV fixture, which is now included. The Top 20 comparison uses a fixed depth because Koramangala has more continuation pages than the other two areas.

## What changed after testing

The initial offline parser passed 11 of 20 review questions. It could silently widen an unknown city or store to the whole network, select one keyword from an ambiguous pair, or answer a question about yesterday with weekly data. The revised parser handles these cases, recognizes plural intents and reports incomplete search examples. The same 20 cases now pass. These are regression examples used during development. They do not estimate accuracy on unseen questions or evaluate a live model. For supported questions, the checker independently reads the mock database and verifies scope, first screens, complete searches, weighted visibility and stock. The offline parser is deliberately limited to the supported vocabulary. Configured model providers are tested separately with mocked HTTP responses.

## AI-assisted development record

The implementation was iterated against user-provided findings and local tests. Recorded corrections include rejecting autocomplete-only Zepto responses, adapting product extraction to nested product/brand fields, checking price conversion against supplied display values, distinguishing the specific Flywheel-ad flag from general sponsorship, preserving incomplete pagination, and persisting rate-limit holds. On QuickShelf, provider output was constrained to filters so numeric calculations remain database-backed.

The redacted 12-exchange transcript is included in [AI_CHAT_LOGS/Copilot_Development.md](./AI_CHAT_LOGS/Copilot_Development.md). It documents the user prompts, progress updates, and replies; it omits internal reasoning and tool payloads. A credential-pattern scan found no API-key-like, bearer-token-like, or email-like strings.

## Submission files

- QuickShelf source: `app.py`, `crawl.py`, `run.py`, `quickshelf_mock.py`, `index.html`, and `static/`.
- Dependency/configuration files: `requirements.txt`, `.env.example`, `.gitignore`.
- Tests and evaluation: `test_project.py`, `evaluate.py`.
- Zepto workflow and outputs: `zepto.py`, `Zepto-Method.md`, `DATA_QUALITY_REPORT.md`, `ZEPTO.md`, `zepto_partial.csv`, `zepto_submission.csv`, and sanitized `samples/`.
- `shelf.db` contains 5,602 validated pages and 55 unresolved page attempts. The launcher retries unresolved pages.
- Do not submit `.env`, `private/`, browser session data, or any unsanitized capture.


## Review notes

Use `zepto_submission.csv` for the analysis. The extra `zepto_partial.csv` is a regression-test input. Its false values only describe the Flywheel flag. General sponsorship remains unknown on all 1,317 rows. The three sanitized examples support inspection of individual records. Rebuilding the full CSV requires the private captures, which are excluded.

Run `python verify_visibility.py` to reproduce the Zepto comparison. The original verification report describes an earlier local run. The packaged suite now has 52 tests. See also [ChatGPT excerpts](AI_CHAT_LOGS/ChatGPT_Excerpts.md).
