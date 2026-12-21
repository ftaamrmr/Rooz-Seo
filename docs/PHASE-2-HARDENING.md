# Phase 2: audit execution hardening (development)

This incremental change is based on draft PR #5. It does not enable crawling,
schedule workers, publish jobs, integrate with Salla, or implement a merchant UI.

- Request attempts are charged durably before DNS/network activity, including
  redirects. Failed attempts or worker crashes do not refund the budget.
- The original requesting user must still be an active account owner. Strict
  lease token, expiry, approval and current plan checks remain required.
- Admission, cancellation, worker transitions and admin approval/plan changes
  share the audit advisory lock. No transaction holds that lock over network I/O.
- Old attempted, incomplete reservations with unknown historical request costs
  are terminally failed by the new migration; results are not deleted. Stop old
  workers before migration; downgrade cannot restore the discarded leases.
- Read-only tenant API routes list reservations and return persisted page/finding
  results. Empty results are real empty results, not synthetic scores.

## Validation and remaining release gates

Keep both audit feature flags disabled in production. Run backend lint and
full database-backed tests, migration upgrade/downgrade on disposable PostgreSQL,
generated client regeneration and frontend/Compose CI before approval.
No live crawling or production database access is necessary to run these tests.

Remaining: complete task dispatch and durable scheduling, owner verification,
network isolation and hard wall-clock timeouts (socket idle timeouts alone are
not sufficient), robots policy, redirect and DNS race regression tests, concurrent
revocation/plan-change tests, merchant-facing report UI, deployment validation,
and comprehensive secret/dependency/security scans. An in-flight socket cannot
be instantly revoked; limits are rechecked before each new connection.
