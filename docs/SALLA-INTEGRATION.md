# Salla integration: release design and verification gates

Rooz SEO targets Salla's public app ecosystem and read-only product SEO first.
This document describes unimplemented steps as well as the verified foundation.
A single-merchant demo webhook is implemented but disabled by default. Do not enable
it or advertise a connected Salla store before the demo gates below are met.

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
credentials only. Unknown event types fail closed; subscription observations require a separate
explicit demo-only parser option. This module makes no network calls and is not an HTTP endpoint.

Signature verification authenticates message contents, not freshness or
entitlement; it is insufficient by itself to install or connect a store.

`salla_vault.py` uses the locked cryptography library's AES-256-GCM
implementation, a fresh random nonce per encryption and associated data
binding each envelope to its merchant and key version. A keyring permits
reading old keys and re-encrypting under the active key. Keep the keyring in
a deployment secret manager, never in the database or general login secret.
The restricted demo ingress reads its keyring from deployment settings. No
keys are supplied in repository files.

`salla_installations.py` and migration `c5d7a9e1f203` prepare a provider-only
pending table, with database constraints requiring encrypted credentials for
pending state and no credentials for revoked state. Only a new merchant may
enter pending state. A signed uninstallation atomically wipes ciphertext
and leaves a revocation tombstone, including when delivered before
authorization. Duplicate or different authorization events cannot overwrite
pending credentials or revive a revoked merchant. This deliberately fails
closed: verified reauthorization, freshness/reconciliation, expiration cleanup, database-backed key rotation and live verification are
still required. Pending is not connected and grants no merchant or plan access.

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
and uses socket timeouts and an outer read-loop deadline. The gated demo
endpoints now use a separate child process with a 12-second
hard timeout for each fixed request, including DNS and headers. Tokens pass
only through stdin; no credentials are placed in arguments or the child
environment. The process is terminated and reaped on timeout, and child
errors/output are not logged. Deployment egress isolation, refresh and
reconciliation remain required. Tests substitute the transport, DNS and
sockets; a malformed-input child process test makes no network request.

## Restricted demo ingress and local link foundation

The hidden callback `POST /api/v1/salla/demo/webhook` accepts only JSON,
uncompressed bodies of at most 64 KiB with a 5-second body deadline. It
requires exactly one strategy and signature header and verifies the raw-body
signature before enforcing the configured demo merchant allowlist. It returns
204 only after durable staging; duplicate signed authorizations cannot
replace credentials or revive revocations. It stores no raw body. It performs
no outbound requests, approves no crawling and grants no plan or account.
Unknown events fail closed. The demo endpoint is disabled by default (404).
See the [subscription observation boundary](#demo-subscription-observation) below.

The following settings are secrets or deployment-only identifiers; configure
them only through the staging/deployment secret manager. Do not add real
values to Git:

- `SALLA_DEMO_ENABLED` (default false)
- `SALLA_DEMO_MERCHANT_ID` (one verified demo store)
- `SALLA_WEBHOOK_SECRET` (a separate secret, minimum 16 UTF-8 bytes)
- `SALLA_VAULT_KEYS` (JSON keyring: key IDs mapped to base64url-encoded 32-byte keys)
- `SALLA_VAULT_ACTIVE_KEY_ID` (keyring entry)

Compose now passes the demo settings only to the backend; defaults remain
disabled and no live provider requests were made. Before enabling demo
ingress, configure the actual settings in the staging backend,
configure TLS, proxy ingress size/time/rate limits and disable sensitive
request/header capture in proxy logs, tracing and Sentry. Verify the actual
registered Salla event signature strategy and delivery behavior. Public
multi-merchant ingress remains a separate release gate.

Migration `d6e8b1c4f205` adds unique merchant/store associations and a persisted
per-merchant link-attempt cooldown. `salla_links.py` checks local active
owner membership and exact store domain, reserves a 60-second cooldown,
commits before provider I/O, then locks and rechecks all mutable context,
credentials, merchant/domain proof, and expiry in a second transaction.
Attempts expire after 60 seconds. A link neither approves crawling nor
grants a subscription. A revoked installation keeps the historical link
but cannot be used for new linking. The service is tested with synthetic
identity proofs and is wired to the
restricted demo endpoint below. No real connection is enabled by default.

`salla_products.py` analyzes one supplied full product-list response offline.
It checks explicit missing descriptions, SEO titles, SEO descriptions and
image alt text, and duplicate SEO titles within the supplied page only.
Omitted fields are reported as incomplete evidence. It accepts at most 50
products and 2 MiB per page, ignores pagination URLs, returns product IDs,
optional normalized product names and deterministic
evidence only. The parser makes no external calls on its own; the gated
sync service below obtains a single page from the fixed product endpoint.
No merchant-facing score or catalog-wide duplicate claim is produced.

## Restricted authenticated demo link and product report

Additional settings (all flags default false, no values supplied in Git):

- `SALLA_DEMO_LINK_ENABLED` — gated local linking endpoint.
- `SALLA_DEMO_PRODUCT_SYNC_ENABLED` — gated product sync/report.
- `SALLA_DEMO_MULTI_PAGE_ENABLED` — optional expansion to at most three
  numbered pages (60 products), still disabled by default and subject to all
  of the same single-merchant restrictions.
- `SALLA_DEMO_EGRESS_VERIFIED` — operator declaration, **not a firewall
  test**. Never enable until staging egress controls are actually tested.
- `SALLA_DEMO_ACCOUNT_ID` — exact pre-approved local demo account UUID.
- `SALLA_DEMO_APP_ID` — registered Salla app identifier.

All these settings are separate from crawler flags and subscription plans.
The following hidden endpoints also require the existing local bearer
session, active owner membership, the exact configured demo account and
merchant, and a matching current store. Other accounts cannot activate the
feature. No request accepts a merchant identifier or arbitrary provider
URL.

- `POST /api/v1/salla/demo/accounts/{account_id}/stores/{store_id}/link`:
  JSON body containing only `embedded_token`, obtained from the real Salla
  embedded SDK during an approved demo session. The token is manually
  parsed with bounded size and duplicate-field rejection; no validation
  response echoes it. The server introspects it, verifies user-info and the
  exact store domain, then durably links the merchant. No local session,
  crawl approval or plan is granted.
- `POST .../products/sync`: rechecks current linked merchant, token and
  domain against user-info, then reads page 1 of
  `GET https://api.salla.dev/admin/v2/products?page=1&per_page=20` with
  `products.read`. No query URL or pagination links come from the provider
  or client. With the expansion flag, numbered pages 2 and 3 may also
  be read (20 products per request, stop at end of reported pagination).
  Duplicate IDs, changing reported totals, incorrect page sizes or partial
  pages abort the attempt; no partial result replaces the previous success.
  Duplicate SEO titles are checked across the inspected sample, not beyond it.
  Each request has a 12-second hard deadline; identity plus at most three
  page requests are subject to the existing 60-second attempt lease.
  A committed pre-I/O
  cooldown of 120 seconds and five attempts per UTC day apply per
  configured demo merchant (including failures; surviving local store
  deletion/relink). Credentials are rechecked between requests and at
  persistence. Revocation during I/O may not cancel an already in-flight
  provider request, but blocks publishing the result.
- `GET .../products`: returns last-attempt and last-success timestamps plus
  the latest successful reduced evidence, or an honest empty report.
  Rechecks current local owner, domain and unexpired installation; no
  report access after revocation or expiry.

Migration `e7a1c2d4b609` adds merchant-scoped quota counters and a latest
snapshot keyed to the unique store link. Only reduced names/IDs, issue
codes/counts, sampled and provider-reported counts and timestamps are
retained. Product IDs are JSON strings to avoid JavaScript precision loss.
Failed attempts preserve previous successful evidence and timestamps;
signed uninstall deletes the snapshot in the same transaction as
credential revocation. No raw provider responses, orders, customer
records, prices, costs or raw SEO titles are persisted. When all reported
pages are read, coverage describes only the provider-reported pages in
that run; the catalog may change between requests and individual fields
may still be unavailable. The demo grants no paid entitlement.

The audit workspace displays a bilingual product panel only after an
authorized report request succeeds. It is hidden when disabled, unlinked
or authorization fails. The product action must be explicitly clicked;
there is no automatic or scheduled sync. A previously successful result
is visibly marked when a later attempt fails. The UI and CSV identify
first-page or multi-page coverage; the UI shows the pages read and reported
product count. It does not infer catalog-wide completeness. The real Salla embedded SDK bootstrap,
frame/CSP policy for approved origins, token refresh, commercial quota
entitlements, lifecycle reconciliation and provider demo acceptance tests
are still required. Do not enable in a public or real merchant deployment.

## Implementation gates (in order)

1. **Foundation implemented:** server-side authenticated encryption,
   key versioning, merchant-bound ciphertext, unique pending merchant records
   and revocation tombstones. Wire keys only from the deployment secret
   manager; finish a transactional rotation operation and verify the
   migration in CI. Never store raw bodies or raw tokens.
2. **Demo ingress implemented, disabled:** verify production ingress limits, event
   deduplication and durable replay/order handling. Acknowledge only after
   secure durable processing. Do not regain authorization from a stale
   event following revocation. Never serialize credential-bearing objects with a generic serializer.
   Keep sensitive headers and contents out
   of proxy, application, tracing and error logs.
3. **Identity adapter and hard process deadline wired to restricted demo:** confirm merchant identity
   with fixed HTTPS destinations, connection-time IP validation and TLS
   verification without redirects or ambient proxies. Configure deployment
   egress isolation and validate the hard worker deadline; verify against a
   demo installation. Do not use a provider-returned URL for credential-bearing
   requests. Token refresh must serialize per installation, handle rotation
   atomically and fail closed on revocation.
4. **Restricted demo link endpoint implemented, disabled:** link the verified
   merchant to at most one Rooz account/store. Require
   both the verified Salla identity and authorization to link on the Rooz
   account. Do not infer ownership from a typed domain, a Salla user ID,
   or the presence of an active token alone. Recheck approved store
   domains and tenant rights before starting any audit.
5. **First-page demo sync and report implemented, disabled:** extend to
   commercial read-only, quota-limited product/category import with explicit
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

### Optional AI product-copy pilot

The linked demo store's owner can request an Arabic or English SEO title,
meta description and product description for a named product in the latest
persisted product sample. The merchant supplies confirmed product facts and
explicitly consents to sending those facts and the product name to Groq.
This is an editable, copy-only draft; Rooz SEO never publishes it to Salla.
AI can invent or misinterpret facts, so the merchant must verify every claim.

- Both `SALLA_DEMO_AI_DRAFT_ENABLED` and
  `SALLA_DEMO_AI_EGRESS_VERIFIED` default to false; the existing restricted demo
  account/merchant/link/product gates still apply.
- Set `GROQ_API_KEY` only in the backend's secret environment in a restricted
  staging deployment. Do not send credentials, customer data or private facts.
- Before activating the separate AI gate, verify outbound allowlisting for
  `api.groq.com:443`, DNS/TLS pinning, direct connectivity and provider data
  handling/retention and cost limits; review the notice with the merchant.
  The operator gate does not itself configure a firewall.
- The fixed model is `openai/gpt-oss-20b`. Requests are time-, size- and
  token-bounded, without redirects, arbitrary endpoints, retries or tools.
- Five attempts per UTC day with a 60-second cooldown are reserved durably under
  the merchant installation lock, including failed calls. Authorization and
  the snapshot are rechecked before and after I/O; no draft is persisted.
- This is still a single-merchant pilot, not a general paid plan or a verified
  live provider integration. Confirm real provider compatibility, consent,
  quota behavior under contention and security checks before public launch.


## Demo subscription observation

The same signed and allowlisted demo ingress accepts the four recurring
plan subscription events (started, renewed, canceled and expired) from
[Salla App Events](https://docs.salla.dev/partner-apis/app-events). Only
demo/development stores, a single plan item, a positive subscription ID,
and valid UTC period dates are accepted. Live stores, addons, trials and
one-time purchases are not supported by this observation flow.

Migration `f1a4c7e8029d` records at most one observation per allowed merchant.
The signed provider timestamp string is compared lexically only because
its timezone/freshness contract is not established; it is never used to
grant an entitlement. Exact reduced duplicates are no-ops, older strings
do not overwrite the record, and conflicting equal-time events mark a
sticky review flag. This is intentionally not an event ledger, payment
confirmation, chronological proof, or authoritative subscription status.

Only reduced identifiers, event type, timestamp, period, demo store type
and a digest of these fields are retained. Prices, coupon information,
credentials, and raw payloads are not stored. The platform-admin page
shows the observation separately from manual entitlement controls;
the merchant cannot read it or activate a plan through it. No local
account/installation is created, no paid access is granted or revoked,
and existing ownership/crawl controls are unchanged.

Before public billing, verify real delivery shapes, app/plan identity
mapping, authoritative subscription reconciliation, replay/order guarantees,
expiration/cancellation semantics, retention, and staged lifecycle tests.
