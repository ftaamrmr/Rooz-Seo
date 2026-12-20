# Roadmap

## Phase 1 — SaaS foundation (this release)

- Tenant accounts, owner/member membership model, Salla store onboarding, and
  tenant isolation.
- Free-plan feature limits, audit/job/error/notification data models, admin
  visibility, Docker/Redis/Celery foundations, Arabic-first UI, and security
  guardrails.
- No billing, crawling, SEO scoring, external integrations, or generated
  recommendations.

## Phase 2 — Audit pipeline

- Before public launch, add abuse monitoring and verify store ownership through
  a supported challenge or official platform authorization for self-service.
  Admin-approved exact domains and bounded, disabled-by-default reservations
  are available, but no audit execution or crawling exists.
- Define auditable page/site scope, crawl budgets, retention, queue retry rules,
  and result schemas.
- Implement safe URL resolution, DNS/IP pinning, redirect validation, and
  resource limits before enabling a crawler.
- Add deterministic technical checks and job progress/result persistence.
- Add merchant-visible loading, partial-failure, and empty states.

## Phase 3 — Store and analytics integrations

- Implement Salla OAuth and merchant API only after confirming current official
  documentation and requested scopes.
- Add optional Google Search Console, GA4, and PageSpeed integrations with
  explicit user consent, token encryption, and revocation.
- Keep all providers replaceable through the integration interfaces.

## Phase 4 — Findings and GEO

- Add product/page-level findings, evidence-backed recommendations, and
  Arabic/English reports.
- Introduce AI provider adapters only after deterministic evidence pipelines,
  data-minimization rules, and prompt/output safety controls are defined.
- Do not present model-generated content as verified metrics.

## Phase 5 — Commercial operations

- Add subscriptions, billing provider, metering, cancellation, and plan
  entitlements after product limits and local compliance requirements are
  confirmed.
- Add member invites, notification delivery, retention/export/deletion
  workflows, and operational dashboards.
