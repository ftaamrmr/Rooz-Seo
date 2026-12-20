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

## Startup and health

Optional abuse-control settings are `SIGNUP_RATE_LIMIT`,
`SIGNUP_RATE_LIMIT_WINDOW_SECONDS`, and `MAX_ACCOUNTS_PER_USER`. Signup fails
closed when Redis is unavailable. Audit reservation settings are
`AUDIT_RESERVATIONS_ENABLED` (default false), `AUDIT_MAX_PAGES_PER_RUN`,
`AUDIT_MAX_CONCURRENT_PER_ACCOUNT`, `AUDIT_MAX_CONCURRENT_GLOBAL`, and
`AUDIT_RESERVATION_TTL_SECONDS`.
Enabling reservations does not enable crawling or start audit jobs.

The backend waits for PostgreSQL and Redis health checks, applies Alembic
migrations, creates the initial administrator/Free plan if absent, and then
serves HTTP. The worker starts after the backend health check. Backend,
PostgreSQL, and Redis have health checks.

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

Phase 1 does not perform audits or enqueue SEO work. The worker is infrastructure
only until a later phase registers verified tasks.
