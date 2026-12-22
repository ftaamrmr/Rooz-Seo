# Phase 2: audit execution hardening (development)

This incremental development change is based on draft PR #5. It implements
opt-in background dispatch and a merchant audit workspace, but does not
enable crawling or integrate with Salla.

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

Keep all three audit feature flags disabled in production. Run backend lint and
full database-backed tests, migration upgrade/downgrade on disposable PostgreSQL,
generated client regeneration and frontend/Compose CI before approval.
No live crawling or production database access is necessary to run these tests.

Remaining: verify dispatch and scheduling end-to-end, owner verification,
network isolation and hard wall-clock timeouts (socket idle timeouts alone are
not sufficient), robots policy, redirect and DNS race regression tests, concurrent
revocation/plan-change tests, merchant report end-to-end validation, deployment validation,
and comprehensive secret/dependency/security scans. An in-flight socket cannot
be instantly revoked; limits are rechecked before each new connection.


## Opt-in dispatch architecture (not enabled)

The existing authenticated owner reservation endpoint persists execution intent
in the same transaction only when all three flags are true:
`AUDIT_RESERVATIONS_ENABLED`, `AUDIT_CRAWLING_ENABLED`, and
`AUDIT_DISPATCH_ENABLED`. They all default to false. The optional Compose
`audits` profile contains one Celery Beat scheduler on the internal data network.
Do not enable the profile or flags on a production or publicly accessible
deployment yet. Backend, worker and scheduler share identical audit settings.

When enabled in a future isolated test deployment, Beat runs recovery every
15 seconds. Pending requests become eligible after a 30-second publish cooldown;
explicitly retryable failures use the configured lease interval. A failed or
lost broker publication does not remove database intent. A later poll can
publish again, and database lease acquisition rejects duplicate deliveries.
Expired running leases are terminal, never automatically restarted; strict
lease validation remains required for every worker state transition.
The task has a 930-second soft and a 960-second hard execution limit. This
is an outer process limit, not a substitute for request-level wall-clock
deadlines, robots policy, or outbound network isolation.

Before testing, stop old workers and use only a disposable PostgreSQL/Redis
environment with mock HTTP transport. No real store crawling is required.


## Merchant workspace

The audit workspace reads capabilities for the selected store from its own
account, shows saved reports with real pages/findings, and allows creating
an explicit bounded request only if the server says the store is eligible.
Capability snapshots are not authorization: reservation admission and execution
still recheck all guards. Historic reservations without an execution request
are labeled as reserved rather than queued. Members can read reports but not
request or cancel audits. Findings are grouped by recorded severity/code with
Arabic/English deterministic guidance; no AI-generated scores or invented
metrics are used.
