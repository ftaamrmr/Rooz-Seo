# Roadmap

## Phase 1 — SaaS foundation (implemented on development branches)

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
  Admin-approved exact domains, bounded reservations, a pinned crawler and
  opt-in background audit execution are implemented on the development branch.
  All audit flags remain off by default until release gates are met.
- Define auditable page/site scope, crawl budgets, retention, queue retry rules,
  and result schemas.
- Implement safe URL resolution, DNS/IP pinning, redirect validation, and
  resource limits before enabling a crawler.
- Add deterministic technical checks and job progress/result persistence.
- Merchant audit workspace: tenant-scoped capability checks, audit history,
  persisted findings, partial and empty states, Arabic/English deterministic
  recommendations. The merchant navigation only exposes usable sections,
  with an audit action, optional advanced request limits, and priority fixes
  shown before technical evidence. Verify full CI before release.

## Phase 3 — Store and analytics integrations

- Follow Salla Easy Mode for public marketplace apps. Offline signature and
  lifecycle parsing, encrypted pending storage and revocation tombstones are
  implemented. Fixed-host Salla identity verification is implemented with
  mocked transport tests. A disabled-by-default single-merchant signed
  demo ingress, owner-checked link endpoint, hard-deadline fixed provider
  transport and read-only product sync/report are implemented (one page by
  default; optional bounded inspection of up to three pages/60 products).
  All demo flags are disabled. Real SDK bootstrap, production ingress,
  deployment egress isolation, full catalog/plan quotas, key rotation,
  refresh and live demo-store tests are release gates in [SALLA-INTEGRATION.md](SALLA-INTEGRATION.md).
- Browser-only Search Console Queries CSV import provides measured
  query-level opportunities, local analysis and a repair-plan download
  without OAuth or backend uploads. See [SEARCH-OPPORTUNITIES.md](SEARCH-OPPORTUNITIES.md).
  Live read-only Google Search Console, GA4 and PageSpeed integrations remain
  future work, with explicit consent, token encryption and revocation.
- Keep all providers replaceable through the integration interfaces.

## Phase 4 — Findings and GEO

- The technical audit workspace includes deterministic page-level advice.
  A gated bounded Salla product report is implemented and tested with
  synthetic provider responses. Verify with a real demo store, then extend
  coverage, richer reports and GEO-specific evidence.
- Daily action plans are derived from a selected completed technical report or
  the saved authorized Salla product sample. Select up to three distinct
  pages/products with at most three recorded checks per target, ordered by
  priority. Checkboxes are temporary review marks, not verified fixes,
  persisted tasks, notifications or a daily scheduler.
- Inline JSON-LD syntax checks use already-fetched HTTP 200 HTML, at most
  eight inline blocks, 64 Ki characters per block, and a nesting limit of 64. Record invalid syntax
  and unchecked blocks separately. Never execute scripts, fetch external
  sources/contexts, or retain raw JSON-LD. This is not a schema validator,
  rich-results test, factual content check or AI-visibility metric.
- Restricted opt-in AI product-copy drafts use the named product in the
  authorized demo snapshot and merchant-confirmed facts, with explicit consent,
  durable trial quotas, a fixed-host provider and editable copy-only output.
  Verify provider behavior and operational/data-handling gates before
  activation; no AI keyword-ranking or factual verification claims.
- GEO readiness reviews reuse existing HTTP 200 HTML evidence (indexing and
  snippet meta controls, data-nosnippet elements, missing titles/descriptions/
  headings, canonical issues and literal JSON-LD Product name/description
  review hints). No additional provider requests, artificial visibility score,
  robots.txt/header evaluation or LLM citation measurement. See
  [GEO-READINESS.md](GEO-READINESS.md).
- Local competitor page benchmark compares imported Lighthouse navigation
  reports, exposes measured lab performance/SEO values and recorded technical
  review opportunities without fetching competitor pages or using paid APIs.
  See [COMPETITOR-BENCHMARK.md](COMPETITOR-BENCHMARK.md). Live competitor/keyword
  research and PageSpeed automation remain separate future integrations.
- Do not present model-generated content as verified metrics.

## Phase 5 — Commercial operations

See [COMMERCIAL-RELEASE.md](COMMERCIAL-RELEASE.md) for the staging and
marketplace acceptance gates.

- Manual pilot plan creation, account assignment and tenant-scoped usage
  visibility are implemented; see [PLAN-ENTITLEMENTS.md](PLAN-ENTITLEMENTS.md).
  Signed demo subscription observations are available to platform admins for
  manual review, without changing entitlements. Marketplace billing, expiration,
  subscription reconciliation, refunds and cancellation remain release gates.
- Add member invites, notification delivery, retention/export/deletion
  workflows, and operational dashboards.
