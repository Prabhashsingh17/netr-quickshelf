# Zepto offline data quality audit

## Scope and method

This audit used only the 30 saved JSON responses in `private/product-results/`, their adjacent `.time` files, `zepto-review.csv`, and the local parser in `zepto.py`. No Zepto requests were made. The original JSON files and `zepto-review.csv` were preserved.

> **Latest offline snapshot:** the 30 initial pages plus 24 continuation pages contain **1,317 product records across 54 JSON page files**. Eight searches have continuation pages. Twenty-two searches have only page 0; seven have partial continuations; the Greek-yogurt search has seven pages. All 54 saved pages pass the current structural validator. The Greek-yogurt last page says `hasReachedEnd: true` while also returning `nextPageParams.pageNumber: 7`; its 57 cumulative records also conflict with `totalProductCount: 200`. This is contradictory, not confirmed completion. The other 29 searches end with `hasReachedEnd: false` and a continuation parameter. **No search is confirmed complete.** See [ZEPTO_FINAL_AUDIT.md](./ZEPTO_FINAL_AUDIT.md) for all 30 search counts and the root-cause analysis.

The saved `totalProductCount` values sum to 5,841; subtracting the 1,317 observed rows gives an arithmetic difference of 4,524 only if those totals describe comparable rows. Do not treat that difference or the earlier 151-request estimate as a measured backlog: totals, sparse ranks, repeated identities, and continuation/end markers are inconsistent in the saved responses.

The preserved `zepto_final.csv` and `zepto-review.csv` are historical 861-row exports. `zepto_partial.csv` contains the current 1,317 validated rows. A separate `zepto_submission.csv` is generated from saved pages using the required columns:

`locality, keyword, position, product, brand, sponsored, price, in stock, units available, store_id, crawled_at`

## Location-keyword coverage

All 30 expected location-keyword combinations have a saved response that passes the current product-listing validation. Product counts below are the product records in each saved response, not counts across all search pages.

| Keyword | Koramangala 5th Block | Whitefield ITPL Main Road | Yelahanka New Town |
|---|---:|---:|---:|
| protein bar | 30 | 30 | 30 |
| peanut butter | 30 | 30 | 30 |
| greek yogurt | 30 | 21 | 30 |
| cold coffee | 21 | 30 | 24 |
| energy drink | 30 | 27 | 27 |
| dark chocolate | 27 | 30 | 30 |
| muesli | 30 | 30 | 30 |
| ice cream | 30 | 30 | 30 |
| chips | 30 | 30 | 30 |
| paneer | 30 | 30 | 24 |
| **Total per location** | **288** | **288** | **285** |

There are **861 raw product records** and **861 exported rows**. The old CSV contains the same products in the same response order; every source position agrees with the exported one-based rank. No named product record was excluded. The total is 39 below a nominal 30-per-search-page count because seven saved responses contain only 21, 24, or 27 products; the export did not drop those records.

## Field-level findings

| Required CSV column | Missing values | Findings |
|---|---:|---|
| locality | 0 | Taken from the configured location corresponding to each response filename. |
| keyword | 0 | Taken from the searched keyword corresponding to each response filename. |
| position | 0 | API `position` is zero-based and sequential in all 30 responses; exported as one-based rank. |
| product | 0 | All 861 records contain a product name. |
| brand | 0 | All 861 records contain a brand. |
| sponsored | 861 in the preserved historical CSV | The deeper audit found an explicit `is_fly_wheel_ad` boolean in product and variant metadata. It is `false` for all 861 records; this only means the products are not marked as Flywheel ads. It does not establish that they are not sponsored by another mechanism. |
| price | 0 | All 861 use integer `sellingPrice` values. Conversion is described below. |
| in stock | 0 | All 861 have `outOfStock: false`, yielding `true` for the observed records. |
| units available | 0 | All 861 have a positive `availableQuantity` (range 1–243). Zero and missing remain distinct in the exporter. |
| store_id | 0 | Present on all 861 product records. |
| crawled_at | 0 | All 30 response timestamp files are present and parse as ISO timestamps; each response timestamp is copied to its rows. |

### Price

The saved payloads contain integer `sellingPrice` fields; their values range from 1,600 to 62,500. The raw payloads do not contain a formatted INR display value for comparison. The browser observations supplied for this audit report `7900 → ₹79` and `6300 → ₹63`; those exact raw values occur 12 and 5 times respectively. The corrected export therefore divides the verified `sellingPrice` field by 100 and writes two decimal places. This conversion is based on those supplied observations and the consistent field/schema in the saved responses, not on independent live verification. Unrecognized or differently sourced price fields are left blank rather than guessed.

### Stock, sponsored status, and quantity

`outOfStock` is explicitly `false` for all 861 observed products, and every `availableQuantity` is positive. Thus the exported first-page records are in stock at capture time; this does not establish inventory beyond these returned records or after their capture time.

The earlier audit missed the product-level `meta.is_fly_wheel_ad` field. It appears on both `productResponse.meta` and `productResponse.productVariant.meta` for every record; both copies agree and are explicitly `false` for all 861 first-page records. The regular historical exporter records this specific flag when no generic sponsored field is present, and retains its source internally. A false value means “not flagged as a Flywheel ad”; it is not evidence that no other sponsorship mechanism exists. The dedicated submission exporter writes `yes`/`no` only for explicit generic sponsorship fields and leaves Flywheel-only, absent, or conflicting general sponsorship unknown/blank.

`ads_deboosting_old_position`, `ads_deboosting_new_position`, `ads_flywheel_old_position`, and `ads_flywheel_new_position` are zero for each product and variant. Response-level `ads_meta` is present but its `deboosting` and `fly_wheel` entries are null; `ads_organic_overlap_meta` is empty. Product-card tags are attribute/vegetarian labels and contain no sponsorship or advertisement labels. The product-level ad flag is nested on the product response and variant, so it is directly linked to those records; no separate product-to-ad campaign mapping was found. The response-level ad instrumentation has no product/variant IDs. The `tabIdStoreProductMap` objects inspected in these responses are empty.

### Stores and location consistency

All rows have a product-level `store_id`. In the original 861 first-page rows, the parent store IDs occurred 282, 282, and 281 times by locality, with 6, 6, and 4 secondary-ID rows. Across the full 1,317-row saved-page set, the anonymized primary/secondary counts are: Koramangala S3/S4 = 677/67; Whitefield S1/S6 = 282/6; Yelahanka S5/S2 = 281/4. The parent `storeIdUsedStressRanking` is consistent per locality and matches the dominant product ID, but the responses contain no requested-locality name/address to independently verify the geographic mapping. Secondary IDs appear in six Koramangala keywords and in peanut butter/muesli for the other two localities. The `tabIdStoreProductMap` objects are empty. The evidence cannot distinguish alternate fulfillment from inconsistent store assignment; IDs are preserved, not rewritten.

## Ranking, duplicates, and pagination

- Each response's API `position` sequence is exactly `0..N-1` and matches the response-list order. `zepto_final.csv` exports this as rank `1..N`; the prior CSV's ordering also matches.
- No exact duplicate source records were found within the original 861 first-page rows by store ID, product ID, and product-variant ID. The later continuation pages contain 43 repeated identity groups across page boundaries; see the latest audit section and [ZEPTO_FINAL_AUDIT.md](./ZEPTO_FINAL_AUDIT.md). Product and variant IDs are present for all 1,317 records.
- There are 70 repeated product-name/brand/store groups (78 additional rows beyond one row per group). Of these groups, 16 reuse one parent product ID with distinct variant IDs; the other 54 have different parent product IDs. All variant IDs remain distinct within the repeated-name groups, so no rows were deduplicated.
- All 30 responses report `currentPage: 0`, `hasReachedEnd: false`, and `nextPageParams: {"pageNumber": 1, "filterMode": 1}`. `totalProductCount` is 200 in 27 responses and 147 in 3 responses. `pageProductCount` is 30 in 23 responses, 27 in 3, 24 in 2, and 21 in 2. Thus the observed response-page size varies from 21 to 30; the payload has no explicit page-size field (`productGridSize: 3` is layout metadata, not a result-page size).
- Subtracting each observed first-page count from `totalProductCount` yields an estimated **4,980 remaining records across the 30 searches**, if those totals describe the full result sets. Assuming later pages contain at most 30 records, that is approximately 175 additional page requests. Both figures are estimates, not observed products or a guarantee of how many API requests the service will return.
- The stored `nextPageParams.pageNumber` is the observable continuation mechanism: the current page is 0 and the next page is 1. The original request URL/body is not stored with the JSON, so the exact parameter transport and live endpoint behavior cannot be confirmed offline. The collector now reuses the authorized browser-captured request in memory and applies the returned next-page parameters to its query/body; it does not persist authentication headers.
- `pageMeta.refreshResolver` also contains type `cfs_upsell_resolver` and path `/cfs/api/v1/bulk-widget-data`. The saved response does not establish that this widget-refresh resolver is the product-list continuation endpoint; the paginator therefore uses the captured product-search request rather than guessing this resolver is the correct route.
- No subsequent pages were saved or requested during this offline audit. The 861-row export is **not pagination-complete** and must not be presented as a complete catalog/search result.

## Existing export issues and corrections

The old `zepto-review.csv` had 12 columns, including an extra `price unit` column, and the preserved `zepto_final.csv` currently has `sponsored` blank in all 861 rows because it predates the ad-flag discovery. The updated `python zepto.py export` writes the corrected 11-column `zepto_final.csv`, includes any saved pagination pages, maintains global positions by preserving absolute source positions or offsetting page-local positions by prior returned records, converts the verified `sellingPrice` paise values to rupees, and uses explicit sponsorship/Flywheel-ad flags when available. It leaves `zepto-review.csv` untouched. This command was not run during the follow-up audit to preserve the existing CSV.

## Readiness

The export is suitable as a transparent **first-page snapshot** with observed stock and the stated price-unit evidence. It is **not submission-ready as a complete search dataset** until all indicated pages are collected through authorized means and store mapping, ad-flag scope, and price display evidence are independently confirmed. The saved first-page source directly says no product is a Flywheel ad; this does not establish absence of other sponsorship types.

## Follow-up audit and pagination implementation

The saved responses were re-examined offline. The audit found the nested Flywheel-ad boolean described above and implemented extraction with conflict checking: contradictory or non-boolean flag copies remain unknown rather than being silently converted. A further audit found that the previous completion check trusted `hasReachedEnd: true` even when `nextPageParams` was non-empty and the cumulative count disagreed with `totalProductCount`. The collector now reports these as unverified, follows a valid sequential continuation even when the end flag conflicts, and calls a search confirmed complete only when the final page has an explicit end flag, no continuation, and a matching cumulative count. Missing continuation or a count mismatch is not presented as complete. It saves continuation responses in per-search `*-pages/page-NNNN.json` files with timestamps, validates sequential page numbers and product positions, and resumes from existing pages without overwriting them. Page-local positions are offset by the number of earlier returned products; source positions already beyond that offset are retained.

Page requests use bounded retries for transient network/server failures, wait between requests, and stop on HTTP 401/403/429 or detected access challenges. They require a contiguous `currentPage`, `pageProductCount`, and increasing product positions before saving. Raw page files are written atomically and never overwritten. The browser-captured request and headers remain in memory only. This implementation was tested with mocked/local fixtures only; no live request was made, so the API's actual pagination transport, page contents, rate-limit behavior, alternate store assignments, and completeness remain unverified.

When live collection is explicitly authorized, preserve the current export and then run these commands from the project root:

```powershell
Copy-Item .\zepto_final.csv .\zepto_final-before-pagination.csv
.\.venv\Scripts\python.exe zepto.py collect
.\.venv\Scripts\python.exe zepto.py export
```

`collect` makes requests only after the visible-browser prompts and will stop on access denial, a rate limit, or a detected challenge. `export` regenerates/overwrites `zepto_final.csv` from the saved pages. No collection or export was started during this follow-up audit.

## Latest offline pagination audit and reliability update

This follow-up inspected all saved files without network access. The 30 initial JSON files and 24 continuation JSON files are retained unchanged. Eight searches have one or more continuations; no rejected-response files or pagination checkpoints existed from the earlier run, so the exact bodies of pages previously rejected and the `Retry-After` header from the earlier 429 are unavailable. The old collector did not save either diagnostic evidence or a 429 cooldown; the historical cooldown cannot be reconstructed offline.

| Locality | Keyword | Saved pages | Product records | Latest page | API end flag | Reported total | Status |
|---|---|---:|---:|---:|---|---:|---|
| Koramangala 5th Block 560095 | protein bar | 5 | 105 | 4 | false | 200 | incomplete |
| Koramangala 5th Block 560095 | peanut butter | 3 | 87 | 2 | false | 200 | incomplete |
| Koramangala 5th Block 560095 | greek yogurt | 7 | 57 | 6 | true | 200 | end flag conflicts with next page 7; total mismatch |
| Koramangala 5th Block 560095 | cold coffee | 3 | 51 | 2 | false | 200 | incomplete |
| Koramangala 5th Block 560095 | energy drink | 3 | 75 | 2 | false | 200 | incomplete |
| Koramangala 5th Block 560095 | dark chocolate | 4 | 102 | 3 | false | 200 | incomplete |
| Koramangala 5th Block 560095 | muesli | 2 | 57 | 1 | false | 200 | incomplete |
| Koramangala 5th Block 560095 | ice cream | 5 | 150 | 4 | false | 200 | incomplete |
| Koramangala 5th Block 560095 | chips | 1 | 30 | 0 | false | 200 | incomplete |
| Koramangala 5th Block 560095 | paneer | 1 | 30 | 0 | false | 147 | incomplete |
| Whitefield ITPL Main Road 560066 | protein bar | 1 | 30 | 0 | false | 200 | incomplete |
| Whitefield ITPL Main Road 560066 | peanut butter | 1 | 30 | 0 | false | 200 | incomplete |
| Whitefield ITPL Main Road 560066 | greek yogurt | 1 | 21 | 0 | false | 200 | incomplete |
| Whitefield ITPL Main Road 560066 | cold coffee | 1 | 30 | 0 | false | 200 | incomplete |
| Whitefield ITPL Main Road 560066 | energy drink | 1 | 27 | 0 | false | 200 | incomplete |
| Whitefield ITPL Main Road 560066 | dark chocolate | 1 | 30 | 0 | false | 200 | incomplete |
| Whitefield ITPL Main Road 560066 | muesli | 1 | 30 | 0 | false | 200 | incomplete |
| Whitefield ITPL Main Road 560066 | ice cream | 1 | 30 | 0 | false | 200 | incomplete |
| Whitefield ITPL Main Road 560066 | chips | 1 | 30 | 0 | false | 200 | incomplete |
| Whitefield ITPL Main Road 560066 | paneer | 1 | 30 | 0 | false | 147 | incomplete |
| Yelahanka New Town 560064 | protein bar | 1 | 30 | 0 | false | 200 | incomplete |
| Yelahanka New Town 560064 | peanut butter | 1 | 30 | 0 | false | 200 | incomplete |
| Yelahanka New Town 560064 | greek yogurt | 1 | 30 | 0 | false | 200 | incomplete |
| Yelahanka New Town 560064 | cold coffee | 1 | 24 | 0 | false | 200 | incomplete |
| Yelahanka New Town 560064 | energy drink | 1 | 27 | 0 | false | 200 | incomplete |
| Yelahanka New Town 560064 | dark chocolate | 1 | 30 | 0 | false | 200 | incomplete |
| Yelahanka New Town 560064 | muesli | 1 | 30 | 0 | false | 200 | incomplete |
| Yelahanka New Town 560064 | ice cream | 1 | 30 | 0 | false | 200 | incomplete |
| Yelahanka New Town 560064 | chips | 1 | 30 | 0 | false | 200 | incomplete |
| Yelahanka New Town 560064 | paneer | 1 | 24 | 0 | false | 147 | incomplete |

The saved pages all pass the earlier product-page checks and the expanded structural checks. They contain 1,317 rows, including **43 repeated `(store, product, variant)` identities across continuation-page boundaries**. Those records retain distinct source positions; they are not silently removed or renumbered. There are 1,274 distinct identities among the 1,317 saved rows.

### Coverage of the 1,317 validated records

| Field | Present | Observed values |
|---|---:|---|
| Explicit Flywheel-ad flag | 1,317 / 1,317 | `false` for all; this only means not flagged as Flywheel ads. |
| Stock status | 1,317 / 1,317 | `true` for all observed records. |
| Price | 1,317 / 1,317 | All parsed; exported range ₹16.00–₹1,188.00 using the documented `sellingPrice` conversion. |
| Store ID | 1,317 / 1,317 | Six distinct IDs across the three locations. |
| Required CSV columns | 0 missing values | Includes `sponsored=false` only as the explicit Flywheel-ad indicator. |

The generated `zepto_partial.csv` contains these **1,317 validated rows** and the required 11-column schema. The pre-existing `zepto_final.csv` and `zepto-review.csv` remain at 861 rows and were not overwritten. The separate `zepto_submission.csv` applies the explicit-general-sponsorship rule above and preserves all saved ranks and repeated records.

### Submission-copy missing values

The current `zepto_submission.csv` has 1,317 rows. Missing-value counts are: `locality` 0, `keyword` 0, `position` 0, `product` 0, `brand` 0, `sponsored` 1,317, `price` 0, `in stock` 0, `units available` 0, `store_id` 0, and `crawled_at` 0. Every general sponsorship value is blank because the saved responses provide the Flywheel-specific flag but no explicit general sponsored flag. Do not interpret those blanks as `no`.

### Validation and rate-limit diagnosis

The previous validator rejected any page with zero named `productResponse` records before checking whether it was a legitimate final page. That is a confirmed code path that would reject an empty final page. The saved files contain no empty page, so it cannot be confirmed as the cause of the user-reported rejected attempts. Because the old collector did not preserve rejected bodies, their exact schema errors cannot be identified retrospectively. Other strict rejection reasons now reported without exposing product data include: page number mismatch/missing, missing or invalid count/total/end metadata, `pageProductCount` mismatch, invalid or non-increasing positions, autocomplete/error content, and missing/non-sequential continuation parameters.

The revised validator accepts a zero-product page only when it has a matching `currentPage`, `pageProductCount: 0`, valid total metadata, and `hasReachedEnd: true`. It continues to reject inconsistent counts and malformed pages. Rejected HTTP-200 page bodies are retained under the search's `rejected/` directory, alongside a sanitized diagnostic sidecar; no rejected attempt from the prior run was recoverable.

The new paginator stops on HTTP 429 and persists `Retry-After` as UTC in the per-search `checkpoint.json`. Delta-seconds and HTTP-date forms are handled; if the header is absent or invalid, a conservative 15-minute delay is used, with at least a 60-second cooldown. A global check prevents requests to other searches while any saved rate-limit checkpoint remains active. Access denials/challenges are checkpointed for manual review. A failed validation requires an explicit `RETRY` confirmation after inspection. Each page save updates the checkpoint; page requests must advance sequentially, and existing page files are never overwritten. Keyboard interruption is reported and leaves validated pages/checkpoints available for resume.

No live requests were made to validate the revised retry handling or pagination transport. The previous 429 has no saved `Retry-After`, so its required wait cannot be inferred. A manual hold was recorded at `private/product-results/rate-limit-pause.json`; collection now refuses to run until the operator explicitly acknowledges that the platform cooldown elapsed. This is intentionally not an estimated Retry-After.

### Next steps (only after the platform cooldown is confirmed elapsed)

Run these commands from the project root. Do not use the acknowledgement command until the cooldown has actually elapsed:

```powershell
.\.venv\Scripts\python.exe zepto.py acknowledge-rate-limit
.\.venv\Scripts\python.exe zepto.py collect
.\.venv\Scripts\python.exe zepto.py export-partial
```

The acknowledgement prompt requires typing `ACKNOWLEDGE`; any active per-search rate-limit checkpoint still blocks collection. Review the saved sanitized diagnostics before confirming a validation-failed search retry. `collect` will stop if a new 429/access denial/challenge occurs, retain its checkpoint, and make no further requests. After all searches have a consistent completion state, preserve the current files and then run `.\.venv\Scripts\python.exe zepto.py export` to regenerate the complete export. The current final CSV was not overwritten in this audit. `python zepto.py export-submission` creates the distinct submission copy from locally saved pages; it does not contact Zepto or rewrite the historical CSVs.
