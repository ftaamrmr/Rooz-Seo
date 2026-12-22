# Rooz SEO — commercial release gates

Status: development candidate, not yet approved for public sale. Do not
enable provider/crawl flags in production merely because CI passes.

## 1. Register the app and prepare restricted staging

- In [Salla Partners](https://partners.salla.com/), create the Rooz SEO app
  and a separate development/demo store. Use Easy Mode for the marketplace
  authorization contract; see [Salla authorization](https://docs.salla.dev/421118m0).
- Choose only the necessary read-only scopes (products.read, offline_access;
  additional scopes only if the verified app needs them).
- Deploy the candidate on a separate Coolify staging project and database
  with HTTPS and private Redis/PostgreSQL. Verify proxy request/body/rate
  limits, egress isolation, backups and a restore into a disposable database.
- Keep real secrets in Coolify secret configuration, not Git, chats, logs,
  screenshots or public issue reports.
- Configure the actual app ID, demo store merchant ID, dedicated webhook
  secret, separate encrypted credential vault keyring and known local demo
  account following [SALLA-INTEGRATION.md](SALLA-INTEGRATION.md). The documented
  demo callback is /api/v1/salla/demo/webhook. Do not direct live subscriptions
  there; the demo accepts only the restricted event contract.

## 2. Verify lifecycle and merchant usability on staging

Record actual pass/fail evidence, not synthetic success:

- Install app on demo store; verify signed authorize event, encrypted
  credential staging, duplicate/out-of-order delivery and signature failures.
- Complete embedded SDK authentication and local linking without trusting
  browser-supplied merchant identity. Link proof must match the current
  store and approved local owner.
- Read sample products, view actual findings, export recommended fixes,
  try failures and retry limits. Check Arabic/English and mobile view.
- Verify an approved store's bounded technical audit and report, cancellation,
  retry/exhaustion and account isolation with two independent test accounts.
- Exercise demo subscription events; verify observation only, then verify
  authoritative marketplace plan mapping and reconciliation before enabling
  any paid entitlement. Demonstrate start/renew/end/cancellation, expiry
  without a timely webhook, and rejection of stale or conflicting events.
- Uninstall; verify credential/snapshot deletion, denied access, reinstallation
  and refresh behavior. Do not publish until reauthorization and session
  lifecycle are supported and tested.

## 3. Prepare public listing and data handling

The [Salla publishing playbook](https://docs.salla.dev/playbook/launch-grow/publish-app)
requires accurate listing assets, privacy/data-handling documentation, and
end-to-end QA. Prepare actual screenshots after staging is tested, a branded
icon/banner, clear merchant-facing setup guidance and support contact.
Use real operator identity, retention/deletion rules, authorized providers
and the applicable terms when preparing policy documents; templates and
synthetic screenshots do not satisfy final verification.

## 4. Release decision

- All candidate CI checks green on the exact release commit; review and
  merge the dependency PR chain in order (do not bypass required reviews).
- Production migration/rollback and backup recovery rehearsed on staging.
- Public multi-merchant onboarding, billing, expiration/reconciliation,
  installation lifecycle and measured third-party integrations verified.
- Confirm pricing, billing terms, support coverage, incident response
  and deletion requests before taking paid customers.
- Submit to Salla only after technical and merchant-facing gates pass.
  Acceptance is determined by Salla, not CI or this checklist.

A gated demo, manual plan assignment, imported search/performance reports,
or a signed subscription observation is not a live marketplace integration.
