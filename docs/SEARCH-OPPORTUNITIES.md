# Google Search Console — local query opportunities

This is a browser-only, manual import, not a connected Google account, an OAuth
integration, a keyword-volume service or a ranking tracker.

1. In Google Search Console select the store property, its Search results
   performance report, date range and filters, then export as CSV.
2. Extract the archive locally and choose the Queries CSV (not Pages or Chart).
3. In Rooz SEO select the store in SEO Audits, confirm the export belongs to
   that store, and read the report. The app cannot verify that file provenance.
4. Review the suggested opportunities and optionally download the filtered
   repair plan. Remove the import when finished. Results are in-memory only;
   switching stores or leaving the view discards them.

Google's documentation:
<https://support.google.com/webmasters/answer/12919797>

## Analysis boundary

- English/Arabic header aliases, UTF-8 (including BOM), comma/semicolon/tab
  delimiters, strict quoted fields, 1 MiB maximum, up to 1,000 query rows,
  length and numeric limits. Duplicate queries or inconsistent metrics reject
  the entire import; no partial or silent guessing. Not all localized exports
  have been tested using real files.
- Counts and weighted CTR describe only the imported query rows; they are
  not whole-property totals. No extrapolated volumes, predicted visits, dates
  or automatic page mappings. A missing position exported as zero is not a
  valid rank for opportunity rules.
- Trial opportunity rules: at least 20 impressions; position 1–10 plus CTR
  below 2% for snippet review; position 4–20 otherwise for near-top
  opportunities; position >20 for content research. These are explicit
  heuristic thresholds, not Google guidelines or a guarantee of results.
  Check search intent/page relevance in Search Console before changing content.
- File contents stay in the browser's component state. No backend or provider
  calls, credentials, analytics upload, local/session storage or automatic
  publication. Exports use the existing spreadsheet formula-injection guard.
- The next integration phase should use official Search Console OAuth with
  read-only permission, server-side property verification, bounded query
  windows, secure token storage, revocation, and plan quotas.
