# Zepto search visibility | Method and limitations

## Scope and capture

The work covers ten search terms in three Bengaluru localities: Koramangala 5th Block, Whitefield ITPL Main Road, and Yelahanka New Town. I selected each locality in a visible browser and used a protein-bar query to identify the product-listing request. The first attempt captured autocomplete suggestions; those were rejected. The collector validates product records and page metadata, stores each response before export, and resumes from validated local checkpoints.

The retained snapshot has 30 locality-keyword combinations, 54 saved response pages, and 1,317 validated product records. The original first-page set has 861 records; 24 saved continuation pages add 456 records. The current `zepto_partial.csv` contains the 1,317-record snapshot. Earlier `zepto_final.csv` and `zepto-review.csv` exports are preserved unchanged at 861 rows. `zepto_submission.csv` is a separate copy generated from the currently saved pages.

No live collection was started during this readiness audit. Raw response JSON remains under the ignored `private/` folder. Three samples in `samples/` were copied from the original first-page protein-bar responses and sanitized; the originals were not changed.

## Ranking and visibility

All 30 searches have positions 1-8 exactly once in the initial response pages. The saved API positions are retained in response order; continuation records keep their global source positions, including repeated product/variant identities. No rows were removed to make rankings contiguous. Four searches contain later rank gaps, which are documented in `DATA_QUALITY_REPORT.md`.

In the observed top eight, Yoga Bar occupies 13 of 24 slots for protein bar and 8 of 24 for muesli, and none for the other eight terms. These are counts from this partial snapshot, not market share estimates or a complete ranking of all products.

## Field interpretation

- **Price:** `sellingPrice` is exported in rupees after dividing the integer value by 100. This conversion is supported by the supplied browser observations of 7900 -> Rs 79 and 6300 -> Rs 63. It was not independently rechecked against Zepto during this offline audit.
- **Stock and quantity:** the saved records contain explicit stock and available-quantity fields. These describe the captured response only; missing data is not treated as zero or out of stock.
- **Sponsored:** the response has `is_fly_wheel_ad`, false for the saved records. This flag only indicates whether the product is marked as a Flywheel ad; it cannot establish that the product is not sponsored through another mechanism. The submission export writes `yes`/`no` only for an explicit generic sponsorship field and leaves unknown or conflicting values blank. A blank is not equivalent to `no`.
- **Store:** product-level store IDs are preserved. Each locality has a dominant ID and secondary IDs; the response data does not prove whether the secondary IDs are alternate fulfillment or inconsistent assignment. No IDs are rewritten.
- **Duplicates:** repeated product/variant appearances across pages are retained with their original positions. They are not silently deduplicated.

## Completeness and constraints

Eight searches have one or more continuation pages. Twenty-two remain at their first page; seven have partial continuations. The Koramangala Greek-yogurt response has seven saved pages and 57 records against a reported total of 200; its last page says `hasReachedEnd: true` but still supplies page 7 in `nextPageParams`. The other 29 searches also retain a next-page parameter and report `hasReachedEnd: false`. No search has confirmed completion. The overall 1,317 rows are an incomplete snapshot, not a full catalog. Estimates of remaining records or requests depend on API totals and page-size assumptions and are not observed data. See [ZEPTO_FINAL_AUDIT.md](./ZEPTO_FINAL_AUDIT.md) for the page-by-page offline findings and the pagination completion fix.

The prior collection stopped after HTTP 429. Its original `Retry-After` header was not saved, so the historical wait cannot be reconstructed. A manual hold remains in the private checkpoint and must not be acknowledged until the platform cooldown is confirmed. No requests were made for this audit, and the previous 429 does not authorize bypassing access controls.

The saved API responses do not independently establish whether page totals are complete, whether all available sponsored fields were captured, or whether secondary store IDs are legitimate. The user-provided price/display comparisons are the only price-unit confirmation. These limitations should accompany any interpretation of the CSV.

## Reproducible local commands

All commands below operate on local files except `collect`. Do not run `collect` unless fresh collection is explicitly authorized and any rate-limit hold has been reviewed and the cooldown confirmed.

```powershell
.\.venv\Scripts\python.exe zepto.py export-partial
.\.venv\Scripts\python.exe zepto.py export-submission
```

`export-submission` writes `zepto_submission.csv` from validated saved pages, keeps the required 11-column schema, preserves rankings and repeated rows, and leaves unverified general sponsorship blank. It does not modify the historical `zepto_final.csv` or `zepto-review.csv`.

## What reviewers can reproduce

Run `python verify_depth.py` to calculate uninterrupted rank coverage, internal gaps and Yoga Bar placements. Every search includes ranks 1–21. Two searches stop covering consecutive ranks at 21. Top 20 gives each location equal weight and leaves the remaining observations in the export. Run `python verify_visibility.py` to compare the top eight and twenty.

The original local scan covered 54 saved pages. It counted field occurrences, so 2,634 false Flywheel flags do not represent 2,634 distinct products. The 1,317 false organic-bucket flags are ranking metadata. No general sponsorship label was identified by the scan. The full scan uses private captures. Reviewers can check the supplied subset with `python verify_samples.py` and reconcile the archived page counts with `python verify_coverage.py`. The [later comparison](ZEPTO.md#visual-cross-check-of-product-cards) concerns one peanut butter page only.
