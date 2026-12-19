# Phase 1 report

## Delivered

- Replaced the generic template dashboard branding with Rooz SEO and an
  Arabic-first, bilingual RTL/LTR responsive interface with theme switching.
- Added authenticated merchant onboarding and Salla store management.
- Added Account, AccountMembership, Store, SubscriptionPlan, AuditLog,
  JobRun, ApplicationError, and Notification models.
- Added tenant-scoped store/account/audit APIs, owner/member checks, a seeded
  one-store Free plan with concurrency-safe store-limit enforcement, and a
  platform-admin API/dashboard for users, stores,
  plans, job records, errors, and audit logs.
- Added Redis/Celery worker configuration and persistent job-state signals.
- Added environment placeholders, secure settings validation, response
  security headers, registration role restrictions, and SSRF guard helpers.
- Reworked Compose for persistent PostgreSQL/Redis storage, health checks,
  internal data networking, and Coolify-compatible upstream HTTPS termination.
- Preserved the original MIT License and copyright notice.

## Database migration

`4b8c2f6a1d30_phase_1_tenants_and_operations.py` adds the initial Free plan and
the Phase 1 tenant/operations tables. It follows
`fe56fa70289e_add_created_at_to_user_and_item.py`.

## Explicitly not implemented

No website crawling, audit scoring/results, recommendations, GEO analysis,
Salla OAuth/API calls, Google integrations, PageSpeed calls, Lighthouse/Scrapy
execution, AI provider calls, subscription payment, or notification delivery.
Corresponding UI areas remain unavailable rather than showing simulated data.

## Important limitations

- Existing JWT bearer tokens remain stored in browser `localStorage`.
- There is no member invitation flow, store deletion flow, billing lifecycle,
  or merchant-facing audit history yet.
- Celery and Redis are configured and job status is persisted, but no SEO task
  is registered or enqueued in this phase.
- The SSRF helper is not a full crawler sandbox; future workers must pin and
  validate DNS answers and redirects at connection time.
- Before public launch, add controls against unlimited account creation
  (including signup/onboarding rate limits and abuse monitoring) and verify
  store ownership before enabling store audits or integrations. Neither
  account caps nor ownership verification is implemented in Phase 1.
- Tracked env files were removed from the working tree; this does not erase
  earlier Git history. Rotate any credentials that were ever committed.

## Recommended next phase

Build a deterministic, auditable crawl pipeline only after its network-level
SSRF protections, scope limits, data retention, queue lifecycle, and result
schema are agreed. Keep initial technical checks evidence-based and independent
of AI-generated content.
