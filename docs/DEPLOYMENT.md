# Deployment

## Hostinger VPS and Coolify

Use a supported Linux VPS with Docker and Coolify. Deploy this repository as a
Docker Compose application using `compose.yml` and `compose.deploy.yml`. In
Coolify, attach the public domain to the backend service on container port
`8000` and let Coolify terminate HTTPS. The backend serves the compiled React
application and API on the same origin.

Do not expose PostgreSQL or Redis through Coolify, host firewall rules, or
public port mappings. Compose routes backend/worker traffic through a private
`data` network to the database and Redis; the backend container is the only
public-reverse-proxy target.

## Required environment

Start from `.env.example`, then configure a private production environment:

- `PROJECT_NAME`, `FASTAPI_ENV=production`, `FRONTEND_HOST` (exact public
  `https://` origin), and `SECRET_KEY` (at least 32 unique random characters).
- `FIRST_SUPERUSER` and `FIRST_SUPERUSER_PASSWORD` (unique password of at
  least 12 characters).
- `POSTGRES_USER`, `POSTGRES_PASSWORD`, and `DATABASE_URL`; keep the URL's
  credentials aligned with the database service. URL-encode reserved characters
  in the URL or use URL-safe random password values.
- `REDIS_URL`, `SMTP_*`/`EMAILS_FROM_*` when email is configured, and optional
  `SENTRY_DSN`.

Replace every `replace_with_...` placeholder. The application rejects known
placeholder secrets outside development. Never set production secrets in
tracked files or build arguments.

The Compose file requires `PROJECT_NAME`, `FASTAPI_ENV`, `SECRET_KEY`,
`FIRST_SUPERUSER`, `FIRST_SUPERUSER_PASSWORD`, `FRONTEND_HOST`, `DATABASE_URL`,
and `POSTGRES_PASSWORD`; `POSTGRES_USER` and `REDIS_URL` have defaults, but
should be set explicitly in a managed deployment. Configure these optional
mail/monitoring variables only when used: `SMTP_HOST`, `SMTP_PORT`, `SMTP_TLS`,
`SMTP_SSL`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAILS_FROM_EMAIL`,
`EMAILS_FROM_NAME`, and `SENTRY_DSN`.

## Startup and health

Optional abuse-control settings are `SIGNUP_RATE_LIMIT`,
`SIGNUP_RATE_LIMIT_WINDOW_SECONDS`, and `MAX_ACCOUNTS_PER_USER`. Signup fails
closed when Redis is unavailable. Audit reservation settings are
`AUDIT_RESERVATIONS_ENABLED` (default false), `AUDIT_MAX_PAGES_PER_RUN`,
`AUDIT_MAX_CONCURRENT_PER_ACCOUNT`, `AUDIT_MAX_CONCURRENT_GLOBAL`, and
`AUDIT_RESERVATION_TTL_SECONDS`.
Enabling reservations does not enable crawling or start audit jobs.

Salla demo settings are passed **only to the backend** via Compose and
disabled by default. Keep `SALLA_DEMO_ENABLED`, `SALLA_DEMO_LINK_ENABLED`,
`SALLA_DEMO_PRODUCT_SYNC_ENABLED` and `SALLA_DEMO_EGRESS_VERIFIED` false
on public deployments. Use a separate staging app and exact demo account,
merchant and app identifiers; supply secrets only via Coolify's environment
secret configuration. The egress verification flag is only an operator
declaration and does not enforce firewall rules. Complete the staging
network, proxy, SDK, lifecycle and credential-management gates in
[SALLA-INTEGRATION.md](SALLA-INTEGRATION.md) before any demo activation.
Use `docker compose --env-file .env.example config --quiet` for
example-only validation; do not print resolved production configuration.

The backend waits for PostgreSQL and Redis health checks, applies Alembic
migrations, creates the initial administrator/Free plan if absent, and then
serves HTTP. The worker starts after the backend health check. Backend,
PostgreSQL, and Redis have health checks. **Starting the backend applies
migrations automatically.** Do not point Coolify at a production database or
start the service until the target is verified, an authorized operator has
approved the migration, and a tested backup/restore and rollback plan is ready.
Use a separate disposable staging database to validate candidate migrations;
never use a developer or production volume for this check.

Persistent named volumes hold PostgreSQL data, Redis AOF data, and (in the
optional deployment overlay) no external state. Back up PostgreSQL regularly
and test restore procedures. Redis is a job broker/result store; do not treat
it as the source of truth for merchant data.

## Local development

Copy `.env.example` to `.env`, replace all placeholders, and run:

```sh
docker compose up --build -d
docker compose logs -f backend worker
```

The default local override publishes the web app on port 8000, binds PostgreSQL
only to `127.0.0.1:5432`, and exposes Mailpit only on loopback. Redis has no
published port. For production compose invocations, explicitly select
`-f compose.yml -f compose.deploy.yml` so local development overrides are not
loaded.

## Reverse proxy and operations

The app expects HTTPS termination upstream; it does not provision certificates
or depend on Traefik. Trust forwarding headers only from the actual proxy and
ensure clients cannot spoof their source address, since signup limiting uses
the ASGI client address. Limit request body size and rate at the proxy, and
set a restart policy through the deployment overlay.
Monitor container health, PostgreSQL disk/volume usage, Redis memory, worker
logs, and admin error/job records.

The development branch includes opt-in technical audit work and restricted
Salla demo functionality. Keep all audit and provider activation flags disabled
until their separate staging and release checks pass.

Keep all of the following false or empty for the read-only pilot until their
individual staging gates have passed: `AUDIT_RESERVATIONS_ENABLED`,
`AUDIT_CRAWLING_ENABLED`, `AUDIT_DISPATCH_ENABLED`, `SALLA_DEMO_ENABLED`,
`SALLA_DEMO_LINK_ENABLED`, `SALLA_DEMO_PRODUCT_SYNC_ENABLED`,
`SALLA_DEMO_MULTI_PAGE_ENABLED`, `SALLA_DEMO_AI_DRAFT_ENABLED`,
`SALLA_DEMO_AI_EGRESS_VERIFIED`, and `SALLA_DEMO_EGRESS_VERIFIED`.
Salla configuration names are `SALLA_DEMO_ACCOUNT_ID`,
`SALLA_DEMO_APP_ID`, `SALLA_DEMO_MERCHANT_ID`, `SALLA_WEBHOOK_SECRET`,
`SALLA_VAULT_KEYS`, and `SALLA_VAULT_ACTIVE_KEY_ID`; `GROQ_API_KEY` is only
for the separate AI-copy experiment. Do not configure production values in
this guide or enable the flags for `duaijoud.com` without the store owner's
explicit staging consent. Live Google Search Console and PageSpeed integrations
are not implemented; no Google credentials or provider flags are available.

The deployment overlay does not itself configure Coolify ingress, egress
firewall rules, backups, restore automation, or monitoring. Configure and
verify those independently in the staging project. Keep the database and Redis
private, restrict backend outbound access to approved destinations, disable
credential-bearing request/header capture in proxy and error-monitoring logs,
and rehearse backup restoration into a disposable database before launch.
