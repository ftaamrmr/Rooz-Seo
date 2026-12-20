# Architecture

## Phase 1 stack

- **API:** Python 3.14, FastAPI, Pydantic settings, and JWT bearer auth.
- **Persistence:** PostgreSQL, SQLModel/SQLAlchemy, and Alembic migrations.
- **Web:** React, TypeScript, TanStack Router/Query, Tailwind CSS, and the
  template's shadcn/ui components.
- **Jobs:** Celery worker with Redis broker/result backend. JSON-only task
  serialization and persisted task status are configured; no SEO tasks are
  registered in this phase.
- **Runtime:** Docker Compose. Backend and worker connect to PostgreSQL/Redis
  through an internal-only data network; only the backend is intended to be
  routed by a reverse proxy.

## Domain model

`User` retains the template's authentication fields. A user can join one or
more `Account` records through `AccountMembership`; memberships are `owner` or
`member`. Platform administrators remain a separate platform-level role using
the existing `User.is_superuser` flag. Public registration cannot set that flag.

An account references a `SubscriptionPlan`; Phase 1 seeds a `free` plan with a
one-store limit and zero monthly audits. `Store` records belong to an account,
and the initial supported platform value is `salla`. `AuditLog`, `JobRun`,
`ApplicationError`, and `Notification` provide operational/product foundations.
No payment processor, subscription billing lifecycle, audit result, or
notification delivery is implemented.

## API boundaries

- `POST /api/v1/accounts/onboard` creates an account, its owner membership, a
  Salla store, and an audit record in one transaction.
- `GET /api/v1/accounts` and `GET /api/v1/stores` return only memberships and
  stores belonging to the authenticated user.
- `POST /api/v1/accounts/{account_id}/stores` requires account ownership and
  enforces the referenced plan's store limit while holding a row lock on the
  account, so concurrent store-creation requests cannot exceed the limit.
- Admins can approve or revoke an exact store domain for future crawling and
  set plan audit quotas. Disabled-by-default audit reservations serialize
  admission across accounts and enforce plan/global page and concurrency
  limits. They do not execute tasks or perform network requests.
- These controls are API-only: platform admins use
  `POST`/`DELETE /api/v1/admin/stores/{store_id}/crawl-approval` and
  `PATCH /api/v1/admin/plans/{plan_id}`. Account owners can create and cancel
  reservations under `/api/v1/accounts/{account_id}/audit-reservations`.
  A cancelled or expired reservation still counts toward the monthly quota;
  reservations do not represent completed audits.
- `GET /api/v1/accounts/{account_id}/audit-logs` requires membership in that
  account.
- `/api/v1/admin/*` is guarded by the existing platform-superuser dependency.
- Existing template auth, password recovery, user settings, and user-owned
  items remain available.

Inaccessible account IDs return 404 to avoid disclosing tenant existence.
Database queries use SQLModel expressions rather than constructing SQL from
input.

## Frontend

Arabic is the default locale; the language provider synchronizes `lang` and
`dir` on the document. The shared dashboard layout uses a right-side sidebar
for RTL and left-side navigation for LTR. Core onboarding, dashboard, store
management, auth, and navigation strings are bilingual. Only Phase 1 routes
are enabled; future SEO/GEO areas are disabled and labelled as upcoming.

## Integration seams

`backend/app/integrations/base.py` defines provider identifiers and the
`IntegrationProvider` protocol for Salla Merchant API/OAuth, Google Search
Console, GA4, PageSpeed Insights, Scrapy, Lighthouse, OpenAI-compatible
providers, and Groq. These are interfaces only: no API endpoints, credentials,
or outbound requests are assumed.

`backend/app/security/ssrf.py` rejects malformed/non-public URL inputs and
non-global resolved IPs. Future crawlers must resolve and validate addresses at
connection time, bind the connection to the validated address, and re-check
every redirect to prevent DNS rebinding and redirect-based SSRF.

## Migrations and operations

The initial tenant migration adds plan, account, membership, store, audit,
job, error, and notification tables and seeds the Free plan. Backend startup
runs migrations and idempotent initial-data creation. PostgreSQL and Redis
data persist in named volumes.
