# Zepto collection and data notes

The Zepto workflow is separate from the QuickShelf dashboard and SQLite analytics. It uses a visible Playwright browser to identify an authorized product-search request, validates product listings rather than autocomplete suggestions, and stores raw responses and checkpoints under `private/`. Do not upload that private folder.

## Current offline snapshot

The saved set contains 30 locality-keyword searches, 54 response pages, and 1,317 validated product records. `zepto_partial.csv` contains the current partial snapshot. `zepto_submission.csv` is a separate 11-column copy that retains source positions and repeated records, uses the evidence rules below, and leaves unknown general sponsorship blank. Historical `zepto_final.csv` and `zepto-review.csv` files are preserved.

The snapshot is incomplete: all 30 searches remain unconfirmed. The Greek-yogurt search's last saved page sets the end flag but also supplies a page-7 continuation and reports 200 results for 57 observed products; the other 29 latest pages say not-at-end and supply continuations. The product-level `is_fly_wheel_ad` flag is specific to Flywheel ads; a false value does not establish that the product is never sponsored. Price conversion follows the `sellingPrice` field and the supplied browser comparisons (7900 to Rs 79, 6300 to Rs 63). See [ZEPTO_FINAL_AUDIT.md](./ZEPTO_FINAL_AUDIT.md) for the detailed offline audit, [DATA_QUALITY_REPORT.md](./DATA_QUALITY_REPORT.md) for the data-quality methodology, and [Zepto-Method.md](./Zepto-Method.md) for the collection notes.

Three sanitized copies of first-page protein-bar responses are provided under `samples/`, one for each locality. They retain the product-listing structure and 30 product records while redacting user/session metadata and address fields. The original source responses remain unchanged in the ignored `private/` folder.

## Local commands

Install dependencies and the Chromium browser as described in [README.md](./README.md). These commands operate on local files except `collect`:

```powershell
.\.venv\Scripts\python.exe zepto.py export-partial
.\.venv\Scripts\python.exe zepto.py export-submission
```

Do not run live collection without fresh authorization. The private checkpoint contains a manual hold for the previous HTTP 429 because its `Retry-After` header was not recorded. Do not acknowledge that hold until the platform cooldown is confirmed. The collector stops on rate limits, explicit access denial, or bot challenges; do not bypass those controls.

If collection is later authorized and the cooldown confirmed, the workflow requires a visible-browser reference search and stops if it cannot validate an actual product-listing response. It saves each validated page and resumes from checkpoints without overwriting existing raw responses. Review sanitized diagnostics before confirming any validation-failed search retry. Empty final pages are accepted only with consistent zero-count and end-of-results metadata.

## Decision rules for the review build

- A product-level sponsorship boolean resolves yes or no. An explicit Sponsored, Sponsored Ad or Advertisement card label supports yes. Conflicting flags remain unknown. The classifier ignores unrelated recommendations, page banners, price discounts and organic counters. The tag handling is tested with synthetic examples. No such positive tag appeared in the three packaged samples.
- The [coverage table](zepto_coverage.csv) separates unknown values from explicit no. Run `python verify_coverage.py` to reproduce it. Row counts, rank gaps, top-20 counts and sponsorship come from the submitted CSV. Page metadata and repeated identity counts come from the historical offline audit. Zero explicit positives cannot be interpreted as a zero ad rate.
- Both restart and in-progress pagination stop on contradictory end and continuation signals. The active search stays unverified and no next page is requested for that conflict. This supersedes earlier plans to follow the conflicting page-7 pointer. The 29 other next-page pointers are historical observations. They do not guarantee more results.

## Visual cross-check of product cards

The later Koramangala peanut butter search was reviewed separately from the CSV snapshot. The following nine readable cards were compared with the corresponding page 2 JSON records using visible title fragments, pack sizes and selling prices. Positions are one-based API ranks in that later response. Two sizes of MyFitness and two sizes of Pintola illustrate why a title alone is insufficient.

| Rank | Visible title fragment | Pack | Displayed price (₹) | API sellingPrice (raw) |
|---:|---|---:|---:|---:|
| 62 | Peanut Butter Dark Chocolate | 400 g | 267 | 26700 |
| 63 | Myfitness 29g | 1 kg | 614 | 61400 |
| 64 | Nutralite Activ | 340 g | 154 | 15400 |
| 65 | MyFitness All Natural | 510 g | 270 | 27000 |
| 66 | Pintola Classic | 1 kg | 320 | 32000 |
| 67 | Myfitness 29g | 510 g | 349 | 34900 |
| 68 | Pintola Organic | 350 g | 156 | 15600 |
| 69 | The Health Factory | 200 g | 145 | 14500 |
| 71 | Pintola Organic | 1 kg | 468 | 46800 |

The nine visible prices match the raw values divided by 100. None of the visible card areas showed a clear advertising disclosure. This cannot establish that a listing was organic. All 27 records on the later page had false Flywheel flags and no conclusive general sponsorship signal.

At ranks 61–87, 15 of 27 titles matched the archived CSV at the same rank. **Zero of 27 product-level store IDs matched at the same rank.** No later observation was merged into the earlier snapshot. The different IDs do not establish why the results changed. The separate response and browser screenshots are excluded to protect session information.

The earlier protein-bar screenshot also shows a different order. At position 3 it shows a SuperYou chocolate wafer for ₹63, while the saved Koramangala sample has a Yoga Bar multigrain bar for ₹43. The first two RiteBite cards agree on title, 50 g size and ₹79 price. Neither rank changes nor a matching price determine ad status.
