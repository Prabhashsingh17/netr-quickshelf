# Original local verification report

This historical run used the developer’s local database. The archive includes a populated mock database and supports a separate fresh crawl. See README.md for current instructions.

**Run date:** 2026-11-14  
**Verdict:** **Conditionally ready** for review of the QuickShelf application. Zepto data completeness and the unavailable upstream Gemini response metadata remain disclosed limitations. No GitHub push or Zepto network request was made.

## Executive summary

| Area | Result |
|---|---|
| Fresh dependency install and Windows startup | Passed in a temporary virtual environment |
| Missing-database startup | Passed; `run.py` created and served from a new temporary SQLite database |
| API and dashboard routes | Passed |
| Crawler interruption, recovery, and rate-limit handling | Passed against the local mock and a separate temporary database |
| Dashboard filter, sort, chart, and responsive checks | Passed; no same-origin console errors |
| Automated tests | Passed: 34 tests |
| SQLite calculation evaluation | Passed: 3 direct-calculation checks |
| Live Gemini-backed `/ask` | Six supported questions and one unsupported question tested successfully; evidence independently checked |
| Zepto offline data review | 1,317-row, 11-column submission export reviewed; pagination remains incomplete |
| Original `shelf.db` | Preserved; read-only integrity check returned `ok` |

## Phase 1 — Clean startup

- Created an isolated virtual environment at `%TEMP%\netr-quick-shelf-e2e-ed4fddf7e8e14b13acd404d25f332657\.venv` and installed from the existing `requirements.txt`. Dependency installation and Playwright Chromium installation succeeded on Windows/Python 3.14.
- Resolved runtime versions included FastAPI 0.168.3, Uvicorn 0.58.0, httpx 0.29.0, python-dotenv 1.2.4, and Playwright 1.66.1.
- Ran the actual `run.py` launcher. The mock health route on port 8765, dashboard on port 8000, `/api`, `/`, and static assets returned HTTP 200.
- Tested a path that did not contain a database before startup. The launcher and crawler created the temporary SQLite database, after which `/api` returned HTTP 200. At the sampled point the new database contained 12 stores, 12 keywords, and 52 crawler page rows; the API reported 1,008 expected observations and 8 measured observations while collection was still in progress.
- Ports 8000 and 8765 were free after stopping the test servers.
- The original `shelf.db` was only inspected read-only. Its integrity check returned `ok`; it contains 12 stores, 12 keywords, and 5,657 page rows.

## Phase 2 — Crawler reliability

The real QuickShelf crawler ran against its local mock API and an isolated temporary database. `quickshelf_mock.py` was not modified.

- Interrupted the first run after 41 validated pages had been saved, then restarted the crawler.
- The resumed crawl reported 59 valid pages total, including 32 paginated pages. Completed cached pages were skipped; no cached page was requested again, no saved page body changed, and no duplicate page keys were found.
- Exercised a local HTTP 429 response with `Retry-After: 2`. The crawler waited 2.02 seconds before its next request and persisted the retry checkpoint.
- No actual empty-result page occurred in this partial live-mock crawl. A separate synthetic test fixture verified that a valid empty final page remains distinct from a missing observation.
- This was a bounded recovery test, not a completion of the full 2,016-search crawl. The temporary test database was separate from `shelf.db`.

## Phase 3 — Dashboard

Using the running application and a temporary copy of the database:

- Confirmed four KPI cards, 28 daily trend points, six competitor entries, and eight inventory alerts rendered.
- Changed city, store, and keyword filters; reset the filters; and sorted the keyword table. Requests completed successfully and the displayed dashboard data updated.
- Checked the layout at 1440px, 768px, and 390px. There was no horizontal overflow.
- Browser checks found no page errors or same-origin JavaScript console errors. SVG chart points rendered with accessible labels and native title text.
- No explicit pointer-hover assertion was made against the SVG tooltip; the chart itself and its accessible point labels were verified.

## Phase 4 — Live AI verification

Seven requests were made through the actual `/ask` endpoint using the existing local configuration. The API key was not printed, changed, or included in this report.

- The six supported questions returned HTTP 200 in **Gemini AI** mode, not offline mode:
  1. Peakfuel protein-bar performance this week.
  2. Competitor with the largest organic visibility gain.
  3. Products observed out of stock.
  4. Data completeness.
  5. Organic versus sponsored visibility.
  6. Best-performing city this week.
- An unsupported revenue question returned a safe unsupported response without invented metrics or supporting evidence.
- The configured/requested model was `gemini-3.5-flash-lite`. A successful provider-backed answer was received. `/ask` returns the local endpoint status and mode but does **not** expose Gemini's raw upstream HTTP status or echoed model name; those two upstream response fields therefore cannot be independently reported.
- Evidence was independently recomputed from SQLite. `evaluate.py` also passed its three direct-calculation checks with both provider keys explicitly disabled.
- Verified answer examples for the reported week, 2026-11-08 through 2026-11-14 (previous week 2026-11-01 through 2026-11-07):
  - Protein bar: 77/77 first screens measured and 72/77 complete; organic visibility 35.71% versus 41.77%, sponsored visibility 2.60% versus 7.79%, and stock availability 89.93% versus 92.21%.
  - Largest organic competitor gain: Cocobloom, +1.31 percentage points.
  - Coverage: 924/924 first screens measured and 869/924 complete.
  - Overall organic versus sponsored visibility: 34.95% versus 6.61%.
  - Best city by organic visibility: Pune at 37.28%.
  - Stock evidence included Peakfuel Chocolate Protein Bar Small in Whitefield and Jayanagar (four observed out-of-stock days each), and Peakfuel Coffee Cookie Large in Indiranagar (three days).
- No billing settings were changed. The account's billing tier is not visible to this client and could not be independently confirmed.

## Phase 5 — Zepto offline audit

- Reviewed the existing submission export and saved local data without contacting Zepto.
- `zepto_submission.csv` contains 1,317 rows, the required 11 columns, and the 30 locality-keyword combinations. The saved row order and source positions are retained; missing observations were not imputed.
- Three sanitized response samples are present, one per locality. The offline checks found 30 products in each sample and validated the sanitized structures.
- The supplied browser comparisons support the `sellingPrice` conversion of 7,900 to ₹79 and 6,300 to ₹63. These values are not new live measurements.
- General sponsored status remains unknown where the response does not provide sufficient evidence. The Flywheel-specific `is_fly_wheel_ad` flag is not a universal sponsorship indicator.
- Pagination is incomplete: 29 searches have no confirmed end state, and one search marked as ended has a returned-count mismatch. No collection was started during this verification.

## Phase 6 — Repository and privacy checks

- `.gitignore` includes `.env*` with an exception for `.env.example`, `private/`, `.venv/`, Python caches, Playwright/browser state, temporary files, logs, and SQLite journal/sidecar files.
- The main `shelf.db` is **not** excluded by the ignore patterns; it is retained as the supplied dashboard fixture. A missing-database startup was separately verified using a temporary path.
- `.env.example` contains placeholders only. The actual `.env` and private captures were not displayed or included in the report.
- `AI_CHAT_LOGS/Copilot_Development.md` is present as a redacted 12-exchange transcript. Its credential-pattern scan found no API-key-like, bearer-token-like, or email-like strings. It is not a raw tool trace and does not include private reasoning.
- The workspace reports that it is not a Git repository, so `git check-ignore` and tracked-file status could not be verified. Ignore behavior was assessed by reading `.gitignore`.
- The required application, crawler, launcher, tests, evaluation script, dashboard assets, README, Zepto documentation, CSV, and sanitized samples are present.

## Phase 7 — Final verification

- Full isolated-environment test command: `python -m unittest -v` — **34 tests passed**, 0 failures/errors, in 1.386 seconds. The run emitted one third-party Starlette/httpx deprecation warning.
- `evaluate.py` — **3 direct-SQL evaluation checks passed** with `GEMINI_API_KEY` and `OPENAI_API_KEY` overridden to empty values.
- Actual live AI calls are distinguished above from mocked provider tests. The automated test suite mocks provider HTTP requests.
- Existing source database integrity check: **passed** (`PRAGMA integrity_check` → `ok`).
- No Zepto network traffic or GitHub push occurred.

## Bug identified and fixed

On Windows, a refused connection to the default local mock health endpoint could surface as a timeout instead of `httpx.ConnectError`. `run.py` previously treated that timeout as fatal and did not launch the mock. The launcher now treats a timeout on the default local endpoint as unavailable, starts the mock, and retries health; failures on a custom endpoint remain explicit. Regression tests cover the startup timeout path and cleanup. The actual Windows launcher and the missing-database startup both passed after the fix.

## Remaining limitations

1. The Zepto export is a partial snapshot; pagination is not complete and one end-of-pagination count conflicts with the response.
2. General sponsored status, some store-ID relationships, and full inventory availability remain unobservable in the saved responses. Unknown fields remain blank/unknown.
3. `/ask` does not surface the upstream Gemini HTTP status or response model echo, though successful Gemini-mode answers were received and verified against SQLite.
4. The provider account's free-tier/billing status cannot be inspected from this client. No billing configuration was changed.
5. The readiness crawler test was intentionally interrupted and does not establish full-crawl completion.

## Exact startup and verification commands

From the project root in Windows PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe run.py
```

Open `http://127.0.0.1:8000`. To verify startup without using the packaged database, point the processes at a new temporary path:

```powershell
$env:SHELF_DB = "$env:TEMP\quickshelf-fresh-check.db"
.\.venv\Scripts\python.exe run.py
```

Run tests and the provider-disabled calculation evaluation:

```powershell
.\.venv\Scripts\python.exe -m unittest -v
$env:GEMINI_API_KEY = ''
$env:OPENAI_API_KEY = ''
.\.venv\Scripts\python.exe evaluate.py
```

