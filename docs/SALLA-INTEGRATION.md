# Salla integration: release design and verification gates

Rooz SEO targets Salla's public app ecosystem and read-only product SEO first.
This document describes unimplemented steps as well as the verified foundation.
Do not expose a webhook or advertise a connected Salla store yet.

## Official contract

- Public marketplace apps: use Easy Mode (not the manual OAuth flow used for
  development). See [Salla authentication](https://docs.salla.dev/421118m0).
- [App events](https://docs.salla.dev/partner-apis/app-events): an authorization
  event provides a merchant identifier, expiration, scope and access/refresh
  credentials. Uninstallation is a separate lifecycle event.
- [Webhook security](https://docs.salla.dev/webhooks): verify the signature
  strategy and HMAC-SHA256 on exact, unmodified request bytes with the
  configured webhook secret.
- [Embedded SDK authentication](https://docs.salla.dev/embedded-sdk/authentication):
  a short-lived session token must be introspected server-side using the
  registered app identifier. Do not believe merchant IDs supplied by the UI.
- [User information](https://docs.salla.dev/merchants/user-info) distinguishes
  the authorizing user from the merchant; the user is not necessarily the owner.
- [Product list](https://docs.salla.dev/product/list-product) and
  [category list](https://docs.salla.dev/categories/list) document the
  read-only scopes. Start with products.read and offline_access; add
  categories.read only when necessary. Check optional settings permissions
  against the actual registered app.

No orders, customers, payment information or write permissions are needed for
the initial product SEO feature.

## Implemented offline boundary and pending credential storage

`backend/app/services/salla_events.py` checks signatures, bounded payload size,
duplicate fields, strict merchant identifiers, token type, expiration and a
deliberately narrow scope policy. It returns typed authorization/uninstallation
events; messages and representations redact token values. Tests use dummy
credentials only. Unknown event types (including subscription events) fail
closed. This module makes no network calls and is not an HTTP endpoint.

Signature verification authenticates message contents, not freshness or
entitlement; it is insufficient by itself to install or connect a store.

`salla_vault.py` uses the locked cryptography library's AES-256-GCM
implementation, a fresh random nonce per encryption and associated data
binding each envelope to its merchant and key version. A keyring permits
reading old keys and re-encrypting under the active key. Keep the keyring in
a deployment secret manager, never in the database or general login secret.
The integration has no environment-wired credential entry point yet; keyring
configuration must be deliberately wired when the authenticated ingress is
implemented.

`salla_installations.py` and migration `c5d7a9e1f203` prepare a provider-only
pending table, with database constraints requiring encrypted credentials for
pending state and no credentials for revoked state. Only a new merchant may
enter pending state. A signed uninstallation atomically wipes ciphertext
and leaves a revocation tombstone, including when delivered before
authorization. Duplicate or different authorization events cannot overwrite
pending credentials or revive a revoked merchant. This deliberately fails
closed: verified reauthorization, freshness/reconciliation, expiration
cleanup, database-backed key rotation, linking and live ingress are still
required. Pending is not connected and grants no merchant or plan access.

The identity adapter `salla_identity.py` implements the two documented
identity requests (embedded-token introspection with the registered app ID,
and merchant user-info with the installation access token). It checks the
same merchant ID from both responses, active merchant status, unexpired
session/access tokens, and exact normalized store domain. Unneeded personal
fields are discarded. The result is only a candidate for subsequent local
owner authorization; it does not establish membership, grant a plan, approve
crawling, or prove that the authorizing Salla team member is the owner.

The provided transport has two fixed HTTPS hosts/paths, no redirects or
ambient proxies, validates every DNS answer, pins the numeric destination
while retaining the TLS hostname, rejects compressed/oversized responses,
and uses socket timeouts and an outer read-loop deadline. Actual outbound
identity requests are not invoked by any route or job. Deployment egress
isolation, a hard worker deadline including DNS/headers, refresh,
reconciliation, and an atomic local link with current session expiry
and tenant ownership checks remain required. All identity tests substitute
the transport, DNS and sockets rather than calling Salla.

Never use this staging module for a public webhook before the remaining
ingress, identity, replay reconciliation, egress and retention controls
are verified. No live Salla request is made by these services.

## Implementation gates (in order)

1. **Foundation implemented:** server-side authenticated encryption,
   key versioning, merchant-bound ciphertext, unique pending merchant records
   and revocation tombstones. Wire keys only from the deployment secret
   manager; finish a transactional rotation operation and verify the
   migration in CI. Never store raw bodies or raw tokens.
2. Implement bounded ingress, request-signature verification, event
   deduplication and durable replay/order handling. Acknowledge only after
   secure durable processing. Do not regain authorization from a stale
   event following revocation. Never serialize credential-bearing objects with a generic serializer.
   Keep sensitive headers and contents out
   of proxy, application, tracing and error logs.
3. **Identity adapter implemented, not wired:** confirm merchant identity
   with fixed HTTPS destinations, connection-time IP validation and TLS
   verification without redirects or ambient proxies. Configure deployment
   egress isolation and hard request/worker deadlines; verify against a
   demo installation. Do not use a provider-returned URL for credential-bearing
   requests. Token refresh must serialize per installation, handle rotation
   atomically and fail closed on revocation.
4. Link the verified merchant to at most one Rooz account/store. Require
   both the verified Salla identity and authorization to link on the Rooz
   account. Do not infer ownership from a typed domain, a Salla user ID,
   or the presence of an active token alone. Recheck approved store
   domains and tenant rights before starting any audit.
5. Implement read-only, quota-limited product/category import with explicit
   merchant consent, a manual sync and bounded pagination/retries. Scope
   all data by account, store, and verified merchant. Show the last
   successful sync and actual results, never fabricated data.
6. Handle uninstall/revocation immediately: stop future sync, invalidate or
   delete credentials, block integration access and apply a documented
   retention/deletion policy. Verify subscription lifecycle semantics and
   reconcile entitlements separately; do not grant plans from unverified
   event data or from merchant-supplied plan names.
7. In a **Salla demo store**, verify install, reauthorization, refresh,
   uninstall, duplicate/out-of-order events, cross-account linking,
   read-only API behavior, real quotas and errors. Keep public signup and
   automated crawling disabled until separate release controls pass.

## Manual partner and deployment prerequisites

A Salla Partners app draft with a demo store, the exact registered app ID,
webhook configuration and public HTTPS endpoint will be required. Keep
credentials in Coolify environment secrets rather than Git, chat, screenshots,
or example files. Set privacy policy, support contact and merchant data
deletion process before requesting review. Do not claim marketplace approval
until Salla actually grants it.

Production readiness also requires a disposable staging deployment to validate
migrations, backup/restore, HTTPS, isolated database/Redis, resource limits,
worker recovery, monitoring, and real end-to-end provider authorization.
