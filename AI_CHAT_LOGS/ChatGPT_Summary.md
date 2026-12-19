# QuickShelf | ChatGPT conversation summary

Prabhash Kumar Singh · Netr Founding Engineer take-home

This English summary condenses the available development discussion in English and Hinglish. Some early assistant replies were unavailable. The project includes selected original ChatGPT messages and a separate Copilot transcript.

## What we built

The first decision was to keep the two data sources separate. The Peakfuel dashboard uses the QuickShelf mock server. The Zepto export records observations from real searches. Prabhash ran the application locally, selected delivery locations and shared browser results and terminal output. ChatGPT helped implement and review the project. Copilot made local edits and ran checks.

## How the discussion changed the implementation

**Dashboard and assistant.** Questions about weekly visibility needed reproducible answers. The model interprets the question into allowed filters. SQLite calculates the metrics and supporting evidence. The interface shows the scope of each answer because it can differ from the dashboard selectors. Review questions exposed a bug where an unknown location could return all-store results. The offline parser was updated to catch unsupported locations.

**Zepto collection.** The first ten saved responses contained autocomplete suggestions. Inspecting the product names showed why a successful HTTP response alone was insufficient. The collector now checks for actual listings and reports missing fields. A later search returned 30 products but failed validation because the parser required several optional fields. The revised parser preserves unknown values and records validation warnings.

**Evidence for sponsored placement.** A later peanut-butter search appeared useful for checking historical labels. Only 15 of 27 names matched at the same position, and none of the 27 store IDs matched. We excluded those later labels from the earlier export. A false value for one advertising format also could not establish that a listing was organic.

## What the checks established

The recorded QuickShelf review passed 52 automated tests, 20 offline questions and three calculation checks. A restart test resumed after 24 pages and reached 48 without requesting the first 24 again.

The Zepto export contains 1,317 observations across 10 keywords and three Bengaluru locations. HTTP 429 interrupted collection. The saved pages do not establish complete pagination, and sponsored status remains unknown. These limitations apply to the live data even though the software checks passed.
