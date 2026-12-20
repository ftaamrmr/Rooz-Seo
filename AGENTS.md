# Rooz SEO contributor guidance

## Product boundary

This repository is the Phase 1 foundation. Do not claim that audits, crawling,
SEO recommendations, GEO analysis, or external provider integrations are
available unless implemented and verified. Keep unavailable navigation
explicitly marked and do not display mock scores or reports.

## Architecture

- `backend/app/models.py`: SQLModel entities and request/response types.
- `backend/app/api/routes/accounts.py`: tenant-scoped account and store APIs.
- `backend/app/api/routes/platform_admin.py`: platform-administrator APIs.
- `backend/app/core/celery_app.py`: Celery setup and persisted job status.
- `backend/app/security/ssrf.py`: URL and resolved-IP guard primitives for
  future network fetchers. A crawler must validate every DNS answer and every
  redirect at connection time; hostname validation alone is not sufficient.
- `frontend/src/routes`: TanStack Router pages.
- `frontend/src/components/LanguageProvider.tsx`: Arabic/English strings and
  document direction.
- `backend/app/alembic/versions`: committed schema migrations.

## Security requirements

- Use `CurrentUser` for authenticated routes and the platform-superuser
  dependency for platform administration.
- Scope every account-owned query by the authenticated user's
  `AccountMembership`; return not-found for inaccessible tenant IDs.
- Never accept `is_superuser` or tenant ownership from public request bodies.
- Do not add real credentials to tracked files. Use `.env.example` only for
  non-secret placeholders. Rotate any credentials that were previously exposed.
- No crawler or external integration may make network calls until SSRF and
  redirect protections are enforced at the network layer.
- Keep error and audit records free of tokens, passwords, request bodies, and
  customer data.

## Validation

- Backend: `uv run --directory backend ruff check app tests` and
  `uv run --directory backend pytest`.
- Frontend: `npm run build` and `npm run lint` from `frontend/` after restoring
  dependencies with the repository's package manager.
- Migrations: `alembic upgrade head` from `backend/` against a disposable
  PostgreSQL database.
- Compose: `docker compose --env-file .env.example config --quiet` (the
  example-only environment is for configuration validation, not deployment).
- Do not run destructive database or Docker-volume commands against a
  developer's existing data.

Preserve the MIT license and all existing required notices.
