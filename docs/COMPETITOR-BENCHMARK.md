# Local competitor page benchmark

This feature compares two imported measured Lighthouse JSON reports for public
pages: a selected store page and a similar competitor page. It is not a
live crawler, keyword-ranking tracker, traffic estimator, commercial claims
validator, or automatic Google API integration.

The merchant opens the public pages in desktop Chrome, runs Lighthouse
Navigation with matching device, Performance and SEO categories and test
settings, saves each report as JSON, then imports both on SEO Audits. Google
PageSpeed API JSON wrappers containing `lighthouseResult` are also supported
when they contain the required fields. The app never queries PageSpeed or a
competitor. Official export instructions:
<https://developer.chrome.com/docs/lighthouse/overview>.

- Two bounded UTF-8 JSON files, at most 5 MiB each; reject invalid navigation
  results, runtime errors, private-style URLs, cross-host redirects (except
  www variants), query/fragment URLs, mismatching store or same-domain
  competitors. These are local format checks, not DNS, ownership or provenance
  verification. The merchant confirms both are comparable public pages.
- Only whitelisted numeric category scores, millisecond/unitless metrics and
  explicit binary SEO checks are retained in component memory. No raw report,
  screenshots, URLs with query strings, warnings text, credentials or file name
  are persisted or sent to any server.
- Scores are measured Lighthouse values, not invented Rooz SEO scores. Missing
  values remain unavailable. Lab timing and CLS can vary across runs; no
  real-user field measurement or ranking guarantee is implied.
- Numeric differences require matching provider format, Lighthouse version,
  device, known simulated/devtools throttling and enabled screen-emulation
  settings, no recorded warnings, and report timestamps within seven days.
  Otherwise show the measurements separately without deltas. Even matching
  settings do not make a single run statistically representative.
- A limited set of observed failing binary SEO checks provides suggested
  repair actions. A competitor pass is labeled only for matching source,
  version, device, no warnings and nearby report dates; it describes observed
  reports, never proven causation. Unsupported, manual, notApplicable or
  unavailable audits are not assumed to pass or fail.
- Switching stores or leaving the route clears the local state. Explicit CSV
  export includes evidence scope, date, URLs, measured values, deltas when
  comparable, and review actions using spreadsheet formula guards.

Future phase: enable bounded, read-only PageSpeed API calls after verified
egress, approved merchant scope, clear consent, quotas, and live staging tests.
Do not authorize direct crawling of unverified competitor domains.
