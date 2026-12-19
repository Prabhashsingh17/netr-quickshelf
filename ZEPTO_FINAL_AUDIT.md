# Zepto Part 1 — Final Offline Data Quality Audit

**Audit date:** 2026-12-19  
**Scope:** Saved Zepto Part 1 responses, pagination state, extraction/ranking, sponsorship, duplicates, store IDs, and collection safety.  
**Network:** Offline only. No Zepto requests were made. No QuickShelf or Gemini code was changed.

> Historical snapshot. The current implementation pauses conflicting searches at review, including Greek yogurt. See ZEPTO.md for current collection rules.

## Executive findings

- The active collection contains **54 product-response JSON pages**: 30 initial pages and 24 continuation pages, representing **1,317 rows** across all 30 locality-keyword searches. All 54 files have timestamps and pass the current page-structure validator.
- Row totals by locality are Koramangala 744, Whitefield 288, and Yelahanka 285.
- There are **zero confirmed-complete searches**. Twenty-nine latest pages say `hasReachedEnd: false` and provide a continuation. The Koramangala Greek-yogurt last page says `hasReachedEnd: true` but also provides `nextPageParams.pageNumber: 7`; its 57 cumulative rows conflict with `totalProductCount: 200`. This is a real contradiction, not evidence that either number is correct.
- A confirmed code bug caused the old completion check to accept any `hasReachedEnd: true` page without checking continuation parameters or cumulative counts. That would have caused Greek yogurt to be skipped before requesting page 7. The check is fixed; this search is now classified as conflicting/incomplete.
- The previous failed page bodies and validation diagnostics were not saved. Consequently, the exact cause of those historical validation failures cannot be recovered. The 24 continuation pages that *are* saved all pass current structural validation.
- `zepto_partial.csv` and `zepto_submission.csv` both preserve all 1,317 saved rows in API order and retain source ranks as one-based positions. Four searches contain source-rank gaps; the exporter did not create them.
- There are **43 repeated `(locality, keyword, store ID, product ID, variant ID)` identities** across adjacent page files. These repeats originate in the saved API responses, not CSV deduplication. Their exact cause—pagination overlap versus duplicate ranking entries—cannot be proven offline.
- The saved responses support only the narrow statement that products were **not marked as Flywheel ads**. They do not support general sponsored/organic classification. The submission CSV correctly leaves general `sponsored` blank.
- The previous HTTP 429 remains under a **manual global hold**. Its `Retry-After` was not recorded. The hold was not acknowledged, changed, or bypassed.

## Scope and preservation

The 54 audited pages are under `private/product-results/`: 30 `0-`, `1-`, and `2-` initial search files plus 24 `*-pages/page-NNNN.json` continuations. The ten older JSON files directly under `private/` are separate autocomplete captures: each has zero product records and classifies as autocomplete suggestions with metadata/filters. They are not product pages and are not included in the 54-page/1,317-row totals.

No JSON, timestamp, CSV, or existing rate-limit file was edited during the audit. No production collection or export command was run. Regression tests exercised collector control flow only with temporary directories and mocked Playwright. The existing per-search checkpoint and rejected-response directories are absent; the existing global hold file is retained.

## Pagination and validation

### Confirmed observations

For each of the 54 saved product pages:

- The filename page number matches `currentPage` (initial pages are page 0).
- `pageProductCount` equals the count of named `productResponse.product` records extracted from the response.
- Product positions are strictly increasing and contiguous *within that saved page*.
- Every continuation page uses the source's nominal 30-position slot (`pageNumber * 30`) and then returns the observed number of records. A short page therefore leaves source positions unobserved before the next page's fixed offset.
- The page's `nextPageParams.pageNumber` is sequential. All latest pages in the 30 searches have a non-empty continuation parameter.

No saved page fails the current validator. That does not explain the earlier reported failed pages: neither their response bodies nor rejected-page diagnostics exist in the saved data. Short pages (including one-, two-, and three-record pages) are not themselves malformed: their declared count matches the actual named product rows.

### Greek-yogurt discrepancy

Koramangala Greek yogurt has seven saved pages, with counts **30, 9, 1, 9, 3, 3, 2 = 57**. Their observed zero-based positions are:

`0–29`, `30–38`, `60`, `90–98`, `120–122`, `150–152`, `180–181`.

All seven pages report `totalProductCount: 200`; the last page is page 6 and reports both `hasReachedEnd: true` and `nextPageParams: {"pageNumber": 7, "filterMode": 1}`. The response-level organic counters also say 200, but are aggregate metadata, not a product list. There is no saved page 7. Thus:

- **Confirmed:** 57 product records are saved; page 7 is advertised by the continuation object; the terminal flag and continuation conflict; the reported total differs by 143.
- **Not confirmed:** that 143 more products exist, that the 200 total is accurate, that the end flag is accurate, or that page 7 would return products.
- **Conclusion:** pagination is unresolved. The old collector's end-flag-only check would have skipped the available page-7 continuation. The updated logic will not treat this response as complete and can follow the valid continuation only after the manual rate-limit hold is cleared through the permitted process.

Across all searches, reported totals are 200 for 27 searches and 147 for the three paneer searches (sum 5,841). The arithmetic difference from 1,317 saved rows is 4,524, but it is **not a verified missing-record count**. Totals and continuation/end markers are not sufficiently consistent to use as a completeness oracle.

### Per-search coverage

Locations are abbreviated `K` = Koramangala 5th Block, `W` = Whitefield ITPL Main Road, and `Y` = Yelahanka New Town. Rank gaps count missing zero-based source positions between the minimum and maximum position observed for that search. `Next` is the latest saved `nextPageParams.pageNumber`.

| Location | Keyword | Pages | Rows | Reported total | Latest end / next | Rank gaps | Repeated identities |
|---|---|---:|---:|---:|---|---:|---:|
| K | chips | 1 | 30 | 200 | false / 1 | 0 | 0 |
| K | cold coffee | 3 | 51 | 200 | false / 3 | 18 | 7 |
| K | dark chocolate | 4 | 102 | 200 | false / 4 | 9 | 10 |
| K | energy drink | 3 | 75 | 200 | false / 3 | 0 | 8 |
| K | greek yogurt | 7 | 57 | 200 | true / 7 | 125 | 5 |
| K | ice cream | 5 | 150 | 200 | false / 5 | 0 | 2 |
| K | muesli | 2 | 57 | 200 | false / 2 | 0 | 4 |
| K | paneer | 1 | 30 | 147 | false / 1 | 0 | 0 |
| K | peanut butter | 3 | 87 | 200 | false / 3 | 0 | 3 |
| K | protein bar | 5 | 105 | 200 | false / 5 | 18 | 4 |
| W | chips | 1 | 30 | 200 | false / 1 | 0 | 0 |
| W | cold coffee | 1 | 30 | 200 | false / 1 | 0 | 0 |
| W | dark chocolate | 1 | 30 | 200 | false / 1 | 0 | 0 |
| W | energy drink | 1 | 27 | 200 | false / 1 | 0 | 0 |
| W | greek yogurt | 1 | 21 | 200 | false / 1 | 0 | 0 |
| W | ice cream | 1 | 30 | 200 | false / 1 | 0 | 0 |
| W | muesli | 1 | 30 | 200 | false / 1 | 0 | 0 |
| W | paneer | 1 | 30 | 147 | false / 1 | 0 | 0 |
| W | peanut butter | 1 | 30 | 200 | false / 1 | 0 | 0 |
| W | protein bar | 1 | 30 | 200 | false / 1 | 0 | 0 |
| Y | chips | 1 | 30 | 200 | false / 1 | 0 | 0 |
| Y | cold coffee | 1 | 24 | 200 | false / 1 | 0 | 0 |
| Y | dark chocolate | 1 | 30 | 200 | false / 1 | 0 | 0 |
| Y | energy drink | 1 | 27 | 200 | false / 1 | 0 | 0 |
| Y | greek yogurt | 1 | 30 | 200 | false / 1 | 0 | 0 |
| Y | ice cream | 1 | 30 | 200 | false / 1 | 0 | 0 |
| Y | muesli | 1 | 30 | 200 | false / 1 | 0 | 0 |
| Y | paneer | 1 | 24 | 147 | false / 1 | 0 | 0 |
| Y | peanut butter | 1 | 30 | 200 | false / 1 | 0 | 0 |
| Y | protein bar | 1 | 30 | 200 | false / 1 | 0 | 0 |

### Exact source-rank gaps

The source `position` values are zero-based. The following are the only gaps within each search's observed position range:

| Location / keyword | Missing zero-based positions |
|---|---|
| K / cold coffee | 21–29, 51–59 |
| K / dark chocolate | 27–29, 57–59, 87–89 |
| K / greek yogurt | 39–59, 61–89, 99–119, 123–149, 153–179 |
| K / protein bar | 84–89, 108–119 |

These are present in the raw response positions: page contents are internally contiguous, but short response pages are followed by positions at the next 30-slot offset. The extractor's named-product count matches `pageProductCount`, and there are no duplicate positions within a search. Both CSV exports were compared with an ordered projection of the saved raw pages; all 1,317 rows match on locality, keyword, one-based `position`, product, and brand. Source ranks were not removed, compressed, or renumbered. The response evidence cannot determine whether absent rank slots were filtered upstream, omitted by the service, or otherwise unavailable.

## Repeated product identities

The identity key was `(locality, keyword, product-level store ID, product ID, variant ID)`. All IDs are present for all 1,317 records. There are 43 repeated identity groups (43 extra rows), leaving 1,274 distinct identities. Each repeat is across adjacent page files in the same Koramangala search; none is a duplicate rank or a CSV-only duplicate. The other two localities have no repeated identity group in their saved first pages.

The source-position pairs below are zero-based. They identify all 43 repeated groups without exposing raw product or store identifiers:

| Keyword | Repeated source-position pairs |
|---|---|
| cold coffee (7) | 17/30, 18/31, 19/32, 20/33, 48/60, 49/61, 50/62 |
| dark chocolate (10) | 25/30, 26/31, 53/60, 54/61, 55/62, 56/63, 83/90, 84/91, 85/92, 86/93 |
| energy drink (8) | 24/30, 25/31, 26/32, 27/33, 28/34, 29/35, 58/60, 59/61 |
| greek yogurt (5) | 26/30, 27/31, 28/32, 29/33, 122/150 |
| ice cream (2) | 59/60, 119/120 |
| muesli (4) | 26/30, 27/31, 28/32, 29/33 |
| peanut butter (3) | 29/30, 58/60, 59/61 |
| protein bar (4) | 29/30, 59/60, 83/90, 107/120 |

For 35 groups, canonicalized `productResponse` payloads are identical; eight differ. The differing paths are confined to `discountAmount`, `discountPercent`, `discountedSellingPrice`, `pricingData.pricingEntityPrices[].discountedSellingPrice`, `sellingPrice`, `superSaverSellingPrice`, `valueBasedDiscount.nonPassDiscountTier`, `valueBasedDiscount.nonPassTotalDiscount`, `availableQuantity`, `quantity`, `productVariant.quantity`, and `productCardTags.slot3[].id`. This is evidence of repeated source listings across page boundaries, not evidence of why the service repeated them. The responses alone cannot distinguish accidental pagination overlap from intentional duplicate ranking entries or changes during capture. **All rows and ranks remain preserved**; no deduplication was applied.

## Sponsored and advertising metadata

The complete nested product, variant, card-tag, and response-level advertising-related fields were checked across all 54 pages:

- No generic product-level `isSponsored`, `sponsored`, or `is_sponsored` field exists in the saved product responses.
- Each of the 1,317 records has two matching `is_fly_wheel_ad: false` copies: one in `productResponse.meta` and one in `productVariant.meta`. This supports only “not marked as a Flywheel ad.” It does **not** establish “organic” or “not sponsored by any other mechanism.”
- The same product/variant metadata contains `ads_deboosting_old_position`, `ads_deboosting_new_position`, `ads_flywheel_old_position`, and `ads_flywheel_new_position`, all zero. `cachedReRankingParams.IsOrganicBucket` is false and `OrganicScore` is zero, but the saved response does not define those ranking fields as a general sponsorship classification.
- Each page has response-level `ads_meta` with `deboosting: null` and `fly_wheel: null`; `ads_organic_overlap_meta` is empty. The page also carries aggregate organic counters (`total_organic_products` and `instock_organic_products`: 200 on 51 pages, 147 on three paneer pages; `oos_organic_products`: zero). These aggregate counts are not linked to specific product/variant IDs.
- `pricingCampaigns` is null, `zeptoPassPricingCampaigns` is empty, and all 525 observed `tabIdStoreProductMap` objects are empty. No product-to-ad campaign mapping or advertising label was found in the product-card tags.
- The submission CSV leaves the general `sponsored` column blank for all 1,317 rows. This is correct: unknown is not “no.”

No supported evidence exists to classify any of the 1,317 records as generally sponsored or organic.

## Store and locality validation

Store IDs below are anonymized labels; the raw identifiers remain in the private source files.

| Configured locality | Parent `storeIdUsedStressRanking` | Product store IDs in 1,317 records |
|---|---|---|
| Koramangala | S3 on all 34 saved pages | S3: 677; secondary S4: 67 |
| Whitefield | S1 on all 10 saved pages | S1: 282; secondary S6: 6 |
| Yelahanka | S5 on all 10 saved pages | S5: 281; secondary S2: 4 |

Secondary IDs occur in Koramangala protein bar (11), peanut butter (28), cold coffee (7), energy drink (7), dark chocolate (1), and muesli (13); in Whitefield peanut butter and muesli (3 each); and in Yelahanka peanut butter (3) and muesli (1). The parent ID remains the dominant product ID in every locality.

The responses record the parent ranking-store ID and product-level store IDs, but contain no exact requested-locality text or store address/city field with which to independently confirm the geographic assignment. Empty store-product mapping objects do not link secondary IDs to fulfillment metadata. The secondary IDs may represent fulfillment differences or inconsistent assignment; neither interpretation is confirmed. They have not been rewritten.

## Confirmed bugs and fixes

1. **False pagination completion.** The previous `_search_pages_complete` returned true on `hasReachedEnd: true` alone. It ignored a non-empty sequential continuation and ignored a cumulative count mismatch. This would skip the Greek-yogurt page-7 continuation. The new `_search_completion_status` distinguishes:
   - `confirmed_complete`: end flag true, no continuation, and cumulative observed rows equal the reported count;
   - `continuation_available`;
   - `end_flag_conflicts_with_continuation`;
   - `end_flag_total_mismatch`;
   - missing/invalid continuation and other unverified states.
   
   A search is now considered complete only in the confirmed state. Conflicts are not silently accepted. If no continuation is available but the evidence is inconsistent, the checkpoint is `completion_unverified`, marked not retry-eligible, and collection reports the unresolved status rather than claiming success.

2. **Global manual-hold tuple handling.** `_all_saved_retry_blocks()` returns a two-field record for the global manual hold, while `_collect()` previously unpacked every block as a three-field per-search record. That caused a `ValueError` before the hold could be reported cleanly. The launcher now handles both block shapes and returns before initializing Playwright. The hold remains enforced.

3. **Regression coverage.** Tests now cover a true end flag with a valid continuation, a count-mismatched terminal page, a consistent terminal page, resume through a contradictory end marker, preserved position gaps/repeated rows, and refusal to initialize Playwright under a manual global hold. The empty-final-page fixture now uses an empty continuation object consistent with its terminal state.

No source response, checkpoint, or CSV was altered by these fixes.

## Rate-limit and access-control status

`private/product-results/rate-limit-pause.json` still records `status: manual_hold` for the previous HTTP 429. Its `retry_after_utc` is null because the header was not saved. The hold file was read only and was not acknowledged. There are no per-search checkpoint files or rejected-response diagnostics from the old collection attempt.

The collector checks the global hold before launching the visible browser. New HTTP 429 responses are stopped immediately; `Retry-After` delta-seconds and HTTP-date values are parsed, a conservative fallback is used when a new response omits/invalidates the header, and the per-search checkpoint prevents early resumption. HTTP 401/403 and detected access challenges also stop collection. Automated tests cover the parser and the stop/checkpoint behavior; no live response was used to verify current platform cooldown instructions.

Because the original 429 header is unavailable, the elapsed cooldown cannot be established from the saved evidence. Do not clear the hold based on an estimate or run the collector now.

## Current coverage and unresolved issues

| Item | Current state | Evidence needed |
|---|---|---|
| Product responses | 54 saved pages, 1,317 rows, all 30 searches represented | Additional authorized pages and clear terminal/continuation metadata |
| Confirmed search completion | 0 of 30 | Consistent end marker, no continuation, and matching cumulative rows; if signals conflict, platform documentation or fresh authorized evidence |
| Prior validation failures | Exact cause unknown; failed bodies/diagnostics absent | A future rejected response body plus its sanitized diagnostic |
| Greek yogurt | 57 rows / reported 200; end flag conflicts with next page 7 | Authorized page-7 response and subsequent pagination metadata |
| Position gaps | Source ranks preserved; four searches have gaps | API documentation or complete authorized responses explaining missing positions |
| Repeated identities | 43 repeated source identities across adjacent pages | API pagination contract or full authorized page sequence to distinguish overlap from duplicate ranking |
| General sponsorship | Unknown for all 1,317 records | Explicit generic product/variant ad flag or campaign records linked by product/variant ID |
| Secondary stores | 77 product rows use secondary IDs; locality mapping unproven | Authorized store-ID-to-locality/fulfillment mapping, without private address disclosure |
| Previous 429 | Global manual hold active; no saved `Retry-After` | Platform-provided cooldown confirmation and explicit authorization to resume |

## Automated verification

Ran the full suite locally after the Zepto code and test updates:

```text
python -m unittest -v
Ran 37 tests
OK
```

The run emitted one third-party Starlette/httpx deprecation warning. The offline checks also confirmed all 54 pages pass the current validator and both 1,317-row CSV exports preserve the ordered source position/product projection. No Zepto network calls were made; provider/network test paths were mocked. QuickShelf application code, dashboard, database, and Gemini integration were not changed.

## Exact next steps for permitted collection

**Do not run these commands until collection is explicitly authorized and the platform cooldown for the existing 429 is confirmed elapsed.** First make a timestamped backup of current exports; do not overwrite raw responses or remove the hold:

```powershell
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
Copy-Item .\zepto_partial.csv ".\zepto_partial-before-collection-$stamp.csv"
Copy-Item .\zepto_submission.csv ".\zepto_submission-before-collection-$stamp.csv"
```

Only after authorization and verified cooldown, acknowledge the hold interactively, then resume:

```powershell
.\.venv\Scripts\python.exe zepto.py acknowledge-rate-limit
# Type ACKNOWLEDGE only after confirming the platform cooldown has elapsed.
.\.venv\Scripts\python.exe zepto.py collect
```

The collector must stop on any new 429, 401/403, access denial, or bot challenge. Review every rejected response and its sanitized diagnostic before any explicit retry. Continue only through saved sequential `nextPageParams`; do not infer missing pages, totals, sponsored values, or store mappings. After collection stops safely, inspect the new per-search completion statuses and then, if appropriate, regenerate local exports:

```powershell
.\.venv\Scripts\python.exe zepto.py export-partial
.\.venv\Scripts\python.exe zepto.py export-submission
```

If the API again presents conflicting end/count/continuation signals, leave that search marked unverified and obtain authoritative API semantics before claiming completeness.
