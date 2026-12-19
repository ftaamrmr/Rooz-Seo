# Security

## Authentication and authorization

- Authenticated API routes use the existing JWT bearer dependency and reject
  inactive users.
- Account-owned endpoints resolve membership from the authenticated user and
  requested account. Tenant IDs and ownership are never accepted as trusted
  authorization claims from the browser.
- Account store creation is owner-only and checks the account's plan limit.
- Platform administration uses the existing `is_superuser` dependency on each
  admin route.
- Public registration has a strict request schema that rejects extra fields;
  it cannot assign platform privileges.

## Data isolation and input handling

- Account/store/audit queries are filtered by the current membership.
- Missing membership returns 404; non-owner store creation returns 403.
- SQLModel parameterized expressions are used instead of interpolated SQL.
- Store domains are normalized and reject IP literals, credentials, internal
  hostnames, malformed labels, ports, and URL paths.
- Error records store only the request path and exception class. They do not
  store request bodies, exception messages, tokens, or credentials.

## Browser protections

The API uses a single configured CORS origin, explicit methods/headers,
`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`,
`Permissions-Policy`, and a restrictive Content Security Policy. React escapes
rendered text by default. CSP is defense in depth, not a substitute for safe
rendering.

The current frontend keeps bearer tokens in `localStorage`, inherited from the
template. Requests use the Authorization header rather than cookies, so
traditional cookie-based CSRF does not apply; an XSS issue could still expose a
token. A future auth hardening phase should evaluate HttpOnly cookies and
CSRF-token protections before introducing cookie auth.

## Secrets and deployment

- Tracked `.env` files have been removed. `.env.example` contains placeholders
  only and must be copied and replaced for local or production use.
- Startup rejects short JWT keys, short administrator passwords, and known
  placeholder values outside development.
- Do not commit credentials, provider tokens, database dumps, or production
  URLs containing credentials. Rotate credentials that may have appeared in
  prior repository history.
- Compose does not publish PostgreSQL or Redis ports. Redis and PostgreSQL are
  attached to an internal data network; only the backend is reverse-proxy
  facing.
- Terminate HTTPS at Coolify or a trusted reverse proxy and set `FRONTEND_HOST`
  to the exact public origin.

## SSRF readiness and non-goals

No page crawler, URL fetcher, OAuth flow, or external provider call runs in
Phase 1. The SSRF helpers are prerequisites, not a complete crawler sandbox.
Before adding outbound crawling, enforce public DNS resolution and IP checks
immediately before connection, pin validated addresses, revalidate redirects,
limit ports/schemes/response size/time, and block access to cloud metadata and
private networks at both application and network layers.

## Public-launch abuse controls

Phase 1 intentionally does not limit how many accounts a user can create.
Before public registration, implement account-creation quotas and signup /
onboarding rate limits, abuse monitoring, and an operational review path.
Verify that a merchant controls a submitted store domain (for example through
an official platform authorization or a domain challenge) before enabling
crawling, audits, or integrations. A syntactically valid public hostname alone
does not prove ownership.

## Operational logging

Unhandled server errors are returned as generic 500 responses and recorded
with path and exception type for platform-admin review. Storage failures are
logged by type; no secret values are included in those records.
