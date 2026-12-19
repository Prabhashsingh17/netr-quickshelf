# Yoga Bar on Zepto

**Finding.** Yoga Bar held 32 of 60 top-20 protein bar positions across three Bengaluru locations. For muesli, it trailed Kellogg’s 8–11 in the top eight but led 25–18 in the top twenty. I would investigate early muesli placement first. These counts include all observed placements.

**Collection.** I set each delivery location in a visible browser and used a protein bar search to identify Zepto’s listing endpoint. The collector rejected autocomplete responses, called the endpoint directly for the remaining terms and pages, and kept source ranks, store IDs and timestamps. I checked two displayed prices against API values (₹79 and ₹63). Three sanitized samples allow reviewers to check 90 listings.

**Coverage.** The [CSV](zepto_submission.csv) contains 1,317 observations from 54 pages across 3 locations × 10 keywords. HTTP 429 stopped collection. The original retry time was not recorded, so I preserved the checkpoint and paused automated requests. Twenty-nine searches still had a next-page pointer. Koramangala Greek yogurt reported an end and a next page together, with 57 rows against a reported 200. I marked all 30 searches incomplete. Ranks 1–20 occur exactly once in every search (600/600), so I compared brands at this common depth. Four searches have later gaps.

**Sponsorship.** The saved-response scan found 2,634 false Flywheel flags and 1,317 false organic-bucket flags. Neither identifies general sponsorship. With no explicit sponsored label in the scan, I left the field blank for all 1,317 rows. Blank means unknown. I excluded later browser observations because none of 27 store IDs matched at the same rank.

[Coverage by search](zepto_depth.csv) · [Verification details](Zepto-Appendix.md)
