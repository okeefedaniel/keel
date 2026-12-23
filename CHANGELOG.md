# Keel Changelog

Notable changes per release. Newest first. During development, changes are added
as fragments under `changes.d/`; `scripts/release.py cut` collates them into a
new section here and bumps + tags the version. See `changes.d/README.md` and the
"Keel releases" section in `CLAUDE.md`.

## 0.59.0 — 2026-12-22

**Keel as MCP authorization server.**

### Added
- **Keel can act as the authorization server for an MCP resource server** (first consumer: Helm's `/mcp/` connector for Claude). Authorization-server metadata is now also served at the origin root (`/.well-known/oauth-authorization-server`, `/.well-known/openid-configuration`), matching the path-less issuer; the `/oauth/.well-known/…` copies are unchanged. Discovery advertises the `none` token-endpoint auth method for public PKCE clients.
- **`helm.tasks` scope**, granted through a consent screen (`oauth2_provider/authorize.html`, styled with the auth layout).
- **`/oauth/introspect/` returns `sub`** (`KeelIntrospectTokenView`) alongside the RFC 8707 `aud`, so a resource server can resolve the local user the same way the helm-feed inbox does.
- **`manage.py register_mcp_client`** creates (idempotently) the public, consent-showing OAuth client for an MCP host; defaults to Claude's callback URLs.

### Changed
- **`django-oauth-toolkit` floor raised to `>=3.4.2`** (RFC 8707 resource indicators, RFC 8414 metadata). Production already resolves this version.
- **The `plain` PKCE method is no longer accepted or advertised** (`COMPLIANT_BCP_RFC9700_PKCE_METHOD`). Every suite product sends S256 through allauth.

## 0.58.3 — 2026-12-06

**Library-shipped scheduled jobs are only expected on deployments where they have work to do.**

### Fixed
- **Library-shipped scheduled jobs are only expected where they have work to do.** `@scheduled_job` takes an `expected_when` predicate; `sync_scheduled_jobs` skips a job whose predicate is false and removes its stale row when it has no run history. `keel-reconcile-org-product-access` is now expected only on Keel, and `keel-mentions-retry-failed-deliveries` only where Beacon is configured. v0.58.2 synced both onto every product, which would have tripped `cron_expected_but_silent` on Admiralty, Manifest and Purser.

## 0.58.2 — 2026-12-05

**Canary catches a dead scheduler, job sync discovers every scheduled job, and Keel's own site sends a CSP.**

### Fixed
- **Canary now catches a dead scheduler.** New critical flag `cron_expected_but_silent` flips `healthy` to false when a service has an enabled, at-least-daily `ScheduledJob` (declared more than 24h ago) and no `CommandRun` in 24h. `cron_silent_24h` stays advisory. The suite's cron was down 2026-10-21 → 2026-12-05 (expired Railway token) with every canary green.
- **Keel's own site sends a Content-Security-Policy.** `keel_site` never set `KEEL_CSP_POLICY`, so the IdP login and admin console were the only pages in the suite without one.
- **`sync_scheduled_jobs` imports every management command module** before reading the registry, so `@scheduled_job` declarations are discovered without an `AppConfig.ready()` pre-import. Only Helm and Lookout pre-imported; every other product synced zero jobs, wrote no `CommandRun` rows and showed an empty `/scheduling/`.

## 0.58.1 — 2026-09-19

**Shared calendar components in docklabs-v2.css.**

### Added
- **Shared calendar components in `docklabs-v2.css`** — `.cal-head`, `.cal-toolbar`,
  `.cal-surface`, `.cal-ev` and its state modifiers, `.cal-legend`, `.cal-sync`,
  plus the interaction states (`.cal-ghost`, `.cal-conflict`, `.cal-notice`). They
  live in keel rather than a product so the second `keel.calendar` adopter does not
  redraw the event chip.

  The chip carries four dimensions in a ~125px cell: type via left-edge **style**,
  status via left-edge **color**, origin via a trailing **glyph**, ownership via
  **weight**. Color rides a 3px rule instead of filling the chip — a filled chip
  breaks the suite status-dot rule and makes every row shout, so the one that needs
  action stops standing out. Exactly one filled pill is permitted, for exception
  states.

  Includes the overrides that neutralise FullCalendar's own event chrome. Without
  them its default blue fill and white text paint straight over any custom
  `eventContent`, which is not obvious from the DOM and costs a debugging round to
  find.

  Below 767px the month grid is dropped rather than squeezed: seven columns on a
  phone gives roughly 50px per day. The agenda list is the mobile design, with 44px
  touch targets.

## 0.58.0 — 2026-09-05

**Calendar connection and delegation abstracts, hold fields, and the status -> sync_status rename.**

### Added
- **`AbstractCalendarConnection`** — a user's OAuth connection to one calendar
  provider. Access and refresh tokens are `EncryptedTextField` (a refresh token is
  a long-lived read/write key to a real person's calendar and never sits in the
  database as plain text). Carries the delta `sync_token`, a `last_sync_at`
  (attempt) and a separate `last_successful_sync_at` — the staleness canary that
  distinguishes a healthy sync from a green cron running over one that silently
  stopped. One active connection per user per provider.
- **`AbstractCalendarDelegation`** — a standing grant letting one user act on
  another's calendar, at `view_free_busy` / `view_details` / `edit`. This is a
  **security boundary, not sharing UX**: a delegate's write authenticates as the
  GRANTOR using the grantor's own token, so the provider performs no check of its
  own and this row is the only gate. Uniqueness is a **partial** constraint on
  active grants (`revoked_at IS NULL`), not `unique_together`, so revocations stay
  auditable. `view_free_busy` is required to SHAPE the response, not merely gate
  it — returning title, location, attendees or external ids at that level is a
  privacy leak.
- **`AbstractCalendarEvent` gains five fields** so a row can represent a calendar
  hold, not only a synced event: `hold_status` (tentative / confirmed / cancelled),
  `provider_uid` (client-generated idempotency key, so a retry or double-submit
  converges on one provider event instead of two), `external_etag` +
  `external_updated_at` (external-wins comparison), `revision` (bumped per local
  edit and checked on save, rejecting a stale tab rather than silently
  overwriting), and `attendees`.
- **`event_type` now defaults to `'calendar_hold'`** — it was a required registry
  key, which a free-standing hold does not have.

### Changed
- **BREAKING: `AbstractCalendarEvent.status` is renamed to `sync_status`**, and the
  inner `Status` choices class to `SyncStatus`. The field always meant "has this
  reached the provider yet", but sitting beside the new `hold_status` (the domain
  state a human reads) it looked like one concept spelled two ways. Both names are
  now self-describing.

  The rename is deliberate rather than adding an alias: a stale `event.status`
  reference now raises instead of silently comparing a provider-delivery value
  against hold vocabulary. Nothing in keel or any product referenced the inner
  `Status` class, and the only in-tree readers were `keel.calendar.service` and
  Yeoman's admin, both updated.

### Consumer note
- **Products with a concrete `CalendarEvent` need a HAND-WRITTEN migration for this
  release.** `AbstractCalendarEvent` gained five fields, `event_type` gained a
  default, and **`status` was renamed to `sync_status`**. Affected today: **yeoman**
  (`core.CalendarEvent`) and **beacon** (`core.CalendarEvent` — beacon does not use
  the calendar feature but does subclass the abstract).

  **`makemigrations` will not detect the rename, and never prompts for it.** The
  autodetector compares a removed field against added ones using the full
  `deconstruct()` signature, and `sync_status` carries a `help_text` the old
  `status` did not — so it reads as two unrelated fields and emits `AddField` +
  `RemoveField`, which **drops the column and its data**. This is true with or
  without `--noinput`; there is no interactive answer that fixes it.

  Write the operation explicitly instead, ordered before the index work:

      migrations.RenameField('calendarevent', 'status', 'sync_status'),
      migrations.AlterField('calendarevent', 'sync_status', ...),

  Everything else in the migration is additive or defaulted and is a runtime
  no-op. Also update any admin referencing `status` — Django's system checks
  (admin.E035 / E108 / E116) will refuse to start until you do, which is the
  rename failing loudly by design.

  Ship it in the same wave as the keel bump, or the next deploy fails that
  product's `makemigrations --check --dry-run` gate.

## 0.57.11 — 2026-09-04

**Notification inbox rows are clickable again suite-wide; shared redirect guard gains fleet-host support.**

### Added
- **`keel_notifications:open`** (`/<pk>/open/`) — marks a notification read and
  forwards to its target. A notification with a blank `link` falls back to the
  inbox. Note this is a GET that mutates state (it marks the row read), which is
  deliberate: the alternative reintroduces the JavaScript dependency whose
  failure caused the bug above. `read_at` is therefore evidence of delivery, not
  proof of attention — a prefetching browser can set it slightly early.
- **`keel.core.utils.fleet_product_hosts()`** returns the hosts of every peer in
  `KEEL_FLEET_PRODUCTS`, skipping malformed entries rather than raising.
- **`safe_redirect_url()` gained an optional `extra_hosts` argument** so a
  legitimate cross-product deep link can be allowed without a second copy of the
  open-redirect check. Backwards compatible — existing callers are unaffected.
  The notification click-through route uses it rather than carrying its own guard.

### Fixed
- **Notification inbox rows are clickable again (suite-wide).** The row anchor
  carried both `href` and `hx-post`, and htmx cancels the default action of any
  anchor it handles (`shouldCancel()` returns true for an `<a href>` whose href
  isn't a bare fragment). Every click fired the mark-read POST and called
  `preventDefault()`, so clicking a notification silently went nowhere. Rows now
  link at the new `keel_notifications:open` route, which marks the row read
  server-side and 302s to `notification.link`. Works without JS; the separate
  "mark as read" check button is unchanged.
**`scripts/sync_venvs.py --check`** now verifies a venv is genuinely healthy, not merely version-matched. It resolved keel by importing it with the product dir on `sys.path`, so a venv holding an editable keel that points at the live source tree — harbor's did, with nothing else installed — reported the checkout's version and could never show drift. `--check` now runs the probe with `cwd` set to the product, classifies each venv as `ok` / `DRIFT` / `EDITABLE` / `INCOMPLETE` (keel on pin but required distributions missing, e.g. `drf_spectacular`) / `MISMATCH` (import version disagrees with pip metadata, the admiralty case) / `BROKEN`, and exits non-zero on anything but `ok`. It also checks **both** `venv/` and `.venv/` — `keel.testing` runs every product's Django suite in `venv/`, which the script never looked at — and honours `DOCKLABS_BASE_DIR` so it runs correctly from a worktree.
**`keel.testing.ui_audit`** now audits against the v3 "Civic Institution" design system instead of the retired pre-v0.56.3 one. It asserted Poppins, the `--ct-*` palette, and `docklabs.css` — so it reported the *intended* state (Poppins removed from authenticated chrome in v0.56.3) as failures. `CANONICAL` now carries the Fraunces / Instrument Sans / JetBrains Mono stack and the real `docklabs-v2.css` `:root` palette. It also resolves each product's `{% extends %}` chain before asserting the layout contract, so markup that lives in the shared `keel/layouts/app.html` (skip link, viewport, `lang`, Bootstrap, blocks) no longer reports the shared layout doing its job as 28 per-product defects; and the Bootstrap-3-remnant matcher now requires `panel` to be a whole class token, so product classes like `sig-panel` / `wizard-panel` are no longer flagged. Coverage extended to all nine products. The audit drops from 46 failures to 7, and the 7 that remain are genuine hardcoded colors / fonts in product CSS. Closes #65.
- **`--text-tertiary`** darkened `#8A8275` → `#736B5E` so de-emphasized body text (metadata, timestamps, captions) passes WCAG 2.1 AA SC 1.4.3 — now **4.92:1** on `--bg-page` and **5.26:1** on white cards (was 3.55:1 / 3.80:1, a fail). Still visibly lighter than `--text-secondary`.
- **`.text-warning`** foreground remapped to `--brass-text` (`#7A5A07`, 5.97:1 on paper) so brass-colored *labels* pass AA as normal-size text. Brass (`#B8860B`, 3.05:1) remains on backgrounds, borders, status dots, and icon fills, where the 3:1 non-text bar applies. This propagates the fix to every product's Bootstrap `text-warning` usage. `.how-it-works .how-num` (the landing step numerals) is switched to `--brass-text` for the same reason.

## 0.57.10 — 2026-07-22

**AIPanel survives a missing KEEL_ENCRYPTION_KEYS; nightly-test bug reports collapse into one digest email.**

### Added
- **`keel.notifications.digest.notify_batch`** — a context manager that collapses many same-run `notify()` calls into ONE aggregated notification (count + a truncated item list). For bulk / automated paths only (nightly ingestion, security-audit ingestion, bulk imports); low-volume human actions keep notifying per item.
- **`keel.requests.services.bulk_ingest_change_requests`** — the single entry point for automated, high-volume ChangeRequest creation. Creates N rows, preserves dedupe against currently-open requests, and sends exactly one admin digest. Used by `keel.testing`'s `_notify_keel_dashboard` and the new `/api/requests/ingest/batch/` endpoint.

### Fixed
- **`AIPanel`** no longer 500s when the deployment has no encryption key
  configured. Saving a key writes `KeelUser.anthropic_api_key_encrypted`
  (an `EncryptedTextField`), which raises `ImproperlyConfigured` at
  `get_db_prep_save` when neither `KEEL_ENCRYPTION_KEYS` nor
  `KEEL_ENCRYPTION_KEY` is set — this hit Beacon prod on 2026-07-22 on the
  first in-product key save. The panel now probes `get_fernet()` up front
  (GET and POST), hides the key form, and renders an admin-facing fix-it
  message ("set `KEEL_ENCRYPTION_KEYS` on the service; generate one with
  `keel.security.encryption.generate_key()`") instead of crashing.
- **Nightly-test email flood** stopped. `scripts/nightly.sh` Phase 3 posted each unfixable failure one at a time to `/api/requests/ingest/`, and every POST fired a separate admin email — a 98-failure night buried the inbox under 98 near-identical "New Bug Report" emails in one minute. Phase 3 now posts the whole run in one request to the new `/api/requests/ingest/batch/` endpoint, which creates every row and sends **one** digest ("N new failures"). Human widget submissions to `/api/requests/ingest/` still notify per item; automated submissions (`submitted_by_name` = "Nightly Test Bot" / "Nightly Security Audit") are suppressed on the per-item path so the flood can't recur even before the new client ships.

### Consumer note
- **Deploy prerequisite for the in-product AI-key page:** every product that
  enables it (`KEEL_LOCAL_AI_KEY=True`, or any standalone deployment showing
  the editable AI panel) must set `KEEL_ENCRYPTION_KEYS` on the service
  **before** rollout. Without it the panel now degrades to an admin-facing
  "not configured" message instead of 500ing — but users still can't save a
  key until the env var is set. Generate a key with
  `python -c "from keel.security.encryption import generate_key; print(generate_key())"`.

## 0.57.9 — 2026-07-18

**Login-time one-shot AI-key hydration (enter once, see everywhere).**

### Added
- **Login-time AI-key hydration** (companion to `KEEL_LOCAL_AI_KEY`) — on
  products that store the key locally, the SSO adapter now does a one-shot
  fetch of the user's Anthropic key from Keel at login and copies it into the
  product-local `anthropic_api_key_encrypted` field, delivering "enter once,
  see everywhere" with **zero tokens at rest**. It spends the login-fresh
  access token allauth holds in memory (`sociallogin.token`, available even
  with `SOCIALACCOUNT_STORE_TOKENS=False`), then discards it. Runs only when
  the local field is empty (never clobbers an in-product edit or a prior
  hydration) and only for the Keel provider; entirely best-effort so it can
  never block login. New helper `keel.core.ai.fetch_ai_key_with_token()`
  (same HTTPS + host-allowlist + no-redirect transport guards as the stored-
  token path). Requires the login token to carry the `ai` scope.

## 0.57.8 — 2026-07-18

**In-product, local-first per-user AI key (KEEL_LOCAL_AI_KEY).**

### Added
- **`KEEL_LOCAL_AI_KEY` opt-in** — a suite-mode product can now store each
  user's Anthropic key in its OWN database and manage it entirely in-product
  (Keel stays invisible — no click-out to `keel.docklabs.ai`). Off by default,
  so bumping the keel pin never changes AI-key behavior on a product that
  hasn't opted in. When set to `True`: the `AIPanel` renders the editable form
  in suite mode and writes the product-local `anthropic_api_key_encrypted`
  field; the `ai_key_prompt` link (`_ai_settings_url`) points at the in-product
  `/settings/ai/` instead of the IdP; and the AI gate (`_user_has_key`) treats
  the local field as the sole source of truth (ignoring the `ai_key_present`
  OIDC claim, which mirrors the *Keel identity's* key that the product can't
  call Anthropic with unless it holds a local copy). Standalone products are
  unaffected — they were already editable + local-first. New helper
  `keel.core.utils.local_ai_key_enabled()`.

## 0.57.7 — 2026-07-18

**AI-key detection handles users linked to multiple Keel identities (dok/dokadmin).**

### Fixed
- **AI-key detection now handles users linked to multiple Keel identities.** `_oidc_ai_key_present` used `SocialAccount…filter(user, provider='keel').first()`, reading one arbitrary account. A local user OIDC-linked to two Keel identities (the dok/dokadmin duplicate-identity case) — one holding the Anthropic key, one not — would get a false "you have not yet put in your API key" prompt whenever `.first()` returned the keyless identity, even though the user has a key on the other. It now returns True if **any** linked keel SocialAccount reports a key, and `AIKeyClaimRefreshMiddleware`'s self-heal checks every linked identity rather than just the first.

## 0.57.6 — 2026-07-17

**AI-key claim self-heal now works without stored OIDC tokens (new /oauth/ai-key-status/ endpoint).**

### Added
- **`GET /oauth/ai-key-status/?sub=<keel_user_pk>`** on the Keel IdP — returns `{"ai_key_present": bool}` for a user, authenticated by peer-client HTTP Basic (any confidential OIDC Application; no new credential to provision). Live source of truth behind the AI gate's `needs_key` prompt; consumed by `AIKeyClaimRefreshMiddleware`. Unknown/malformed subs return `false` (200, no info leak); only a boolean is ever returned.

### Fixed
- **AI-key claim self-heal now works without stored OIDC tokens.** The v0.57.5 `AIKeyClaimRefreshMiddleware` derived key presence from the access-token-based cross-product fetch, which is inert on products running allauth's default `SOCIALACCOUNT_STORE_TOKENS=False` (no `SocialToken` rows to authenticate with). It now polls a new token-independent endpoint, `GET /oauth/ai-key-status/?sub=<sub>`, authenticated with the product's own OIDC client credentials (HTTP Basic — the same peer-client auth `SessionFreshnessMiddleware` uses), keyed by the user's `SocialAccount.uid`. Corrective-only and best-effort as before; only a boolean crosses the wire. The `issuer_safe_for_secret` HTTPS/host guard is now shared between this and `_fetch_key_from_keel`.

## 0.57.5 — 2026-07-17

**Fix false AI-key prompt (stale claim self-heal) and route the prompt to /settings/ai/.**

### Fixed
- **Stale `ai_key_present` claim** no longer strands users on the "you have not yet put in your API key" prompt after they set their Anthropic key on Keel mid-session. `keel.core.ai_key_refresh` re-derives key presence from the existing hardened cross-product fetch (`keel.core.ai._fetch_key_from_keel`) and corrects a stale `False` claim to `True` — corrective-only, never a false negative, never more permissive on error. Wired via the opt-in `keel.accounts.middleware.AIKeyClaimRefreshMiddleware` (runs at most once per session TTL, and only for users in the `needs_key` state).
- **AI-key prompt link** now points at `…/settings/ai/` (path slug) instead of `…/settings/?panel=ai`. The settings router keys on the path slug and ignores the `?panel=` query string, so the old link bounced the user to the first visible panel (Profile) — the "wrong place" symptom on the "Add API key" button. Fixed in `_ai_settings_url` and the invitation-email AI-settings link.

### Consumer note
- **Opt into `AIKeyClaimRefreshMiddleware`** to get mid-session AI-key self-healing. Add `'keel.accounts.middleware.AIKeyClaimRefreshMiddleware'` to `MIDDLEWARE` after `ProductAccessMiddleware` (it needs `request.user` and the session). It no-ops in standalone/demo mode and for users who already have a key, so it's safe to add unconditionally. Products that don't add it keep the previous login-time-only claim behavior.

## 0.57.4 — 2026-07-16

**Security: stop allauth password-reset endpoint being used as an email spam relay; add invitation send-audit trail.**

### Added
- **`.github/workflows/ci.yml`** — keel now runs its own ~480-test suite on its own pushes and PRs, plus the `makemigrations --check` drift gate the products carry. Previously this repo's only workflow was `security.yml` (the reusable scanner consumers call), so a green check on a keel PR meant "bandit found nothing", not "keel works" — while every merge here ships into 9 products via a tag pin. Postgres 16 service, Python 3.12 + 3.13.
- **`Invitation.email_sent_at` / `email_cc` / `email_error`** record whether
  the invitation email actually reached the mail backend, when, whether a
  copy was CC'd, and any send error — so "did the invite go out?" is
  answerable from the row (and the admin invitation list) without
  cross-referencing the Resend dashboard. `send_invitation` stamps them on
  every row in the batch. Migration `keel_accounts.0023`.
- **The "CC me" checkbox now defaults to checked** on the invitation form so
  a beta copy isn't silently dropped when the form re-renders after a send.

### Fixed
**`keel.testing.config`** now points every product at the repo and settings
module it actually has. `admiralty` and `manifest` were registered as
sub-products sharing the `beacon` / `harbor` repos, but both are standalone
repos with their own `admiralty_site.settings` / `manifest_site.settings`;
`beacon` pointed at a `beacon.settings` module that has never existed (the
beacon repo's project package is named `harbor` for historical reasons). The
practical effect was that Admiralty ran *Beacon's* 382-test suite under a
foreign settings module — 191 of the nightly's 295 failures — while Beacon,
Manifest, Harbor, Lookout and Bounty never ran a single test, each dying on a
`ModuleNotFoundError` that the runner recorded as one generic failure.

**`keel.testing.url_discovery`** now flags `500` exactly rather than `>= 500`,
matching `keel.testing.anon_sweep`. Django never emits 503 itself, so a 503 is
always app code deliberately reporting itself unconfigured — the documented
standalone-deploy behaviour of the `/api/v1/` feed endpoints. This was
reporting `500 on /api/v1/helm-feed/` against Yeoman and Purser with
`status=503` in its own detail line.

**`keel.testing.security_audit`** no longer scans `build/`, `.claude/`
worktrees, `staticfiles/` or `site-packages/` — byte copies of files already
scanned at their real path, which reported each finding two or three extra
times under a bogus path. `Sensitive Files` now asks git whether a match is
tracked instead of whether it exists on disk, so a gitignored local `.env` is
no longer reported as committed to the repo (the same check simultaneously
passed `.gitignore covers .env`).
- **`scripts/nightly.sh`** — Phase 3 now dedupes dashboard posts against a local ledger and caps new posts per run (`NIGHTLY_MAX_POSTS`, default 25). The first real run opened 100 tickets and would have re-opened the same 100 every night; against a ~295-failure suite that made the dashboard unreadable.

### Security
- **`KeelAccountAdapter.send_mail`** now hard-drops allauth's
  `account/email/unknown_account` mail suite-wide. That mail is what
  allauth sends (under its default `ACCOUNT_PREVENT_ENUMERATION = True`)
  to an address with **no account** when someone POSTs it to the public
  `/accounts/password/reset/` endpoint — which turned every product into
  an open email relay: an attacker scripted scraped third-party
  addresses through the reset form and each stranger got mail from
  `info@docklabs.ai`, torching the sending domain's reputation and
  landing real invitations in spam (97 of 100 outbound emails in the
  2026-07 window were these `[Harbor]/[Bounty] Unknown Account` sends).
  allauth's neutral "check your email" *response* is preserved, so there
  is no account-enumeration regression. Opt back in for a genuine
  standalone self-service deployment with `KEEL_EMAIL_UNKNOWN_ACCOUNTS =
  True` (no suite product needs it).

## 0.57.3 — 2026-07-14

**Security auto-fixer no longer proposes deploy-breaking settings; nightly suite revived.**

### Added
- **`scripts/nightly-qa.sh`** — nightly `/qa-only` sweep of a deployed product via headless `claude -p`, complementing the deterministic checks in `nightly.sh`. Report-only and tool-restricted; fails loudly on an empty report.

### Fixed
- **`tests/test_helm_inbox_view.py`** — two tests called `resp.json()` on a raw `JsonResponse`; that helper only exists on test-client responses, so they raised `AttributeError` the moment the module started collecting again. Decodes the body with `json.loads(resp.content)` instead. The file had never run — its `pytest.importorskip('allauth.socialaccount.models')` guard only caught `ImportError`, while allauth-installed-but-not-in-`INSTALLED_APPS` raises `RuntimeError` — so the breakage shipped unnoticed.
- **`keel.testing.security_audit`** — stop `--auto-fix` proposing a deploy-breaking change. It required `SECURE_SSL_REDIRECT = True`, which `keel/CLAUDE.md` says MUST be `False` on Railway (the proxy terminates TLS and healthchecks over plain HTTP, so True 301s the healthcheck and blocks the deploy). It also read each settings file in isolation, so a module that star-imports a configured parent (admiralty from harbor) reported every inherited setting as missing — `--auto-fix` then appended all eleven, ten redundant and one destructive.
- **`scripts/nightly.sh`** — revived. It resolved paths under `~/SynologyDrive/Work/CT/Web` (gone since the repos moved), looked for a `.venv` the repo doesn't have, and died on `keel_site.settings` production guards before emitting a result. There was no cron entry invoking it either. Adds `--dry-run` / `--report-only`, a launchd plist, and a clean-tree guard so auto-commit can't sweep up unrelated WIP.
- **`scripts/nightly.sh`** — the clean-tree guard used `git diff`, which cannot see untracked files, so a repo holding only untracked work read as clean and `git add -A` would have committed it. Uses `git status --porcelain` now. `logs/` + `reports/` are gitignored — the suite writes both on every run, one `git add -A` away from committing its own output.

## 0.57.2 — 2026-07-14

**Anonymous URL sweep + revive the nightly harness's dead base path.**

### Added
- **`keel.testing.anon_sweep`** — sweeps every parameterless URL logged out and fails on a 500. The authenticated pass in `url_discovery` force_logins first, so it was structurally blind to views that crash only for `AnonymousUser`. Products call `sweep_anonymous()` from their own test suite to gate PRs.

### Fixed
- **`keel.testing.config`** — `BASE_DIR` defaulted to the long-dead `~/SynologyDrive/Work/CT/Web` path, so the nightly suite could not find any product repo. Now defaults to `~/Code/CT`.

## 0.57.1 — 2026-07-13

**Standardize public auth CTA on "Sign In"; drop redundant top-right button on landing pages.**

### Changed
- **Public topbar / landing / auth layouts** — standardized the auth CTA wording to **"Sign In"** suite-wide (the topbar and the auth `<title>` fallback said "Log In"; heroes, CTAs, and the login card already said "Sign In"). Landing pages now suppress the redundant top-right auth button via the new `{% block public_topbar_auth %}` override — the hero already carries the primary Sign In / Dashboard CTA. Other public pages (privacy, help, etc.) keep the topbar button.

## 0.57.0 — 2026-06-30

**keel.comms transports over Resend (single email vendor); Postmark removed.**

### Changed
- **`keel.comms` now transports over Resend instead of Postmark** — one vendor across the suite (shares `RESEND_API_KEY` with `keel.notifications`). Outbound `send_message()` posts to the Resend API; inbound arrives on a single Svix-signed webhook (`/keel/comms/webhook/resend/`) handling both `email.received` and outbound delivery events. Because Resend's inbound webhook is metadata-only, full body/headers/attachments are fetched from the Received-emails API by `email_id`. New `keel.comms.resend_client` (stdlib `urllib`, no `requests`/`svix` dependency) holds the API calls and Svix verification.

### Consumer note
- **Comms consumers must reconfigure for Resend.** Replace the old `COMMS_POSTMARK_SERVER_TOKEN` / `COMMS_POSTMARK_WEBHOOK_TOKEN` settings with `COMMS_RESEND_WEBHOOK_SECRET` (the Resend endpoint's Svix signing secret, `whsec_…`); outbound + inbound fetches reuse the existing `RESEND_API_KEY`. Point the Resend webhook at `/keel/comms/webhook/resend/` (the `/webhook/postmark/*` routes are gone) and the domain's MX at Resend inbound. Migration `keel_comms.0004` renames `Message.postmark_message_id` → `provider_message_id` (no product ships real comms data yet, so this is a no-op rename in practice).

## 0.56.4 — 2026-06-30

**Canary healthy ignores idle-app silence flags; FOIA mixins, foia_audit command, and FOIAReadyAppConfig land.**

### Added
- **`FOIAExportMixin` / `FOIAExportListMixin`** (`keel.foia.mixins`) — drop-in detail/list view mixins that inject `foia_record_type` + `foia_product_name` into the template context so products can render `{% foia_export_button %}` without hand-wiring context. Closes the docs/reality gap: CLAUDE.md and `keel/foia/__init__.py` already documented the mixin, but `main` shipped without it.
- **`foia_audit` management command** (`python manage.py foia_audit [--fail-on-error] [--json]`) — audits FOIA readiness (AuditMiddleware present, `KEEL_AUDIT_LOG_MODEL` / `KEEL_FOIA_EXPORT_MODEL` set, AuditLog has the required fields and is immutable, exportable types registered per product). `--fail-on-error` exits 1 for CI gating; `--json` emits a machine-readable envelope. CLAUDE.md documented this as a CI gate, but the command did not exist on `main`.
- **`FOIAReadyAppConfig`** (`keel.foia.apps`) — base `AppConfig` for products that must be FOIA-enabled. Subclass it, implement `register_foia_exports()`, and on `ready()` it registers the exportable types then validates FOIA wiring (settings present, ≥1 exportable type) via non-fatal `logger.warning` so a misconfigured product still boots while surfacing the gap. CLAUDE.md already documented this as the base class for "automatic validation," but `main` shipped without it (companion to the `FOIAExportMixin` / `foia_audit` gap closed in the prior change).

### Fixed
- **Canary `healthy`** no longer trips on idle apps: `audit_silent_24h` and `cron_silent_24h` are now advisory (still surfaced as chips) and excluded from the `healthy` computation. Only genuine-fault flags (`cron_failures_24h`, `notifications_failing`, `audit_constraint_missing`) plus the workflow's endpoint checks gate health. Fixes the fleet-wide false-unhealthy canaries on pre-beta deployments with no traffic.

## 0.56.3 — 2026-06-28

**Drop unused Poppins from authenticated app/auth chrome; align on the editorial Fraunces / Instrument Sans / JetBrains Mono stack. Poppins retained only on public/marketing + email.**

### Changed
- **Typography** — removed the unused Poppins Google Fonts request from the authenticated app/auth chrome (`auth.html`, Keel admin password-reset pages) and migrated the invitation-page wordmarks + the `keel.mentions` picker off hardcoded `Poppins` onto the editorial stack vars (`--font-display`/`--font-sans`/`--font-mono` = Fraunces / Instrument Sans / JetBrains Mono). Poppins was being fetched on these surfaces but never rendered. It is retained intentionally on the public/marketing layout and HTML email templates. `keel/CLAUDE.md` typography note updated to match.

## 0.56.2 — 2026-06-27

**Add semantic .dl-status-dot color modifiers (neutral/info/success/warning/danger).**

### Added
- **`.dl-status-dot--{neutral,info,success,warning,danger}`** semantic color modifiers so products can map their own status vocabulary (prospect, awarded, posted, etc.) onto the shared dot+text treatment without leaking product-specific names into keel.

## 0.56.1 — 2026-06-27

**Annotate keel-shipped retry_failed_mention_deliveries cron with @scheduled_job(emits=) so consumers (harbor) inherit /ops/ visibility + failure notifications for free.**

### Added
- **`keel-mentions-retry-failed-deliveries` cron annotated with `@scheduled_job(emits='keel_mentions.failed_deliveries_retried')`.** Every consumer of `keel.mentions` (currently harbor) inherits both scheduling-registry visibility AND `/ops/` Activity emission for free. The cron returns a structured dict with `{attempted, ok, failed, gone}` counters; `status='warn'` when any row failed/was-gone, `'ok'` otherwise. Closes a follow-up from the 2026-06-27 review: keel-owned crons that ship to consumers should be annotated at the source so each consumer doesn't need to wire `emits=` separately.

## 0.56.0 — 2026-06-27

**Cross-product /ops/ console — Activity system-events lane fan-out, scheduling, canary. New keel_site.ops app.**

### Added
- **Changelog fragments + `scripts/release.py`.** Develop by dropping a `changes.d/<slug>.<category>.md` fragment; cut releases with `release.py cut <part>` (collates fragments, bumps both version files, commits, tags, pushes). Replaces the per-commit `__version__` bump rule, which made parallel keel branches collide on the version number and the top of CHANGELOG.md.
- **Keel `/ops/` console** — cross-product operational console at `keel.docklabs.ai/ops/`. Three rows: scheduling (Keel-local in v1) / Activity system-events lane (cross-product via `fetch_product_activity`) / canary (Keel-local in v1). Same permission gate as `/audit/` (superuser OR system_admin/agency_admin ProductAccess). New `keel_site.ops` app holds the aggregator, forms, permissions, and template; mounted at `path('ops/', OpsConsoleView.as_view(), name='ops')`. Products that haven't mounted `/api/v1/activity-feed/` yet show as gray 'pending' chips — that's the visible signal to wire the endpoint.

### Changed
- **`CLAUDE.md` release rule rewritten** to fragments + one-step cut + tag-pinning (was: bump `__version__` every commit). The pip cache trap is now defeated by immutable tags, not per-commit bumps.

## 0.55.0 — 2026-06-25

**Reconcile the divergent `v0.54.x` release line with `main`.** The `v0.54.0`–
`v0.54.2` tags branched off `v0.52.3` and never received two fixes that had
landed on `main`: the fleet-switcher full-opacity override (`v0.52.4`) and the
`keel.requests` admin-scope security fix (`v0.53.1`). Any product pinning a
`v0.54.x` tag therefore rendered greyed-out fleet logos and shipped the
cross-product `_admin_check` hole. This release carries **both** lines: every
`v0.54.x` workflow/CSS fix **and** the two `main`-only fixes, cherry-picked onto
the `v0.54` tip. `0.55.0` is the single line going forward — pin all products
here.

### Fixed
- **Fleet switcher renders v3 brand tiles at full opacity** (cherry-picked from
  `v0.52.4` / `9ad48e6`). `.fleet-logo-chip img` and `.sb-icon.fleet-icon-img`
  override the nav-glyph dimming so the full-color navy `#0A2B4E` tiles no
  longer wash out to grey. Only the monochrome glyph fallback stays recessed.
- **`keel.requests` `_admin_check` is scoped to the current product**
  (cherry-picked from `v0.53.1` / `502fdcb`). The change-request admin console
  now requires `is_superuser` OR an active `system_admin` `ProductAccess` for
  `get_product_code()`, instead of any product's `admin`/`system_admin` — closing
  the peer-mount approval hole flagged by the `/cso` audit.

### Included (from the `v0.54.x` line)
- `v0.54.2` — multi-line `{# … #}` comment conversion + centralized CI guard
  (`5f260db`).
- `v0.54.1` — readable `.text-bg-info` (white text) + `.pill-submitted_for_approval`
  alias (`5d7adc0`).
- `v0.54.0` — Django 6.0 compatibility: `CheckConstraint(condition=…)`, Django
  upper cap dropped (`b836c7c`).
- `v0.53.0` — invitation CC, beta-tester callout, AI-key walkthrough + CC-me
  checkbox test coverage (`0e335d4`, `5ee3785`).

## 0.54.1 — 2026-06-23

**Fix unreadable `text-bg-info` pills (dark-on-dark).**

Section 2 remaps `--bs-info-rgb` from stock Bootstrap's light cyan to a dark
navy (`#2C5F8D`). Bootstrap's `.text-bg-info` utility bakes in `color: #000` at
compile time — chosen against the *original* light cyan — so the remap silently
left black text on a dark navy background (contrast 3.1, unreadable). Surfaced
as the "grants.gov" source pill on bounty's opportunities list, which renders
`<span class="badge rounded-pill text-bg-info">`.

The existing `.pill.bg-*` correction (section 21) only covers keel's own `.pill`
component, never Bootstrap's `.text-bg-*` utility — which is why this recurred.

### Fixed
- **`.text-bg-info` now forces `color: #fff`** (`keel/core/static/css/
  docklabs-v2.css`), colocated with the `--bs-*-rgb` remap that causes the
  mismatch. Info is the only utility that flips: warning's brass keeps readable
  black; primary/secondary/success/danger stay white, matching Bootstrap.

### Added
- **`.pill-submitted_for_approval` status-pill alias** (brass/review group in
  `docklabs-v2.css`), for products with an explicit "submit for approval"
  workflow gate (Bounty's OpportunityClaim). Renders the same brass treatment
  as `.pill-submitted` / `.pill-pending`.

## 0.54.0 — 2026-06-22

**Django 6.0 compatibility: drop the last `CheckConstraint(check=...)`.**

Django 6.0 removed the deprecated `check=` kwarg on `CheckConstraint` (renamed
to `condition=` in 5.1). One abstract base — `AbstractAuditLog` — was still on
`check=`, so the moment a consumer's environment resolved Django 6.0.x, *every*
keel import died at class-definition time with `TypeError: CheckConstraint.
__init__() got an unexpected keyword argument 'check'`. Hit live in helm, whose
venvs had pulled Django 6.0.3 because an older keel pin predated the `<6.0` cap.

### Fixed
- **`AbstractAuditLog` now uses `condition=` instead of `check=`** (`keel/core/
  models.py`). This was the only remaining `check=` site in keel source; all
  other models (`KeelUser`, `MentionDelivery`, `keel.accounts.AuditLog`) and all
  migration files already used `condition=`. The flip is **migration-churn-free**:
  Django 5.1+ stores both kwargs as `self.condition` and `deconstruct()` emits
  `condition=` regardless, so consumers' concrete `AuditLog` subclasses
  deconstruct identically and `makemigrations` detects no change.

### Changed
- **Django upper cap removed — pin is now `Django>=5.2`** (was `<6.0`). keel
  tracks the current Django; 5.2 is the floor (oldest tested release). Verified
  against **Django 6.0.6**: `manage.py check` clean, `makemigrations --check`
  reports no changes, and the full keel test suite (472 tests) passes
  identically to 5.2.13. When a future Django major lands, test keel against it
  rather than re-adding a ceiling.

### Consumer note
- A product whose *own* concrete `AuditLog` migration file was generated under
  Django ≤5.0 may still serialize `check=` in that committed migration, which
  Django 6.0 also rejects when loading. That's outside keel — regenerate or
  hand-edit the offending migration to `condition=` if it surfaces.


## 0.53.0 — 2026-06-22

**Invitation email enhancements: optional CC, beta-tester callout, and a
bring-your-own AI-key walkthrough.**

### Added
- **TEMPORARY "CC me" checkbox on invitations.** The invite matrix form has a
  `cc_me` checkbox; when ticked, the invitation email is CC'd to the hardcoded
  beta address `dok@dok.net` so Dan can see exactly what a beta invitee
  receives. No free-form CC field — the address is fixed to the superuser, so
  there's no way to misdirect the accept token. No model field and no
  migration; the address lives in a `_BETA_CC_EMAIL` constant in
  `keel/accounts/views.py`. **Remove the checkbox + constant once invites go to
  real customers.**
- **Beta-tester section in the invitation email.** When any product in the
  batch grants beta-tester status (`any_beta`), the email tells the invitee
  they're a beta tester and to submit feedback via the bottom-right feedback
  button (the `keel.requests` widget).
- **AI bring-your-own-key walkthrough.** When any product in the batch grants
  AI access (`any_ai`), the email walks the invitee through creating an
  Anthropic account, adding billing, generating an API key, and pasting it
  into their AI settings (`/settings/?panel=ai`). Both HTML and plaintext
  bodies updated; sections are omitted entirely when their flag is unset.

## 0.52.4 — 2026-06-23

**Render the fleet switcher's brand tiles at full opacity (navy, not grey).**
The fleet switcher dimmed its chip images to `opacity: 0.55` (collapsed rail) and
inherited `opacity: 0.7` from `.sb-icon` (expanded list). That treatment was
designed for the old faint monochrome glyphs; against the v3 full-color navy
tiles it washed the navy `#0A2B4E` out to a muted grey-blue, so the refreshed
logos read as "old / greyed-out." Verified in a headless browser: the SVGs load
200 and render correctly, but the dimming made them look grey.

### Fixed
- `.fleet-logo-chip img` now renders at `opacity: 1`; only the monochrome glyph
  fallback (`.fleet-logo-chip > i`, for products without an SVG) stays recessed.
- `.sb-icon.fleet-icon-img` overrides the nav-glyph `opacity: 0.7` so the
  expanded-list brand tiles also render at full strength.

## 0.52.3 — 2026-06-22

**Render the v3 fleet marks in the brand chrome, not just the fleet switcher.**
The v0.52.0 logo refresh updated `img/fleet/*.svg`, but the prominent brand
surfaces — the top-left sidebar brand, the public top-bar brand, and the
login-card hero — still rendered a per-product **Bootstrap glyph**
(`bi-bank2`, `bi-hexagon`, …), so the suite still looked like the old UI. Those
three surfaces now render the current product's `img/fleet/<code>.svg` (resolved
from `CURRENT_PRODUCT` = `KEEL_PRODUCT_CODE`), matching the fleet switcher.

### Changed
- **`app.html`, `public.html`, `components/sidebar.html`** — `.sidebar-brand-icon`
  now renders `<img class="sidebar-brand-img" src="…/fleet/<code>.svg">` filling
  the tile (the SVG's navy field becomes the tile).
- **`login_card.html`** — the hero icon now renders the fleet mark.
- Each surface keeps the per-product Bootstrap glyph as an `onerror` fallback
  (same pattern as the fleet switcher), so a missing SVG degrades gracefully and
  the `sidebar_brand_icon` block products already set still works. A new optional
  `sidebar_brand_code` block lets a product override the mark's product code.
- **`docklabs-v2.css`** — adds `.sidebar-brand-img` / `.login-brand-img` sizing;
  `.sidebar-brand-icon` gains `overflow: hidden` to clip the mark to the tile.

No per-product template changes required — products inherit the marks by bumping
their keel pin to v0.52.3.

## 0.52.2 — 2026-06-22

**Wire PNG + apple-touch favicon fallbacks into the shared `<head>`.** Completes
the v0.52.0/v0.52.1 brand refresh: products now ship per-product `favicon.svg` +
`favicon-32.png` + `apple-touch-icon.png`, but the shared layouts only referenced
the SVG. This adds the two missing `<link>` lines so old browsers get a PNG
favicon and iOS home-screen bookmarks get a proper touch icon.

### Added
- **`<link rel="icon" type="image/png" sizes="32x32" href="img/favicon-32.png">`**
  and **`<link rel="apple-touch-icon" href="img/apple-touch-icon.png">`** in the
  three shared layouts (`app.html`, `public.html`, `auth.html`), alongside the
  existing SVG favicon link.
- **keel default `favicon-32.png` + `apple-touch-icon.png`** in
  `keel/core/static/img/` (the Keel hull mark) so a product that hasn't shipped
  its own PNGs falls back to a Keel-branded icon instead of a 404 — same
  override pattern as the existing `favicon.svg`.

### Migration
- Re-pin `keel @ git+https://github.com/okeefedaniel/keel.git@v0.52.2`. Products
  that already shipped `static/img/favicon-32.png` + `apple-touch-icon.png` (the
  v3 favicon PRs) need no other change; the new `<head>` links resolve to those
  per-product files. `collectstatic` + cache-bust on deploy.

## 0.52.1 — 2026-06-22

**Deliver the CSP inline-style fix on top of the v0.52.0 fleet-logo refresh.**
v0.51.3 (CSP fix) and v0.52.0 (logo refresh) shipped as divergent siblings off
`7cb1dc5`; products adopted v0.52.0 and so were missing the CSP fix. This release
merges both lines so consumers get the new logos AND the CSP-clean chrome from a
single tag. No functional change beyond the union of the two — see the 0.52.0 and
0.51.3 entries below for details. Re-pin
`keel @ git+https://github.com/okeefedaniel/keel.git@v0.52.1` in each product.

## 0.51.3 — 2026-06-22

**Stop the suite-wide CSP inline-style console violations.** Every authenticated
page across the suite logged repeated "Applying inline style violates the
following Content-Security-Policy directive" warnings: the shared chrome carried
static inline `style=""` attributes, and a CSP nonce can authorize a `<style>` /
`<script>` *element* but NEVER an inline `style=""` *attribute*. Under a strict
`style-src` (no `'unsafe-inline'`), those attributes were silently dropped on
every render. Fixed by moving the static inline styles into CSS classes in the
shared `docklabs-v2.css` rather than relaxing the policy — no `'unsafe-inline'`
added, XSS protection unchanged.

### Fixed
- **Shared layouts** (`app.html`, `public.html`, `auth.html`): skip-link
  `z-index`, search-icon sizing, and the auth-shell background/min-height now use
  `.dl-skip-link`, `.dl-search-icon`, `.dl-auth-body`.
- **Shared chrome** (`sidebar.html`, `topbar.html`): search-icon sizing →
  `.dl-search-icon`.
- **Shared components** (`quick_info`, `collaborator_list`, `comment_section`,
  `canary_flags`, `collaboration_panel`, `workflow_transitions`): metadata
  labels → `.dl-meta-label`, avatars → `.dl-avatar-sm` / `.dl-avatar-md`, canary
  chips → `.dl-chip-xs`, collapsed-panel summary cursor and transition-control
  widths → dedicated classes.
- **`chart.html`**: the per-instance (dynamic) chart height now ships through a
  nonce'd `<style>` element scoped to the chart id — the CSP-clean path for
  legitimately-dynamic styling — instead of an inline `style=""` attribute.

### Notes
- Email templates (`accounts/emails/`) intentionally keep inline styles — mail
  clients strip `<head>`/`<style>` and require inline styling, and CSP does not
  apply to rendered email. The accounts auth/invitation pages still carry some
  brand-color one-offs; those are a smaller, lower-frequency follow-up.

## 0.52.0 — 2026-06-22

Fleet logo refresh (v3 "Civic Institution").

### Changed
- **New fleet logo set.** Replaced all product marks in
  `keel/core/static/img/fleet/*.svg` with a redesigned, cohesive set: navy field
  (`#0A2B4E`, the v3 institutional navy — was `#00214D`), a paper-white maritime
  mark (1.6px stroke, round joins), and exactly one luminous-brass accent
  (`#D8A43C`) per mark. Marks read down to 20px (the fleet-switcher chip size).
  - Helm (ship's wheel), Harbor (portico/treasury), Beacon (lighthouse),
    Lookout (binoculars), Bounty (globe), Admiralty (shield + key),
    Purser (strongbox), Manifest (document + signature), Yeoman (calendar),
    Keel (hull frame).
- Added `fleet/docklabs.svg` — a suite/master mark (dock + waterline) for
  marketing and cross-product surfaces.

### Added
- Per-product favicon assets (`<product>/static/img/favicon.svg` + 32px / 180px
  PNG fallbacks) derived from each product's new mark. These ship in per-product
  repo PRs, not keel — see `MIGRATION.md` in the asset bundle.

### Migration
- No template changes required: the fleet switcher and dashboards already resolve
  `img/fleet/{code}.svg` by product code, and filenames are unchanged.
- Re-pin `keel @ git+https://github.com/okeefedaniel/keel.git@v0.52.0` in each
  product's `requirements.txt`. Run `collectstatic` and cache-bust on deploy.
- Rollback is a static-asset revert + prior keel tag re-pin — no data or
  template migration.

## 0.48.2 — 2026-05-28

**Two consumer-blocking bugs in the v0.48.0 Approach D rollout.** Both surfaced
when Bounty became the first product to adopt the new audit/activity pattern —
they would have tripped every one of the remaining 7 product retrofits.

### Fixed
- **E032 constraint-name collision (every consumer's `makemigrations` failed).**
  `AbstractAuditLog.Meta.constraints` hardcoded `name='auditlog_user_required'`.
  Django requires constraint names to be globally unique across all models in a
  project. The moment a consumer's concrete `AuditLog(AbstractAuditLog)` inherited
  that constraint AND `keel.accounts.AuditLog` also carried one, `makemigrations`
  aborted with `models.E032`. The abstract name is now TEMPLATED
  (`%(app_label)s_%(class)s_user_required`) so each concrete subclass gets a
  unique name (`bounty_core_auditlog_user_required`, etc.). `keel.accounts.AuditLog`
  keeps its existing explicit `auditlog_user_required` name so its already-applied
  migration `0022` needs no rename. **Consumers no longer need to override the
  constraint name** — inherit and move on.
- **`@scheduled_job(emits=...)` crashed every emitting cron at runtime.** The
  decorator returned the handler's structured dict, which Django's
  `BaseCommand.execute()` passes to `self.stdout.write()` →
  `AttributeError: 'dict' object has no attribute 'endswith'`. The wrapper now
  returns `None` on the `emits` path (after consuming the dict for the Activity
  row). Non-emits commands keep returning their `handle()` value unchanged.
  **Consumers no longer need a custom `Command.execute()` override.**
- **`@scheduled_job` crashed when `keel.scheduling` wasn't in `INSTALLED_APPS`.**
  The lazy `from keel.scheduling.models import …` ran outside the try/except, so a
  consumer that forgot to add the app got a `RuntimeError` that killed the cron
  instead of the intended graceful "no run-log" degradation. Import moved inside
  the try. (Adding `keel.scheduling` to `INSTALLED_APPS` is still required to get
  `CommandRun` observability — it just no longer hard-crashes without it.)

### Changed
- **`audit_constraint_present` canary now checks column nullability, not the
  constraint name.** Since the constraint name is templated per-product, a
  name-based `information_schema` lookup would need each product's app_label.
  The gauge now queries `information_schema.columns.is_nullable` on the AuditLog
  `user_id` column — the actual protection, name-independent, more robust.

## 0.48.1 — 2026-05-21

**Packaging fix — `keel.accounts` static files now ship in the wheel.** The
`/settings/account/` page in every product loaded a broken `<script src="…/keel/accounts/js/username-check.js">` because that file existed in source but was excluded from the built wheel: `pyproject.toml`'s `[tool.setuptools.package-data]` list for `keel.accounts` was missing the `static/**/*` glob. Three sibling packages with static dirs (`keel.core`, `keel.search`, `keel.mentions`) include it; `keel.accounts` was the only gap. Caught by lookout's nightly QA agent on its first run.

### Fixed
- `pyproject.toml`: add `"static/**/*"` to `keel.accounts` package-data so the
  username-availability JS (and any future static assets under `keel/accounts/static/`)
  ships in the wheel. Existing static dirs in `keel.core`, `keel.search`, and
  `keel.mentions` were already wired correctly — this brings `keel.accounts` in line.

## 0.48.0 — 2026-05-20

**Audit / Activity / Notifications rethink — Approach D ships.** Forced by Bounty's
audit-log disk exhaustion (2026-05-18: `bounty_core_auditlog` at 2368 MB / 98% of DB;
1.27M rows, 99.996% with `user_id IS NULL` from cron-driven `update` events). Approach
D commits to schema-enforced separation: `AuditLog` becomes the legally defensible
"who did what" log with `user NOT NULL`; `Activity` becomes the canonical "what
happened" stream including system events. See the parallel plan at
`~/.claude/plans/audit-activity-notifications-rethink.md` for the full design.

### Added
- **`AbstractAuditLog.user` is now `null=False, on_delete=PROTECT`** with a
  `CheckConstraint(check=Q(user__isnull=False), name='auditlog_user_required')`
  for defense in depth (DB-level enforcement matching the Django-level constraint).
  `keel.accounts.AuditLog` (concrete subclass) mirrors the constraint on its own
  `Meta.constraints` because Django doesn't propagate `Meta.constraints` from
  abstract bases to concrete subclasses.
- **Source-scoped verb catalog** in `keel/activity/verbs.py` — 12 new verbs:
  `grants_gov.polled`, `salesforce.synced`, `openstates.polled`, `foia.cache_refreshed`,
  `invitations.pulled`, `webhook.retried`, `health.computed`, `tasks.notified`,
  `auth.login_failed`, `auth.login_succeeded`, `security.account_locked`,
  `security.suspicious_activity`. Each defaults to `default_visibility='staff'`,
  `default_notify=False`. `VERB_DESCRIPTIONS` dict for `/ops/` tooltip rendering.
- **`audit_constraint_present` canary gauge** in `keel.ops.canary` — queries
  `information_schema.check_constraints` for the `auditlog_user_required` constraint
  on the AuditLog table. Three-state gauge (True / False / None). Flag triggers
  only on explicit False (gauge measured + constraint absent). None on non-postgres
  or query failure → flag stays False (no false positives).
- **Per-product `AuditLog.user` NOT NULL migration** —
  `keel/accounts/migrations/0022_auditlog_user_required.py` alters
  `keel.accounts.AuditLog.user` to NOT NULL + PROTECT, adds the CheckConstraint,
  drops `LOGIN_FAILED` and `SECURITY_EVENT` from `Action` choices. **Migration is
  self-gating:** if any product (or keel's own AuditLog) has `user_id IS NULL`
  rows at apply time, it raises `NotNullViolation` and the deploy fails loudly.
  This is the desired safety net.

### Changed
- **Failed-login + security events route to Activity, not AuditLog.**
  `FailedLoginMonitor._record_failure` emits `auth.login_failed` (status=warn) on
  every recorded failure. Lockout threshold trip emits `security.account_locked`
  (status=failed) so the Activity → Notification seam fans the row out to product
  `system_admin`s. `AdminIPAllowlistMiddleware` emits `security.suspicious_activity`
  (status=warn) on 403. All emission paths wrapped try/except — a broken Activity
  write never breaks the middleware's primary job. Successful logins still write
  `AuditLog(action='login', user=actual_user)` — they naturally satisfy the
  `user NOT NULL` constraint.
- **`keel.security.alerts.check_failed_logins`** rewritten to read Activity
  (`verb='auth.login_failed'`) by default when `KEEL_ACTIVITY_MODEL` is configured,
  with legacy-AuditLog fallback for mid-rollout products / existing tests.
  Signature backwards-compatible.
- **`AbstractAuditLog.Action.choices`** drops `LOGIN_FAILED` and `SECURITY_EVENT`
  (now Activity verbs).

### Breaking changes (consumer action required)
**Before bumping the keel pin in any product:**
1. **Prune null-user audit rows.** Run on each product's database:
   ```sql
   SELECT count(*) FROM <product>_core_auditlog WHERE user_id IS NULL;
   -- If > 0, prune via copy-and-swap (parallel plan §3.4):
   BEGIN;
   CREATE TABLE <product>_core_auditlog_keep AS
     SELECT * FROM <product>_core_auditlog WHERE user_id IS NOT NULL;
   TRUNCATE <product>_core_auditlog;
   INSERT INTO <product>_core_auditlog SELECT * FROM <product>_core_auditlog_keep;
   DROP TABLE <product>_core_auditlog_keep;
   COMMIT;
   ```
   `TRUNCATE` is sub-second `ACCESS EXCLUSIVE` lock; no `VACUUM FULL` needed
   (deallocates physical pages directly). Bounty's prune is the only one with
   significant row volume; other products should be <1000 rows total each.
2. **After pruning, run `manage.py makemigrations`** to generate the per-product
   `AlterField` migration that propagates NOT NULL + CheckConstraint to the
   product's concrete `AuditLog` subclass. Apply with `manage.py migrate`.
3. **Rewrite bulk-upsert crons** to use the existing
   `@scheduled_job(emits='verb.name')` decorator from `keel.scheduling` and return
   a structured dict from `handle()` (see `keel.activity.services.record_system_event`).
   Bounty's `sync_federal_grants` is the reference consumer.
4. **Note:** `keel_site/dashboard.py:76-82` queries `AuditLog.objects.filter(action__in=['login_failed', 'security_event'])`
   for a "security events this week" stat. Those queries now return 0 since no
   new rows of those action values can be written. UI fix is part of the Phase 4A
   `/ops/` redesign (separate session), not this release.

## 0.47.2 — 2026-05-20

**Fix `_fan_out` calling `notify()` with kwargs that don't exist.** Notification
fan-out from `record_activity()` silently failed for every workflow transition
in v0.47.0 / v0.47.1. `keel.activity.dispatch._fan_out` called
`notify(user=..., notification_type=..., label=..., activity=...)`, but the
real signature is `notify(event=..., recipients=..., title=..., link=...)`.
Both the primary call and the TypeError fallback used the wrong kwargs, so
every call raised `TypeError` and was swallowed by the outer `except Exception`
— no notifications fired from any product since v0.47.0.

### Fixed
- `keel.activity.dispatch._fan_out` now calls `notify()` with `event=`,
  `recipients=[user]`, `title=activity.source_label`, `link=activity.deep_link`.
- Removed the stale `except TypeError` fallback — once the signature is right,
  TypeError is a programmer error, not a runtime branch.
- Dropped the `activity=activity` kwarg; `notify()` doesn't support
  `activity_ref` population. Tracked as a follow-up.

### Added
- `keel/activity/tests/test_dispatch.py` — regression coverage for the call
  shape, the loop-per-user behavior, and the swallow-exceptions contract.

## 0.45.0 — 2026-05-16

**Fix the ops canary `is_staff` leak suite-wide.** The historical gate
(`{% if user.is_staff and canary %}` on dashboards, `@staff_member_required`
on `/api/v1/metrics/`) was too loose: `seed_keel_users` force-sets
`is_staff=True` on every demo user so the Django admin works for every
role flavor, which meant every demo agency_admin / analyst / reviewer
saw ops infrastructure on their dashboard. Per the suite role rule, only
Django superuser or product `system_admin` should bypass admin-only UI.

### Added
- `keel.ops.canary.user_can_view_canary(user)` — single helper that
  resolves `KEEL_PRODUCT_CODE` and checks for superuser or
  `system_admin` `ProductAccess`. Re-exported from `keel.ops`.

### Changed
- `keel.ops.views.canary_view` — session-auth fallback now calls
  `user_can_view_canary` and returns `HttpResponseForbidden` when
  denied, instead of `@staff_member_required` which redirected to
  admin login. Bearer-token path (`KEEL_METRICS_TOKEN`) unchanged.
- `keel/CLAUDE.md` "Ops canary" section — documents the helper, the
  `{% if canary %}` template pattern, and the demo `is_staff` rationale.

### Migration for consumers
Helm and Lookout are the only adopters today. Both update to gate on
`user_can_view_canary(user)` in the dashboard view and drop `user.is_staff`
from the template. Future adopters: gate the view (set `canary` in context
only when the helper returns True) and keep the template dumb (`{% if canary %}`).

## 0.44.1 — 2026-05-16

**Post-/review hardening of Wave 1 batch 1.** Codex adversarial review surfaced
seven findings against the 0.40.2 / 0.41.1 / 0.41.2 / 0.44.0 commits (this
session's Wave 0 + Wave 1 batch 1 work). Two AUTO-FIXED in template behavior;
three became durable docstring/CLAUDE.md updates; one (visibility-contract
docstring tightening on three templates) was applied per user choice on the
metadata-leak finding; one (`render_for` target removal) skipped after audit
confirmed no known consumers.

### Fixed
- `quick_info.html` extra_fields used `|default:"—"` which corrupts valid
  falsey values (`0`, `False`, empty string). Switched to `|default_if_none:"—"`
  so only `None` collapses to the dash. Caught by Codex.
- `workflow_transitions.html` docstring told callers to compute transitions via
  `entity.WORKFLOW.get_available_transitions(user)` — but that's the engine's
  signature which takes `current_status` first, not `user`. Following the docstring
  would silently produce no workflow buttons. Corrected to point at the mixin
  method `entity.get_available_transitions(user)`. Caught by Codex.

### Documentation
- `keel/activity/models.py` `render_for` docstring now clarifies that
  `select_related('target_ct')` on the queryset (as `activity_panel` does) only
  avoids the ContentType lookup; it does NOT prefetch the target object.
  Subclasses that re-expose `self.target` need Django 4.2+ `GenericPrefetch` for
  true zero-N+1 behavior. Caught by Codex.
- `keel/CLAUDE.md` "Keel Integration (Minimum Required)" now explicitly lists
  `django.contrib.humanize` as a required `INSTALLED_APPS` entry. Shared keel
  templates have always `{% load humanize %}` but the convention was implicit.
  Adopting the new collaboration_panel will crash with `TemplateSyntaxError`
  in any product that doesn't have it. Caught by Codex.
- `keel/CLAUDE.md` "Object-scoped roles" section now extends the obj= contract:
  subclasses of `WorkflowEngine` that override `get_available_transitions` or
  `can_transition` MUST accept `obj=None`. The existing rule only covered
  `_user_has_role`. None of the current product engines override these methods
  (verified), but the contract change in 0.40.2 deserves documentation.

### Known issue (deferred — user decision pending)
- `comment_section.html`, `attachment_list.html`, and `collaboration_panel.html`'s
  collapsed-mode summary all show counts (`{{ comments|length }}` etc.) computed
  against the INPUT queryset, BEFORE the per-row internal-visibility guard runs.
  If a caller forgets view-level filtering, non-staff users don't see internal
  row contents but they DO see "Comments (5)" when only 3 are visible — a
  metadata leak. The defensive filter was designed as second-line defense; the
  primary contract is caller-side filtering. Fix options under discussion: (a)
  drop the count badge entirely, (b) require optional `total_count` kwarg, (c)
  document the contract more aggressively in template comments. Caught by Codex.

## 0.44.0 — 2026-05-15

**Wave 1 (collaboration-panel) batch 1.** The orchestrator + the two
missing sub-includes ship. Wave 2 (Yeoman adoption) can now consume
this in its detail page.

### Added
- `keel/core/templates/keel/components/collaboration_panel.html` — the
  Wave 1 orchestrator. Composes five existing keel/components/ sub-includes
  in fixed order: claim_row → collaborator_list → comment_section →
  workflow_transitions → attachment_list. Sub-sections opt out by
  omitting their data kwarg (e.g. don't pass `notes` to skip the
  discussion section). Supports `collapsed=True` for the Admiralty
  carve-out: wraps the whole panel in a `<details>` element with a
  single-line summary showing claim state + member/note/file counts.
- `keel/core/templates/keel/components/attachment_list.html` — renders
  an `AbstractAttachment` queryset with Manifest-signed badge,
  internal-visibility defensive filter, optional upload form.
- `keel/core/templates/keel/components/quick_info.html` — right-rail
  sidebar metadata card (status / claimant / principal / timestamps +
  caller-supplied extra_fields). Matches the Yeoman canonical detail
  page Quick Info pattern.
- `tests/test_collaboration_panel.py` — 15 render tests: 6 for
  attachment_list (Manifest badge, internal-row visibility, empty state),
  3 for quick_info (rows, skip-missing, extra_fields), 6 for the
  orchestrator (all-sections render, claim-row toggle, sub-section
  opt-out, collapsed mode).

### Fixed
- `keel_site/settings.py` adds `django.contrib.humanize` to
  `INSTALLED_APPS`. Production keel templates (`comment_section.html`,
  `collaborator_list.html`, and the new Wave 1 components) have always
  used `{% load humanize %}` for `naturaltime` filters; the test settings
  never installed it, which silently made those templates untestable.
  Discovered when the Wave 1 render tests first failed. Tests for the
  defensive `is_internal` filter shipped in 0.40.2 can now actually run.

### Still deferred into a Wave 1 batch 2
- `{% collaboration_panel object %}` template tag with
  `get_collaboration_panel_spec(obj, request)` resolver contract (the
  DX-phase recommendation — replaces the 6-kwarg include API). Current
  batch ships the include-based contract; the tag wraps it once Wave 2
  validates real consumption patterns.
- `python manage.py preview_collaboration_panel` management command —
  the simplest valuable form is one that takes `--product <name> --pk <id>`
  and renders that product's actual entity. That requires Wave 2 to ship
  first so there's a real product wired against the panel.

## 0.43.0 — 2026-05-14

**Retry command for failed cross-product mention dispatches.** New
`python manage.py retry_failed_mention_deliveries` walks
`MentionDelivery` rows with `peer_status='failed'` and replays the
Beacon POST. Beacon-side `(contact_slug, source_url)` idempotency
keys keep retries safe — successes on the original attempt that
just dropped the response can't double-write the provenance row.

Intended as a daily cron after restoring Beacon connectivity, or as
an on-demand admin tool. Safe to run repeatedly: no side effects on
already-OK or already-gone rows.

### Added
- `keel.mentions.management.commands.retry_failed_mention_deliveries`
  — the new mgmt command. Flags: `--limit N` (default 100), `--dry-run`,
  `--include-gone` (also retry 410 rows; default skips them).
- 10 new tests in `tests/test_mentions_retry_command.py` pinning every
  branch of the command: unconfigured Beacon (no-op), no failed rows
  (no-op), success path (peer_status → ok), failure path (peer_error
  refreshed), 410 path (peer_status → gone), skip-ok-rows, default
  skip-gone vs `--include-gone` opt-in, dry-run sends zero requests,
  missing source note silently skipped, `--limit` caps the batch size.

## 0.42.1 — 2026-05-14

**Fix:** `MentionDelivery` CheckConstraint used the deprecated
`check=` kwarg (removed in Django 5.1). Renamed to `condition=`. The
generated migration already uses `condition=`; the model class
matched after this fix. Caught by a Railway deploy failure on
`harbor-demo` (5.1+ runtime).

## 0.42.0 — 2026-05-14

**Suite-wide `@`-mentions on internal notes.** New `keel.mentions` module
adds the picker, parser, dispatch, and a polymorphic `MentionDelivery`
idempotency ledger. Typing `@username` in any note notifies the named
DockLabs user (in-app + email via `keel.notifications`); typing
`@beacon:<contact-uuid>` best-effort POSTs to Beacon's new
`/api/v1/intake/contact-mentions/` endpoint which appends a `Note` +
`ContactMentionProvenance` row to that contact's record (one-way
provenance — the external person is not notified).

Coordinated rollout across the suite: Beacon receiver in beacon#44;
full Harbor / Bounty / Helm / Yeoman wiring on the note model in
their feat/mentions PRs; infrastructure-only registration on
Admiralty / Lookout / Manifest / Purser (they get the picker
endpoint but have no `AbstractInternalNote` subclass to consume it).

### Added
- `keel.mentions` — new Django app. Public API re-exported at the
  package root: `MentionableTextarea`, `MentionFormMixin`,
  `MentionDelivery`, `parse_mentions`, `resolve_users`,
  `resolve_contacts`. See `keel/mentions/README.md` for the 5-step
  per-product integration template.
- `AbstractInternalNote.mentions` — new `ManyToManyField` to
  `AUTH_USER_MODEL`. Inherited by every concrete subclass. Each
  consuming product runs `makemigrations` + `migrate` in the same
  PR as the keel pin bump — lockstep rollout enforced by the
  `mentions.W003` system check.
- `MentionDelivery` polymorphic model with partial `UniqueConstraint`s
  per recipient kind (`keel_user` vs `beacon_contact`) and a
  `CheckConstraint` enforcing exactly one shape per row. The
  constraints are the real idempotency primitive: re-saving a note
  never double-notifies or double-writes to Beacon.
- Three Django system checks (`mentions.W001`/`W002`/`W003`) plus a
  `python manage.py check_mentions_wiring` audit command that kill
  the four silent-no-op failure modes (forgot INSTALLED_APPS, URL
  include, widget swap, or migration).
- `keel.mentions.helm_inbox.build_inbox_items(user)` — Helm
  cross-product surface. Wraps into a product's existing
  `/api/v1/helm-feed/inbox/` so the Helm aggregator picks up unread
  user mentions. User mentions only; Beacon contacts are not Helm
  users.
- 38 new tests across 5 files (parser, beacon client, model
  constraints, view, helm_inbox).

### Security notes
- The autocomplete endpoint requires `q.length >= 2`, audit-logs
  each query, and does not return `email`. Within-org user
  enumeration is named-and-accepted as residual for v1.
- Beacon's `excerpt[:500]` is sent raw across the product boundary.
  Notes containing secrets pasted into a comment will reach Beacon's
  contact record. Consumers needing redaction must apply it before
  save.

## 0.41.2 — 2026-05-14

**Wave 0 effective close.** Helm-pioneered claim banner + workflow transitions
templates promoted into `keel/components/` as parameterized, suite-shared
partials. Helm's own templates are unchanged — Wave 4 (Helm panel adoption)
migrates Helm to consume the keel versions.

Wave 0 items (f) `preview_collaboration_panel` management command and (h)
"final Wave 0 version bump" are deferred into Wave 1: (f) has nothing to
preview until Wave 1 ships the panel orchestrator, and with (f) bundled
there's no separate Wave 0 closeout version to tag. Consumers needing
Wave 0's fixes should pin `v0.41.2` or later.

### Added
- `keel/core/templates/keel/components/claim_row.html` — parameterized
  version of Helm's `_claim_banner.html`. Accepts `active_assignment`,
  `is_archived`, `claim_action` (pre-resolved URL string from caller),
  and `entity_label` (display word — defaults to "record" so the
  component is safe without it). Renders empty when claimed / archived
  / no claim URL.
- `keel/core/templates/keel/components/workflow_transitions.html` —
  parameterized version of Helm's `_project_transition_controls.html`.
  Accepts `available_transitions` (caller filters via
  `WorkflowModelMixin.get_available_transitions` — which now forwards
  `obj=self` per 0.40.2) and `transition_action` (pre-resolved URL).
  Behaviorally identical to Helm's inline-text-input version; the
  modal-vs-inline refactor for comment-required transitions
  (Phase 2 Design finding) is queued for Wave 1.
- `tests/test_claim_row_workflow_transitions.py` — 9 render tests
  pinning the public contract: render-when-empty-state-applies,
  entity_label fallback, no-form-action-without-URL footgun, etc.

### Audited
- **`AbstractActivity.visible_to` is implemented in 9/9 products.** The
  Phase 3 Eng review's E11 finding ("activity panel renders silently
  empty on products without `visible_to` — list per-product status,
  ship stubs where missing") turned out to be unfounded: every product
  (admiralty, beacon, bounty, harbor, helm, lookout, manifest, purser,
  yeoman) already has a per-product `visible_to` override. No stubs
  needed. Audit recorded in `docs/design/collaboration-panel-2026-05.md`.

## 0.41.1 — 2026-05-14

**Wave 0 (collaboration-panel) hardening, batch 2.** Performance fix for the
activity panel + durable documentation for the suite-wide collaboration-panel
rollout. Bumped to 0.41.1 because `0.42.0` (`add2c43` — `KEEL_PRODUCT_NAME` /
`KEEL_PRODUCT_CODE` split) shipped between Wave 0 batch 1 and batch 2 on the
same day.

### Fixed
- **`AbstractActivity.render_for` no longer dereferences `target`** — the
  bundled `keel/activity/_panel.html` partial never read it, but the
  per-row GenericForeignKey lookup turned a 15-row activity panel render
  into 15 extra ContentType + model queries (N+1). Subclasses that need
  `target` in their own rendering must override `render_for` and prefetch
  `target_ct`. (Both Eng review voices flagged independently.)
- **`activity_panel` template tag adds `target_ct` to `select_related`** —
  defensive even though base `render_for` no longer returns target; keeps
  the abstraction safe for product overrides.

### Added
- `keel/docs/design/collaboration-panel-2026-05.md` — durable operating
  manual for the suite-wide collaboration-panel rollout. Discoverable by
  future engineers AND AI agents (the source plan lives in Dan's personal
  `~/.claude/plans/` directory and isn't checked into any product repo).
- `keel/CHANGELOG.md` (this file) — per the DX review finding that 8 waves
  of keel changes need release notes for consumers to know what changed.
- `tests/test_activity_render_for_no_target.py` — pins the contract: default
  `render_for` does NOT include `target`. Failure mode of the regression
  it guards against is silent (extra DB queries), so the test exists to
  catch future reverts.

## 0.40.2 — 2026-05-14

**Wave 0 (collaboration-panel) hardening, batch 1.** Two critical security
boundary fixes surfaced by the `/autoplan` Run 2 dual-voice review of the
suite-wide collaboration panel plan.

### Fixed
- **`WorkflowModelMixin.get_available_transitions` and `can_transition`
  now forward `obj=self` to the engine** (`keel/core/models.py:293,301`).
  Documented contract in `keel/CLAUDE.md` "Object-scoped roles" section
  requires forwarding; the mixin had been dropping `obj` silently, breaking
  per-record role checks for any product with object-scoped roles (Helm's
  `'lead'` against `ProjectCollaborator` is the canonical case). Result of
  the bug: workflow buttons could render to the wrong users. `transition()`
  was unaffected — it passes `self` positionally via `execute(obj, …)`.
- **`comment_section.html` adds per-row defensive `is_internal` filter**
  (`{% if not comment.is_internal or request.user.is_staff %}`). Callers
  SHOULD still pre-filter (count badge + empty state reflect input
  queryset), but the template now hides internal-flagged rows from
  non-staff users at render time as defense-in-depth. Safe default if
  `request` is missing from context (`request.user.is_staff` resolves False,
  internal rows hidden).

### Added
- `tests/test_workflow_mixin_obj_forwarding.py` — regression test pinning
  the `obj=` forwarding contract. Constructs a fake `ObjectScopedEngine`
  where `'lead'` resolves to `obj.lead is user`; verifies one user sees
  different available transitions on two model instances. Test cannot
  pass without the mixin forwarding `obj`.

### See also
- Design doc: `docs/design/collaboration-panel-2026-05.md`
- Source plan (Dan's working copy): `~/.claude/plans/can-we-do-a-melodic-hippo.md`
