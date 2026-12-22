# Rooz SEO

Rooz SEO is an Arabic-first SaaS foundation for SEO and generative-engine
optimization (GEO) workflows for Saudi e-commerce merchants. Phase 1 provides
secure merchant accounts, tenant-owned Salla store records, onboarding, and
administrative operations. It does **not** crawl stores or present fabricated
audit scores.

## Phase 1 capabilities

- FastAPI, SQLModel, PostgreSQL, Alembic, React, TypeScript, Tailwind CSS, and
  the existing shadcn/ui components.
- Tenant accounts, owner/member memberships, multiple stores per account,
  tenant-scoped store and audit-log access, and an initial Free plan limit.
- Arabic/English UI, RTL/LTR layout, responsive navigation, and light/dark mode.
- A protected platform-admin area for users, stores, plans, worker jobs,
  application errors, and audit records.
- Redis/Celery worker configuration and notification/job persistence foundations.
- Docker Compose deployment with persistent PostgreSQL/Redis volumes and no
  public database or Redis ports.

See [docs/PHASE-1-REPORT.md](docs/PHASE-1-REPORT.md) for what is implemented and
what remains out of scope.

For a beginner-friendly Arabic local setup and restricted staging checklist,
see [docs/SETUP-AR.md](docs/SETUP-AR.md).

## Local development

Requirements: Docker Compose, Python 3.14+, `uv`, and Node.js. The Docker-based
workflow builds the frontend and backend together.

1. Copy `.env.example` to `.env`.
2. Replace all placeholder secrets with unique values. Use URL-safe random
   values for `SECRET_KEY`, `POSTGRES_PASSWORD`, and
   `FIRST_SUPERUSER_PASSWORD`; keep the database URL password aligned with
   `POSTGRES_PASSWORD`.
3. Start the stack with `docker compose up --build -d`.
4. Open `http://localhost:8000`. PostgreSQL is bound to loopback for local
   development; Redis has no published port.
5. View logs with `docker compose logs -f backend worker`.

The backend runs Alembic migrations and idempotent initial-data setup before
serving traffic. The initial administrator is created from the
`FIRST_SUPERUSER` settings. Never use example credentials outside isolated
development.

For backend tests and checks, use the commands in
[backend/README.md](backend/README.md). Frontend scripts are listed in
[frontend/README.md](frontend/README.md).

## Production

Configure the required environment variables and deploy with Coolify using
`compose.yml` and `compose.deploy.yml`. Route the public HTTPS domain to the
backend container on port 8000 through Coolify's proxy. The Compose files do not
publish PostgreSQL or Redis ports. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)
for Hostinger VPS, Coolify, backups, and environment guidance.

## Project documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Security](docs/SECURITY.md)
- [Roadmap](docs/ROADMAP.md)
- [Deployment](docs/DEPLOYMENT.md)
- [Phase 1 report](docs/PHASE-1-REPORT.md)
- [Agent guidance](AGENTS.md)

## License

This project remains licensed under the MIT License. The original copyright
notice is preserved in [LICENSE](LICENSE).
