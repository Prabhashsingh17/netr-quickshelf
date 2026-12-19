# Netr Founding Engineer take-home
## AI-assisted development workflow

**Candidate** Prabhash Kumar Singh  
**Tools** ChatGPT and GitHub Copilot in VS Code

This is a retrospective English guide to the development conversations. The prompts below condense the work into nine phases. They are paraphrases, not verbatim chat messages. The [Copilot transcript](Copilot_Development.md) contains the original prompts and visible responses from 12 exchanges. The section numbers below refer to that transcript.

ChatGPT helped interpret the assignment, wrote and tested the initial QuickShelf implementation, and drafted follow-up prompts. I ran the project locally, selected the three delivery locations, performed the reference searches and shared the results for review. Copilot edited the local project and ran checks. This guide distinguishes reported test results from open issues.

### 1. Define the two deliverables
*Source — ChatGPT planning conversation*

> Read the brief, business context, API contract and mock server. Separate the real Zepto collection from the simulated Peakfuel dashboard. Identify what a reviewer will test.

The plan separated a Yoga Bar study on Zepto from Peakfuel analytics on QuickShelf. It prioritized first-screen visibility, stock, competitor movement and evidence for each answer. The two datasets remain separate.

### 2. Build a restartable QuickShelf crawler
*Source — ChatGPT implementation and restart test*

> Discover stores and keywords through the mock API. Collect all 14 days, save each validated page in SQLite and resume after interruption without duplicating rows.

The crawler uses a unique store, keyword, day and page key. Each accepted page commits independently. The first run was interrupted after 29 saved pages. After restart, the crawl attempted 2,016 searches, saved 5,602 valid pages and recorded 55 unresolved page requests.

### 3. Keep partial observations usable
*Source — ChatGPT implementation and audit, Copilot §12*

> Validate identity, pagination, positions and totals. Distinguish valid empty results from silent failures. Show separate coverage for visibility and stock.

A response missing its required total is retried. A valid zero is recorded. A later-page failure leaves a usable first screen, while stock calculations require complete searches. After reconciling two colocated IDs with matching rankings, the latest week had 924 measured first screens and 869 complete searches. The store merge is a heuristic.

### 4. Design the morning dashboard
*Source — Copilot §1*

> Build a single responsive view for a brand manager. Show changes in organic and sponsored visibility, stockouts and data coverage. Preserve the existing metrics and support city, store and keyword filters.

The dashboard uses FastAPI, JavaScript and local SVG charts. Separate organic and sponsored shares weight each observed slot by keyword search volume. The final browser checks covered filters, reset and three viewport widths. The assistant displays its own question scope independently of the dashboard filters.

### 5. Ground AI answers in SQLite
*Source — Copilot §§2–4*

> Let Gemini translate a question into validated filters. Compute the answer in Python, show supporting evidence and label offline mode. Verify one real provider response against a separate calculation.

The backend reads credentials from the environment and retains OpenAI support. The live check reported HTTP 200 from Gemini and the local ask endpoint. The largest weekly organic gain was Cocobloom, up 1.31 percentage points. A separate SQLite calculation agreed. The final offline evaluation ran without provider keys.

### 6. Identify real Zepto listings
*Source — Copilot §§5–8*

> Inspect a reference search for each locality. Distinguish product listings from autocomplete before collecting other keywords. Preserve validated results across restarts.

The first ten saved responses contained suggestions and zero products. Selecting a request by its list number alone was unreliable. The revised workflow checked product samples, counts and query relevance before accepting a request. It also stopped rejecting otherwise usable rows solely because optional fields were missing.

### 7. Audit prices, ranks and sponsorship
*Source — Copilot §§9–10*

> Compare the export with saved responses. Check price units, product variants, sponsored fields and rank order. Preserve unknown values and report what the data cannot establish.

The initial audit matched 861 rows across 30 searches. Two displayed prices supported converting sellingPrice from paise to rupees. Distinct variants retained their positions. An early exporter treated a false Flywheel flag as a general sponsorship answer. The submission CSV leaves sponsorship blank because the flag covers only one ad mechanism. Secondary store assignments remain unverified.

### 8. Recover from incomplete pagination
*Source — Copilot §§10–11*

> Save continuation pages in sequence, checkpoint progress and stop on rate limits. Audit rejected pages, repeated items and missing ranks before reporting coverage.

The crawl stopped at HTTP 429. The original retry interval was unavailable. Later changes added retry checkpoints and rejection diagnostics. The partial dataset has 1,317 observations from 54 pages. Twenty-nine searches lack a confirmed end. The remaining search returned 57 rows against a reported 200. Four searches have later rank gaps. All 30 contain positions 1–8 exactly once, so the cross-location comparison uses that common window.

### 9. Verify and package the work
*Source — Copilot §12 and subsequent ChatGPT CSV review*

> Run the regression suite, check the dashboard and exports, prepare sanitized response samples and document how to operate the system at larger scale.

The final Copilot audit reported 33 passing tests, three offline calculation checks and a successful SQLite integrity check. The final launcher test used mocks because both local ports were occupied. A fresh end-to-end launch remained unverified in that audit. The submission set includes the methodology, partial-coverage CSV, quality report and three sanitized samples. At 40 stores, 150 keywords and four daily runs, scheduling must accommodate 24,000 searches per day before pagination and retries.

## Review notes

The most consequential corrections were rejecting autocomplete responses, separating first-screen coverage from complete-search coverage, and leaving unsupported sponsorship values unknown. Earlier transcript entries describe intermediate decisions. The final CSV and quality report should be read with the limitations above.
