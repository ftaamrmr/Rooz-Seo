# Manual plan entitlements (pilot operations)

This is an administrator-operated usage entitlement, **not payment or billing**.
No prices, card collection, invoices, automatic renewal, or marketplace
subscription event processing are implemented. Free remains the only default
plan. An authorized platform administrator can define additional plan codes
and limits in the admin page and assign one to an existing account.

- Account owners and members may read their own account's usage in SEO Audits.
  Other users receive 404. Usage is an informational snapshot, not permission
  to start an audit. It counts every reservation created in the current UTC
  calendar month, including failed and cancelled reservations, matching
  admission. The counters are shared across stores and are never reset by a
  plan change. Global platform caps, flags and domain approval still apply.
- The plan administration UI uses internal authenticated routes:
  POST /api/v1/admin/plans, GET /api/v1/admin/accounts, and
  PUT /api/v1/admin/accounts/{id}/plan. A change includes the expected current
  plan ID to reject stale edits. Only the platform superuser may use them.
  The account row and global admission lock serialize changes with existing
  store creation and audit execution. Active reservations or running audits
  block reassignment; a lower store cap cannot strand existing stores.
  Existing plan-limit edits are unchanged. A repeated same-plan assignment
  is a no-op. Successful creation/assignment writes an audit log.
- GET /api/v1/accounts/{id}/plan-usage returns current quota and consumption.
  No billing identifiers or payment state are collected.

Do not activate paid sales merely because this exists. Marketplace lifecycle
and entitlement reconciliation, plan expiration, refunds/cancellation,
app approval, authentication and live staged end-to-end verification remain
commercial-release gates. Prices and paid tiers must be explicitly configured
after reviewing the actual Salla partner agreement, rather than inventing
billing status.
