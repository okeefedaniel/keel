# DockLabs Engineering Principles

These principles ensure consistency across the DockLabs suite (Admiralty, Beacon, Bounty, Harbor, Helm, Lookout, Manifest, Purser, Yeoman). When working on any product, verify compliance and flag deviations.

## Session & Machine Context

### How Claude accesses this codebase
- **Claude Code** (run from Mac mini or laptop): Has full filesystem access to `/Users/dok/Code/CT/`. Use this for all code reading, editing, and terminal commands.
- **claude.ai chat interface**: The `bash_tool` runs in a remote sandboxed container — it has NO access to the local filesystem regardless of which physical machine Dan is using. SSH from that container to the Mac mini is blocked by egress restrictions.

### Machine setup
- **Mac mini (dispatch)**: M4 Pro, Tailscale IP `100.122.119.51`, SSH alias `macmini`, user `dok`. Primary dev machine. All DockLabs repos at `/Users/dok/Code/CT/`.
- **Laptop**: Also has the repos, synced via GitHub. Either machine may be the source of a claude.ai message.
- **Code is synced via GitHub** — the canonical source is always the same. There is no meaningful difference between "macmini code" and "laptop code" as long as both are up to date.

### What Claude should do at the start of each session
1. **Do not assume bash_tool works on the local machine** — it never does in claude.ai.
2. **Ask Dan to confirm the session type** if it's ambiguous whether he's in Claude Code or claude.ai chat, since capabilities differ significantly.
3. **When in Claude Code**: read `keel/CLAUDE.md` and relevant app `CLAUDE.md` files before responding to code questions.
4. **When in claude.ai chat**: work from memory/context; ask Dan to paste files or use `git show` output if code review is needed.

## Deployment Flexibility — Solo, Partial, or Full Suite

**Core principle:** Every DockLabs product MUST be deployable in any combination — standalone (one product, no peers), partial (a subset like Harbor + Beacon), or full suite (all 9 products + Helm + Keel). A customer buying only Harbor gets a fully functional Harbor. A customer adding Beacon later gets the cross-product features automatically. No feature should hard-require a peer product to be deployed.

### What this means in practice

1. **Every cross-product dependency is optional.** Environment variables that reference peer products (e.g. `BEACON_INTAKE_URL`, `HELM_FEED_API_KEY`) must be optional. Code paths that call peers must wrap the call in a try/except or pre-check and gracefully no-op when the env var is unset.
2. **Gate UI, not just wire calls.** Cross-product action controls (e.g., "Add to Beacon" buttons, fleet switcher entries, Helm feed cards) must be HIDDEN when the peer isn't configured. Don't render a button that silently no-ops or 404s. Use an `is_available()` helper per integration.
3. **Fleet switcher is dynamic.** `KEEL_FLEET_PRODUCTS` is the full list, but the template filters it to "only products this customer has deployed" based on env-var presence. A Harbor-only customer sees no fleet switcher (or just Harbor).
4. **Standalone auth fallback.** Every product must support local auth + direct Microsoft SSO when `KEEL_OIDC_CLIENT_ID` is unset. `AutoOIDCLoginMiddleware` only intercepts when OIDC is configured. Login templates show the right buttons based on what's available.
5. **Standalone database.** No cross-product foreign keys. All cross-product references are string slugs + URLs (see "Cross-Product Linkage" below). A product deployed alone has no cross-product rows. This rule is about coupling *between products*, not about how many customers one product's database holds: a product database is shared by many tenants by default and dedicated to one on request (see "Tenancy" below). The tenant key on a product's own rows is a local foreign key inside that product's database, so it does not break this rule.
6. **Suite-mode features are additive.** FOIA export to Admiralty, Helm feed publishing, Yeoman-to-Beacon contact creation, etc. all enrich the experience when peers exist but cause zero degradation when they don't.
7. **Shared CSS/design system ships with every product.** The `keel` pip package carries shared CSS, fonts, and components. Every product consuming keel gets the full design system, whether it's deployed alone or with 8 peers. No customer is stuck on a stripped-down visual.
8. **Demo mode works for any subset.** `DEMO_MODE=true` must seed the product's own demo data without requiring peer products. `seed_keel_users` reads from the local `PRODUCT_ROLES` entry for that product only.

### Testing standalone-ness

Before any feature ships that adds cross-product integration, verify:
- [ ] Product boots with peer env vars unset
- [ ] UI renders without peer-dependent controls
- [ ] No 500s, no silent no-op buttons, no broken links in the rendered HTML
- [ ] `DEMO_MODE=true` seeds work without peer products

**Why:** Selling DockLabs to agencies means different customers need different subsets. A CT-only agency buys Harbor + Admiralty. A larger customer takes the full suite. A pilot might start with just Beacon. Architectural decisions that assume "all 9 are always deployed" break the sales motion and force redeployment churn every time a customer adds a product. Standalone-ness is a product requirement, not an engineering nicety.

**How this relates to tenancy.** Deployment Flexibility answers "which products does a deployment contain?". Tenancy (next section) answers "which customers does a deployment contain?". They are independent axes: any subset of products can be deployed for a shared pool of customers or for one customer alone.

## Tenancy — shared by default, dedicated on request

**Core principle:** The tenant — the customer organization, `keel_accounts.Organization` — is the ONLY isolation boundary in the suite. Every customer-owned row belongs to exactly one tenant, and no request, job, feed, export, cache entry, file path or AI prompt may carry one tenant's data to another. Customers share a deployment by default. A customer that requires it gets a dedicated deployment. **Both run the identical release**: same repository, same commit, same keel tag, same code paths. A dedicated deployment is a shared pool that happens to hold one tenant.

> **Status — read this before relying on the section.** This is the standard for all new work as of 2026-12-21. **It is not yet implemented.** As of keel v0.58.3 no product table carries a tenant key, no product reads the user's organization, nothing is enforced by the database, and Keel's own administrative and aggregation surfaces are not yet scoped by organization. Every production database today holds one customer, and that is the only reason data is separate. **Do not put a second customer into an existing database, and do not describe the suite to anyone as multi-tenant or tenant-isolated, until the product in question has passed the gates below.** Architecture, per-product gaps and the phased plan live in [`docs/TENANCY.md`](docs/TENANCY.md). Each item below is tagged **[standard]** (binding on new code now) or **[planned]** (the mechanism does not exist yet; build toward it, do not assume it).

### What this means in practice

1. **One tenant concept, suite-wide. [standard]** The tenant is `keel_accounts.Organization`. Do not introduce another model called "tenant", "customer", "account" or "workspace" in any product. Divisions *inside* a tenant — an `Agency`, Beacon's agency/quasi zones, per-record collaborators — are visibility rules applied after tenant isolation, never instead of it. Beacon's existing `core.Tenant` predates this rule and models a party within one customer; do not extend it.
2. **Every model declares what it is. [standard for new models; system check planned]** A model is exactly one of:
   - **tenant-owned** — the default. Carries a required `tenant` foreign key to `Organization`.
   - **reference** — public or vendor data every tenant may read and none may write (federal opportunities, bills, NAICS codes).
   - **platform** — operational tables with no customer content (job runs, sessions, migrations).
   - **identity** — users, organizations, product access.

   If you cannot say which one a new model is, it is tenant-owned.
3. **Nothing customer-owned is global. [standard]** No global tag lists, company lists, groups, settings rows or branding rows. Uniqueness on a tenant-owned model is always per tenant: `UniqueConstraint(fields=['tenant', 'slug'])`, never `unique=True` on a customer-supplied or customer-visible value. Singletons (`pk=1`) become one row per tenant. Human-readable sequence numbers (request numbers, award numbers) are unique per tenant.
4. **Scoping is automatic and fails closed. [planned — `keel.tenancy`]** Tenant-owned models will inherit a keel base class whose default manager filters by the current tenant and raises when there is none. Until it ships, new code that reads tenant-owned data filters by the user's organization explicitly. A query that returns "everything" when the tenant is unknown is a bug, including for staff users with no organization or agency set.
5. **The database is the backstop. [planned]** PostgreSQL row-level security on every tenant-owned table, keyed on a per-request connection setting, forced for the table owner, with the application connecting as a role that cannot bypass it. Application-level scoping alone is not sufficient: raw SQL (`keel.search`), Django admin, management commands and background threads do not pass through a view's `get_queryset`.
6. **The tenant is resolved once per request, from a trusted source. [planned]** For a signed-in user it is the organization in the token Keel signs. For pages with no signed-in user it is the hostname or a tenant slug in the URL. For tokens, webhooks and inbound mail it is derived from the record the token names. Never from a request parameter the caller controls on its own, and never "the first active agency". If two sources disagree, refuse the request.
7. **`system_admin` is an administrator of one tenant. [standard for new code; existing bypasses to be narrowed]** The role-hierarchy rule under Authentication & Identity ("only `system_admin` bypasses per-record ACL") means *within the user's tenant*. Only a Django superuser may act across tenants, by explicitly choosing a tenant to act as, and each such switch is written to the audit log.
8. **Work that runs without a user names its tenant. [standard]** Scheduled commands, background threads, signal handlers and data migrations either run for one named tenant or loop over tenants one at a time. A command that computes, emails or exports across all tenants in one pass is a cross-tenant leak waiting for the second customer.
9. **Every egress surface is in scope. [standard]** HTML views, DRF `/api/v1/`, helm-feed, helm-inbox, audit-feed, activity-feed, search and typeahead, FOIA export, comms threads, notifications (including role-based recipient fan-out), calendar and iCal, Django admin, file and media URLs, cache keys, and AI prompts and their cached output. A change that adds or alters any of these must say how it is tenant-scoped.
10. **Service-to-service calls carry the tenant. [planned]** Helm, Keel's aggregators and cross-product intake will present a token that names the tenant, and the receiving product will scope to it. Until then, aggregate feeds are per-deployment, which is correct only while a deployment holds one tenant. Do not add new suite-wide shared secrets; prefer per-product keys (`HELM_FEED_API_KEYS`).
11. **Files, caches and keys are per tenant. [standard for new code]** Upload paths and cache keys for tenant-owned data begin with the tenant. Per-tenant encryption keys are an aspiration, not a current capability — do not promise them.
12. **A tenant is a unit. [planned]** One tenant's rows and files must be exportable, importable and deletable without touching another's. This is how a customer moves between the shared pool and a dedicated deployment, and how offboarding is honoured. Prefer UUID primary keys on tenant-owned models so rows can move between databases.
13. **Dedicated is configuration, not code. [standard]** No `if dedicated:` branches, no per-customer forks, no per-customer settings modules. A dedicated deployment differs from the shared pool only in environment variables, its database, and the single `Organization` row it contains. Row-level security stays on. A fork of a product repository for one customer violates this rule.
14. **Standalone and demo are tenants too. [standard]** A standalone single-product deployment has exactly one tenant, named by configuration. A demo deployment seeds named demo tenants. Neither is exempt from carrying the tenant key.

### Tenancy checklist

Before any change that adds a model, a query surface or a background job ships, verify:
- [ ] Each new model is declared tenant-owned, reference, platform or identity, and tenant-owned models carry the tenant key
- [ ] No new `unique=True` or global `UniqueConstraint` on a tenant-owned model; no new singleton row
- [ ] Every new read path is scoped by tenant and returns nothing (or refuses) when the tenant is unknown
- [ ] New feeds, exports, search indexes, notifications and AI prompts cannot include another tenant's rows
- [ ] New cache keys and upload paths include the tenant
- [ ] New management commands and background work name a tenant or iterate tenants
- [ ] No new suite-wide shared secret, and no new code path that behaves differently for a dedicated customer
- [ ] Data migrations that assign a tenant are idempotent, never guess the tenant, and stop with an error when it is ambiguous (see "Data Patterns")
- [ ] Once `keel.tenancy` ships: the two-tenant leak test covers the new surface

**Why:** DockLabs was built for one customer, and separation today is an accident of deployment: each database holds one customer's data. The next customer changes that. Isolation by convention fails one unscoped query at a time — a 2026-06 internal audit of one product's record-visibility boundary found it holding in every HTML view and missing on the machine-facing surfaces nobody re-checked. Making the tenant the single boundary, enforced by the database as well as by the application, means a missed filter returns nothing instead of another customer's records. Keeping dedicated deployments on the identical release means a customer who needs physical separation does not create a second product to maintain: every fix, every keel pin bump and every security patch reaches every customer through the same pipeline.

## Authentication & Identity

### Suite SSO — Keel as the OIDC Identity Provider (Phase 2b)

- **Keel is the canonical identity provider for the suite.** Users authenticate once against `https://keel.docklabs.ai` via OAuth2 / OpenID Connect, and each DockLabs product is a registered OIDC client. The old cookie-based cross-domain SSO (shared `SESSION_COOKIE_DOMAIN=.docklabs.ai`) was a stopgap and is being decommissioned.
- **Implementation:** Keel uses `django-oauth-toolkit>=2.4`. The IdP module lives at `keel/oidc/` and mounts under `/oauth/`:
  - `/oauth/authorize/` — authorization code flow with PKCE (S256)
  - `/oauth/token/` — token endpoint, 1h access / 14d refresh, rotation enabled
  - `/oauth/userinfo/`
  - `/oauth/.well-known/openid-configuration`
  - `/oauth/.well-known/jwks.json` (RS256 public key)
- **Required Keel env vars:**
  - `KEEL_OIDC_PRIVATE_KEY` — RSA 2048 PEM (generate with `openssl genrsa 2048`). Dev mode auto-generates an ephemeral key when `DEBUG=True`.
  - `KEEL_OIDC_ISSUER` — e.g. `https://keel.docklabs.ai`
- **Custom JWT claims.** `keel.oidc.validators.KeelOIDCValidator` emits a `product_access` claim that maps product codes to roles:
  ```json
  {"product_access": {"helm": "system_admin", "harbor": "analyst", ...}}
  ```
  plus `email`, `name`, `given_name`, `family_name`, `preferred_username`, `is_state_user`, `agency_abbr`. The `product_access` scope is declared in `OAUTH2_PROVIDER['SCOPES']`.
- **Products are OIDC clients** via `allauth.socialaccount.providers.openid_connect`. Each product's `settings.py` registers a provider under the `keel` provider_id when `KEEL_OIDC_CLIENT_ID` is set:
  ```python
  INSTALLED_APPS += ['allauth.socialaccount.providers.openid_connect']
  SOCIALACCOUNT_ADAPTER = 'keel.core.sso.KeelSocialAccountAdapter'
  SOCIALACCOUNT_LOGIN_ON_GET = True  # skip allauth's "Continue?" page
  if KEEL_OIDC_CLIENT_ID:
      SOCIALACCOUNT_PROVIDERS['openid_connect'] = {
          'APPS': [{
              'provider_id': 'keel',
              'name': 'Sign in with DockLabs',
              'client_id': KEEL_OIDC_CLIENT_ID,
              'secret': KEEL_OIDC_CLIENT_SECRET,
              'settings': {
                  'server_url': f'{KEEL_OIDC_ISSUER}/oauth/.well-known/openid-configuration',
                  'token_auth_method': 'client_secret_post',
                  'oauth_pkce_enabled': True,  # Keel requires PKCE
              },
          }],
      }
  ```
- **Per-product Railway env vars:** `KEEL_OIDC_CLIENT_ID`, `KEEL_OIDC_CLIENT_SECRET`, `KEEL_OIDC_ISSUER`. Unset the first two to fall back to local auth + direct Microsoft SSO (standalone mode still works for dev).
- **Registering a new product as an OIDC client:** run a Django shell against the Keel DB and create an `oauth2_provider.models.Application` with `client_type=confidential`, `authorization_grant_type=authorization-code`, `algorithm=RS256`, `skip_authorization=True`, and `redirect_uris=https://<host>/accounts/oidc/keel/login/callback/`. Set `client_id` and `client_secret` explicitly before `.save()` so you can capture the cleartext — allauth hashes `client_secret` on save. Yeoman uses `/auth/` instead of `/accounts/`, so its redirect is `https://yeoman.docklabs.ai/auth/oidc/keel/login/callback/`.
- **Session claim handoff.** `KeelSocialAccountAdapter.pre_social_login` stashes the claims into `request.session['keel_oidc_claims']` so `ProductAccessMiddleware` reads the per-product role from the claim instead of hitting the DB. `save_user` / returning-user branches also mirror the full `product_access` dict into `ProductAccess` rows so Keel-admin role changes propagate to products on the next login.
- **Extracting OIDC claims.** allauth nests them under `extra_data['userinfo']` and `extra_data['id_token']` (NOT the top level). Use `keel.core.sso._extract_keel_claims()` which prefers userinfo, falls back to id_token, and merges `product_access` from the signed token when userinfo is missing it.
- **Login card buttons.** Every product's shared `keel/login_card.html` shows **both** "Sign in with DockLabs" (Keel OIDC) and "Sign in with Microsoft" (direct Entra) when configured. The context processor `keel.core.context_processors.site_context` injects `keel_login_url` via `reverse('openid_connect_login', {'provider_id': 'keel'})` — do NOT use the provider registry, it's unreliable for dynamic OIDC apps in allauth 65.
- **`oidc_claim_scope` mapping is REQUIRED for custom claims.** django-oauth-toolkit's `OAuth2Validator.get_oidc_claims` filters every claim through `oidc_claim_scope`: a claim is only included in the issued ID token when the scope it maps to is present in the client's requested scopes. The base mapping only covers standard OIDC profile/email/address/phone claims. `KeelOIDCValidator` extends it to register `product_access`, `is_state_user`, and `agency_abbr` under the `product_access` scope. **If you add a new custom claim, you MUST add it to `oidc_claim_scope` on the validator class, or it will be silently stripped from every token.**
- **Adding a new `ProductAccess` field that should reach products: use `SYNCED_FIELDS` (keel ≥ 0.38.0).** `keel.accounts.models.SYNCED_FIELDS` is the single source of truth for which `ProductAccess` fields cross the OIDC boundary. Append a `SyncedField(field, claim, shape)` entry, add the matching claim name to `DOCKLABS_CUSTOM_CLAIMS` and `oidc_claim_scope`, and both the validator's `get_additional_claims` and the SSO adapter's `_mirror_product_access` pick it up automatically. The boot-time check `KeelOIDCValidator.validate_claim_scope` raises `ImproperlyConfigured` at app start naming any unwired field. Use `shape='dict'` for string-valued fields (emit `{code: value}`, e.g. `role` → `product_access`) and `shape='list'` for booleans (emit `[codes where flag is True]`, e.g. `is_beta_tester` → `beta_products`). Pre-existing claims that have computed semantics (e.g. `ai_enabled_products` is org-sub × per-user intersection) pass a `builder=` callable that overrides the default per-user query. The mechanism exists because `is_beta_tester` shipped between v0.34 and v0.36 with the model field and `Invitation.accept` wired up but the OIDC boundary entirely missing — the flag had zero observable effect on any product for months before someone noticed.
- **Products MUST request the `product_access` scope.** Each product's openid_connect APP settings must include `'scope': ['openid', 'email', 'profile', 'product_access']`. Without this, Keel scrubs the claim even though the validator returns it.
- **`dokadmin`** on Keel is the canonical superuser with `system_admin` `ProductAccess` for all 10 products. Email is `dok@dok.net`. Keel uses Django's native auth (username/password), not allauth — there's no Microsoft SSO on Keel itself. Products link to the local `dokadmin` user via `preferred_username` from the JWT (see adapter notes below), not by email.
- **User linking uses `preferred_username` first, email second.** `KeelSocialAccountAdapter.pre_social_login` matches the JWT's `preferred_username` claim against the local DB's `username` field FIRST, then falls back to email. This prevents the "zombie dan/dan2/dan3" pattern where allauth creates a new user from `given_name`+`family_name` when email doesn't match a legacy account. `populate_user` also unconditionally sets `user.username = preferred_username` from the JWT, overriding allauth's default name-derived username.
- **`AutoOIDCLoginMiddleware`** intercepts unauthenticated GET/HEAD requests to `/accounts/login/` (or `/auth/login/`) carrying a `?next=` query param and 302s them into the Keel OIDC flow. This makes fleet-switcher navigation seamless: clicking Harbor from Helm bounces through Keel's `/oauth/authorize/` (which already has a session) and lands on Harbor's dashboard without showing a login form. Direct visits to `/accounts/login/` without `?next=` still render the form. Active only when `KEEL_OIDC_CLIENT_ID` is set; respects `DEMO_MODE` (demo instances skip auto-OIDC).
- **`SuiteLogoutView`** chains product logout through Keel's `/suite/logout/` endpoint so the IdP session is also cleared. Accepts both GET and POST (Django 5's LogoutView requires POST by default, but users need a way to break out of stale sessions via link click). Demo instances chain through `demo-keel.docklabs.ai` automatically based on the Host header.
- **Message suppression.** `KeelAccountAdapter.add_message` suppresses "Successfully signed in as X" and "Signed out" toasts suite-wide — SSO users don't need to see these on every product switch. Suppression works by both template path (`SUPPRESSED_MESSAGE_TEMPLATES`) and rendered text substring (`SUPPRESSED_MESSAGE_SUBSTRINGS`). If allauth changes its message path in a future version, the substring filter catches it.

### Keel as an MCP authorization server (keel ≥ the release carrying `register_mcp_client`)

A product may expose a remote MCP server (Helm's `/mcp/` is the first) that an MCP host such as Claude connects to on a user's behalf. The product is the OAuth **resource server**; Keel is the **authorization server**.

- **Discovery is at the origin root.** Keel's issuer has no path, so MCP clients fetch `/.well-known/oauth-authorization-server` (or `/.well-known/openid-configuration`). Both are mounted in `keel_site/urls.py`; do not remove them, and do not change `OIDC_ISS_ENDPOINT` to a path-ful value.
- **The MCP host is a public client** created with `python manage.py register_mcp_client` (PKCE, no secret, consent screen shown). Never set `skip_authorization=True` on it — that flag is for the suite's own first-party product clients.
- **Tokens are audience-bound (RFC 8707).** The client sends `resource=<the MCP endpoint URL>`; the toolkit stores it on the grant and token. The resource server validates by calling `POST /oauth/introspect/` with its own OIDC client credentials (HTTP Basic) and MUST require `active`, its own URL in `aud`, and its scope (`helm.tasks`). A suite-product login token has no `aud` and must be rejected.
- **`sub` in the introspection response is the KeelUser pk** — resolve it with `keel.feed.views.resolve_user_from_sub`.
- **A new MCP surface needs its own scope** in `OAUTH2_PROVIDER['SCOPES']`; do not reuse `helm.tasks`.

### Core identity rules (apply in all modes)

- **KeelUser is the canonical user model.** All products use `AUTH_USER_MODEL = 'keel_accounts.KeelUser'` with `keel.accounts.middleware.ProductAccessMiddleware`. All 9 products (including Admiralty) have been migrated.
- **SSO adapter:** Use `keel.core.sso.KeelAccountAdapter` and `keel.core.sso.KeelSocialAccountAdapter`. Do not create product-specific SSO adapters. `KeelAccountAdapter.get_login_redirect_url` resolves from `settings.LOGIN_REDIRECT_URL` (which MUST be `/dashboard/` — see Canonical URLs below). `KeelAccountAdapter.send_confirmation_mail` short-circuits when `keel_oidc_claims` is in the session so OIDC logins don't try to send a verification email.
- **Shared login form:** `keel.accounts.forms.LoginForm` provides a styled `AuthenticationForm` with "Username or email" / "Password" fields carrying `class="form-control"`. Every product's login URL wires this into the `authentication_form` kwarg so input fields render with Bootstrap styling. Do not fall back to Django's bare `AuthenticationForm` — the inputs render unstyled.
- **Shared auth templates:** Keel provides all auth templates in `keel/core/templates/account/` (login, signup, logout, password reset, email confirm, etc.). Products inherit these automatically via `APP_DIRS`. Product branding (icon, name, subtitle, demo mode) is driven entirely by `KEEL_PRODUCT_NAME`, `KEEL_PRODUCT_ICON`, `KEEL_PRODUCT_SUBTITLE` settings — do not create product-specific login pages.
- **Roles:** Define product-specific roles in `keel.accounts.ProductAccess`, not on the User model. `KeelUser.get_role_display()` humanizes the raw role string (e.g. `system_admin` → `System Admin`) using `ROLE_LABELS` with auto-title-case fallback. In `DEMO_MODE`, it prepends "Demo" (→ "Demo System Admin"). The shared sidebar calls `{{ user.get_role_display }}` — do not use `{{ user.role }}` directly in templates.
- **Role hierarchy — only `system_admin` bypasses per-record ACL.** `helm_admin`, `agency_admin`, and analogous per-product admin labels are BASELINE `ProductAccess` roles that grant entry to the product but do NOT, on their own, confer cross-project / cross-record visibility. Only `system_admin` (plus Django `is_superuser` / `is_staff`) bypasses per-project / per-record ACLs. Operationally privileged in-product actions (delete others' tasks, remove collaborators, bulk import) require Django staff or `system_admin`, not the per-product admin label. Helm's `tasks` ACL is the reference (see commit `27bbc38`, 2026-05-02 — `fix(tasks): scope helm_admin role to product access, not god mode`); products diverging from this contract should align with Helm. Note that the base `WorkflowEngine._user_has_role` still grants `agency_admin` a per-transition bypass for state machines — that's a separate, broader gate from per-record visibility, and product workflow subclasses should tighten it (as Helm's `ProjectWorkflowEngine` does) when records carry per-instance ACL. **The `system_admin` bypass is a bypass within the user's tenant, never across tenants** — see "Tenancy", item 7. Existing code grants it deployment-wide, which is equivalent only while a deployment holds one tenant.

**Why:** Split identity prevents cross-product SSO, complicates Helm's executive dashboard, and creates maintenance burden with N copies of auth logic. OIDC also eliminates the cookie-domain fragility that kept invalidating dokadmin sessions on every `SECRET_KEY` rotation.

### User Provisioning Rules

- **Three deployment modes.** `keel.core.utils.is_suite_mode()` is the canonical detector. Returns `True` only when `KEEL_OIDC_CLIENT_ID` is set AND `DEMO_MODE` is false. Use it before branching on deployment topology.
  - **Standalone** (`KEEL_OIDC_CLIENT_ID` unset): local signup works if `KEEL_ALLOW_SIGNUP=True`. Django admin user creation works normally. Users exist only in that product's DB.
  - **Suite** (suite_mode=True): **public signup is force-closed**, and **Django admin blocks "+ Add user"**. All user creation happens in Keel's admin, then OIDC auto-links on first SSO. A user created in an individual product admin under suite mode lives only in that product's DB, has no Keel `SocialAccount` link, and can never SSO — an invisible failure.
  - **Demo** (`DEMO_MODE=True`): signup + admin work regardless. Demo users are seeded via `seed_keel_users` with `set_unusable_password()` — login is exclusively via the one-click `demo_login_view` buttons (`/demo-login/`), never the standard auth form. See the **Demo authentication — passwordless contract** subsection in Demo Mode for the full contract.
- **`dokadmin` is the canonical bootstrap superuser.** Every product auto-creates it on startup via `keel.core.startup.run_startup()` → `manage.py ensure_dokadmin`, unconditional of DEMO_MODE. Without dokadmin, SSO 403s with "Signup currently closed" because allauth can't auto-create on a closed-signup adapter. The command is idempotent: re-running is a no-op. Set `DOKADMIN_EMAIL` env var to override the default `dok@dok.net`.
- **Migrating existing local users into the suite.** `pre_social_login()` auto-links by `preferred_username` first, then email. So the flow is: (1) create the user in Keel admin with the same username, (2) add `ProductAccess` rows, (3) user logs into the product via "Sign in with DockLabs" → accounts auto-link. No manual per-product user creation needed.
- **Never create users in individual product admins when deployed as a suite.** The Django admin "+ Add user" button is blocked and shows a suite-mode banner to reinforce this. Use Keel's admin (https://keel.docklabs.ai/admin/) as the single pane for user identity + product access.

**Why:** Prevents the "orphan local user" footgun — a user created in Beacon's admin can only reach Beacon and can't SSO. Keeping all user creation in Keel keeps identity coherent across the fleet.

### Organizations & per-org product subscriptions (Layer 2, keel ≥ 0.22)

- **`keel_accounts.Organization` is the customer entity that buys DockLabs.** A state agency, vendor, or internal team. Every non-superuser `KeelUser` belongs to exactly one org via `KeelUser.organization` (FK, `on_delete=PROTECT`). Cross-org superusers (`dokadmin`) leave it null; a `CheckConstraint` enforces the invariant. **`Organization` is also the suite's tenant** — the data-isolation boundary described under "Tenancy". The bullets below describe what exists today, which is subscription gating only; products do not yet scope their data by organization.
- **`OrganizationProductSubscription` lists which products an org has bought.** Subscription gating happens at TWO places, NOT at the product boundary: (1) Keel's invitation matrix renders only subscribed products and `send_invitation` server-validates the POSTed list against the org's subs, (2) `KeelOIDCValidator` only emits `product_access` claims for products the org subscribes to. Products themselves remain ignorant of org-level subscriptions and continue to read per-user `ProductAccess` from the JWT or DB.
- **`Agency` vs `Organization` precedence.** They are orthogonal. `KeelUser.agency` is the user's primary agency affiliation and remains the source of truth for the `agency_abbr` JWT claim. `Organization.agency` is the org's primary agency affiliation. They MAY differ for contractors who work across agencies. Do not collapse them.
- **`KeelUser.organization` change cascades.** Reassigning a user's org runs `reconcile_user_product_access` (in `keel.accounts.services`): deactivates `ProductAccess` rows for products the new org doesn't subscribe to, AND bumps `KeelUser.last_logout_at` so `SessionFreshnessMiddleware` (suite-wide on keel ≥ 0.20.0) tears down stale per-product sessions on the next request. The save-time hook covers admin-edit; the daily `reconcile_org_product_access` management command (registered with `keel.scheduling`) catches anything that bypasses the hook.
- **Reserved org slugs.** `RESERVED_ORG_SLUGS = {'docklabs-internal'}` is enforced by `Organization.clean()`. The data migration creates the seed default org via `apps.get_model` (which bypasses `clean`) but admin/ORM creation of a new row with a reserved slug is rejected.
- **OIDC `organization` scope.** New JWT claims `organization` (slug) and `organization_name` ride on a separate `organization` scope. Products that want them must add `'organization'` to their `SOCIALACCOUNT_PROVIDERS['openid_connect']['APPS'][0]['scope']` list. Without it, the claim is scrubbed by `oidc_claim_scope` filtering — same trap as `product_access`. Products that do not request the scope continue to function unchanged (the claim is simply absent from their token; `request.organization_slug` resolves to None).
- **Cross-org `dokadmin` invitation audit.** When a superuser invites someone to an org other than their own, `send_invitation` emits a `cross_org_invitation` `AuditLog` row (interim mitigation; a follow-up PR will add Django sudo-mode for the dropdown). Filter on `action='cross_org_invitation'` and route to a HIGH-priority alert channel.
- **Accept-time subscription re-validation.** `Invitation.accept` re-checks the org's current subscription set; an invitation whose product has been unsubscribed since creation transitions to `EXPIRED` and refuses to grant access. Closes the stale-sub gap.

**Why:** A DockLabs customer that buys only Bounty should not see the matrix offer Harbor, Beacon, etc. — and a user moved from a full-suite org to a vendor-only org should not retain Harbor access overnight. Pinning the org concept in Keel keeps products standalone-deployable and concentrates the per-customer-subscription policy in one place.

## Demo Mode

### Architecture

**The demo site runs the exact same code as production.** There is one git branch, one image, one set of models, one set of URLs. The only thing that changes between `<product>` and `<product>-demo` is configuration:

| Axis | Production | Demo |
|---|---|---|
| Git repo / branch | `main` | `main` (same commit, auto-deployed together) |
| Railway project | `<product>` | `<product>` (same project) |
| Railway service | `<product>` | `<product>-demo` |
| Postgres **service** | shared | shared (one container) |
| Postgres **database** | `railway` | `<product>_demo` (separate DB on the same server) |
| Hostname | `<product>.docklabs.ai` | `demo-<product>.docklabs.ai` |
| `DEMO_MODE` env var | unset | `True` |
| OIDC client ID | points at `keel.docklabs.ai` | points at `demo-keel.docklabs.ai` |
| Logout chain endpoint | `keel.docklabs.ai` | `demo-keel.docklabs.ai` (auto-detected from Host) |

**Why two services, not one process with a flag?** Isolation. A bad deploy on demo doesn't take prod down. A failed migration on demo doesn't block the prod service. Env-var secrets (Manifest tokens, webhook secrets, API keys) are scoped per service. Demo can be paused or redeployed independently while prod iterates.

**Why does demo keep its own database, when rows carry a tenant?** Seed data and blast radius. `run_startup()` auto-seeds demo users + domain data when `DEMO_MODE=True` and the DB is empty — if demo shared prod's DB, the seed would either corrupt production data or require complex scoping. Separate DBs let demo be wiped and reseeded freely while prod stays stable. This is a statement about *demo versus production*, not about customers: real customers share a production database and are separated by the tenant key (see "Tenancy"). Demo is its own deployment holding demo tenants, in the same way a dedicated customer is its own deployment holding one tenant.

This is what lets a customer with only `harbor` purchased buy only the `harbor` service (no demo service at all) and still get a functional Harbor. Demo is a deployment pattern, not a code branch.

### What `DEMO_MODE=True` changes at runtime

- **`DEMO_MODE=True`** activates demo branding and seed data across the suite.
- **Product name:** `site_context` appends " Demo" to `SITE_NAME` so the sidebar brand reads "Harbor Demo", "Beacon Demo", etc.
- **Role display:** `get_role_display()` prepends "Demo" to every role label (→ "Demo System Admin", "Demo Analyst").
- **Seed data:** `keel.core.startup.run_startup()` auto-seeds demo users and domain data when `DEMO_MODE=True` and the DB is empty. Demo sites (`demo-*.docklabs.ai`) use this; production sites (`*.docklabs.ai`) do NOT.
- **AutoOIDCLoginMiddleware** skips auto-OIDC redirect in `DEMO_MODE` so demo users can sign in via the one-click role buttons on the local login page (`/demo-login/`) without being bounced through Keel OIDC.
- **`SuiteLogoutView`** chains through `demo-keel.docklabs.ai` (not `keel.docklabs.ai`) on demo instances, auto-detected from the Host header.
- **Dashboard greeting:** Only Helm shows a "Welcome back" greeting (auto-fades after 4s, once per session). Other products show just "Dashboard" as the page header — no per-product greeting in suite mode.

### Demo authentication — passwordless contract (keel ≥ 0.20.1)

- **Demo users have no usable password.** `seed_keel_users` calls `user.set_unusable_password()` on every run (both create and update paths). There is no shared `DEMO_PASSWORD` env var, no shared password value, and `/accounts/login/` cannot authenticate a demo user — there is no hash to verify against.
- **The only entry path is `keel.core.demo.demo_login_view`** (`/demo-login/` — the one-click "Sign in as <Role>" buttons rendered by `{% demo_login_buttons %}`). The view enforces, in order: (1) `DEMO_MODE=True` or 403, (2) role membership in `get_demo_roles()`, (3) rate limit 10/min, (4) user exists and `is_active`. It then calls `django.contrib.auth.login(request, user, backend='django.contrib.auth.backends.ModelBackend')` directly — `authenticate()` is never called because there is nothing to verify.
- **Why this design.** Pre-0.20.1, demo users had a real Django hash equal to a shared `DEMO_PASSWORD` so the button handler's `authenticate()` call could succeed. That credential was never typed by a real human — only the seed command and the button view consumed it — but it was still a fully-functional Django password, so `/accounts/login/` was a parallel attack surface: anyone who guessed `demo2026!` (the suite-wide hardcoded fallback) bypassed the role-allowlist + rate-limit gates by going through the standard form. The 0.19.0 CSO patch added a boot tripwire (`_validate_demo_password`) that required a non-default `DEMO_PASSWORD` per service, which solved the security problem but turned every demo deploy into a coordination chore and crash-looped 9 demo services on 2026-04-27 when the keel pin propagated before the env vars were set. 0.20.1 replaces the credential entirely: nothing to guess, nothing to set, nothing to forget.
- **Adding new demo-seed commands.** Always `user.set_unusable_password()`, never `user.set_password(...)`. References: `keel.accounts.management.commands.seed_keel_users` (canonical), `keel.accounts.management.commands.ensure_dokadmin` (the `dokadmin` superuser uses the same pattern). Reviewers should reject any product-specific seed command that writes a real password to a demo account — that re-opens the parallel form-login attack surface.
- **Test code logs in via `client.force_login(user)`,** not `client.login(username=..., password=...)`. `force_login` bypasses authentication entirely, which is exactly right for demo users. The `keel.testing` smoke + workflow harnesses follow this pattern; product test suites should too.
- **Migrating a legacy demo DB.** A demo DB seeded under keel 0.19.x carries a real password hash on every demo user. After bumping to keel ≥ 0.20.1, the next `seed_keel_users` run (which fires on demo redeploy via `run_startup()`) resets every demo user to `set_unusable_password()` automatically — no manual step required. `cleanup_demo_users` does the same and is idempotent. Until one of those runs, the historical form-login attack surface lingers for as long as anyone reading an old runbook could guess `demo2026!`.
- **`DEMO_PASSWORD` env var is ignored.** Leaving it set on a Railway service is harmless; stripping it is purely cosmetic. The variable name is no longer referenced anywhere in keel.

## Canonical URLs

- **Every product exposes `/dashboard/` as its canonical post-login URL.** This is a hard requirement — set `LOGIN_REDIRECT_URL = '/dashboard/'` in every product's settings and mount the **real** dashboard view at `/dashboard/` (not a `RedirectView` — the browser URL bar must stay at `/dashboard/`, not bounce to `/helm/` or `/packets/` or `/foia/dashboard/`).
- For products whose dashboard view lives at a different historical path, import the view directly and mount it a second time at `/dashboard/` with `name='dashboard_alias'`:
  ```python
  # helm_site/urls.py
  from dashboard.views import DashboardView
  urlpatterns = [
      path('helm/', include('dashboard.urls')),  # legacy path
      path('dashboard/', DashboardView.as_view(), name='dashboard_alias'),
  ]
  ```
- **`KEEL_FLEET_PRODUCTS` urls must end in `/dashboard/`.** The fleet switcher sends users between products; any entry ending in `/` dumps them on the public landing page. The canonical list is baked into each product's `settings.py`:
  ```python
  KEEL_FLEET_PRODUCTS = [
      {'name': 'Helm', 'label': 'Helm', 'code': 'helm', 'url': 'https://helm.docklabs.ai/dashboard/'},
      {'name': 'Harbor', 'label': 'Harbor', 'code': 'harbor', 'url': 'https://harbor.docklabs.ai/dashboard/'},
      # ... all 9 products
  ]
  ```
- **`LandingView.authenticated_redirect`** must be a URL name that resolves to `/dashboard/` (e.g. `'dashboard_alias'` on products that use the alias pattern, or `'dashboard:index'` on Helm). A plain `'dashboard'` fails with `NoReverseMatch` on products where the URL name is namespaced.

**Why:** Users navigate between products constantly. A single canonical entry URL prevents 404s from fleet-switcher clicks and makes the suite feel coherent.

## UI & Frontend

- **CSS:** Use `keel/core/static/css/docklabs.css` (and the v2 successor `docklabs-v2.css`) as the shared design system. Product-specific CSS should only add product-unique components (e.g., `harbor.css` for grant cards), never override shared styles.
- **Bootstrap 5.3.3** via CDN. Do not pin different Bootstrap versions across products.
- **NEVER use `opacity: 0` in CSS animations with `animation-fill-mode: both`.** The `both` fill mode starts elements at the `from` state — if that state includes `opacity: 0`, elements are invisible until the animation fires. If the animation doesn't fire (backgrounded tab, render race, slow paint), elements stay permanently invisible. The `fadeUp` animation in `docklabs-v2.css` was fixed in 0.11.10 to use only `transform` (no opacity). If you add new animations, ensure elements are always visible by default.
- **Flex layout: `.dl-main` uses `flex: 1 1 auto`, not `flex: 1`.** The shorthand `flex: 1` resolves to `flex: 1 1 0` (flex-basis: 0). Combined with `overflow-y: auto`, some browsers compute the flex item's width as 0 because the auto overflow creates a new formatting context with no intrinsic size from the zero basis. Use `flex: 1 1 auto` so the element's natural size is the starting point. This was a suite-wide layout bug fixed in keel 0.11.13.
- **Do not use `overflow: hidden` on `.card`.** It clips Poppins font ascenders in card headers. The `overflow: hidden` was originally there for border-radius clipping, but modern browsers handle that without it. Removed in keel 0.11.11.
- **Page headers inside grid columns.** On detail pages (company, contact), the page title + action buttons must be inside the `col-lg-8` grid column, not above the `row g-4`. Otherwise the header spans a different width than the content cards and the layout is misaligned. Use `d-flex justify-content-between` with the title on the left and icon-only `btn-sm` action buttons on the right.
- **Page-header action buttons — labeled primary + icon-only outline + dropdown overflow.** Dashboards and list pages MUST render primary actions in the page header (top-right), not as a "Quick Actions" sidebar card. Pattern: one labeled `btn-sm btn-primary` for the most common action, 1–2 icon-only `btn-sm btn-outline-primary` with `title="…"` tooltips for secondary actions, and any remaining actions collapsed into a `btn-outline-secondary` dropdown (`<i class="bi bi-three-dots">`). The shared `d-flex justify-content-between align-items-center mb-4` header wraps the title on the left and a `d-flex align-items-center gap-2` action row on the right. Do not re-introduce full-width "Quick Actions" cards in the sidebar — the suite convention was moved to the header in keel 0.11.14.
- **Icon-only buttons MUST carry a `title` attribute.** The shared JS in `docklabs-v2.js` auto-upgrades every `.btn[title]` to a Bootstrap tooltip on page load (unless the button is a dropdown toggle), so icon-only actions get a styled hover label without each template having to add `data-bs-toggle="tooltip"` by hand. Without a `title`, the user has no way to know what an icon means. Labeled buttons can omit `title` — the button text is self-describing.
- **Tabs are for switching views WITHIN a record, not for top-level section navigation.** Use Bootstrap `.nav-tabs` only when you're showing the same record from multiple facets (e.g. an Award detail page with Documents / Comments / History tabs). Never use tabs to navigate between top-level sections of a product (those are sidebar items). Tabs misused for navigation visually break: the active-tab indicator points down at empty space because there's no panel container to attach to, and the tab metaphor ("same data, different view") fights with the actual content ("different sections of the app"). Helm's `/dashboard/` shipped with this exact bug — Today / Across the suite / Stream tabs — and was refactored in keel 0.32.x era to a sidebar-nav `Dashboard` (Inbox) + `Fleet` split. The shared `docklabs-v2.css` ships an underline-only `.nav-tabs` treatment that doesn't pretend to attach to a panel below it, so legitimate in-record tabs render cleanly without a card wrapper.
- **Clickable table rows — use `table-clickable` + `data-href`.** Every list table where rows represent navigable records MUST use this pattern. Add `table-clickable` class to the `<table>` and `data-href="{{ object.get_absolute_url }}"` to each `<tr>`. The shared JS in `docklabs-v2.js` handles click navigation (skipping clicks on `<a>`, `<button>`, `<input>` so email links and action buttons still work — use `onclick="event.stopPropagation()"` on nested links that should navigate elsewhere). The shared CSS adds `cursor: pointer` and a hover highlight. Do NOT use the old `onclick="window.location=..."` + `style="cursor:pointer"` inline pattern — it's fragile, doesn't skip link clicks, and drifts across products.
- **Never put an htmx attribute on an anchor whose `href` is where the user should land.** htmx cancels the default action of any anchor it handles (`shouldCancel()` in htmx 2.x returns true for an `<a href>` whose href isn't a bare fragment), so the click fires the `hx-get` / `hx-post` and the navigation never happens — silently, with no console error and no failed request to find in the network tab. When a click must both hit the server and navigate, do the work server-side: point the anchor at a plain `href` for a view that mutates and then 302s to the destination. `href` + `hx-*` on one anchor is only correct when the href is a no-JS fallback for the same content htmx swaps in place (`keel/components/page_tabs.html` is the legitimate shape; `comms/_panel.html` uses `href="#"`, which htmx does not cancel). Shipped as a real bug: keel's notifications inbox carried `href="{{ notification.link }}"` and `hx-post` to mark-read on the same anchor, so every notification click marked the row read and went nowhere — suite-wide, in all 9 products, for as long as the inbox has existed.
- **Django template comments: `{# … #}` is SINGLE-LINE only — enforced by CI.** If the comment touches a newline, Django renders it as literal text in the HTML. Use one of:
  - one physical line of `{# … #}` (preferred for short notes), OR
  - `{% comment %} … {% endcomment %}` (required for any multi-sentence / multi-line rationale).

  Never paste a code-style `/* multi-line */` block into a Django template as `{# … #}`. **The guard is centralized in keel's reusable security workflow** (`keel/.github/workflows/security.yml` → "Guard against multi-line Django `{# … #}` comments"). It walks every `*.html` in the repo, flags any `{#` whose matching `#}` is on a later line, and fails the build. Because that workflow both triggers on push/PR to keel's own `main` AND is consumed by every product via `uses: okeefedaniel/keel/.github/workflows/security.yml@vX`, the single step covers keel's shipped templates and all 9 products' templates with no per-repo wiring. Do NOT re-add a product-local grep step — there's one guard now, by design. Prior incidents: demo-keel login page (2026-05-11), bounty tracked-opportunity detail page (2026-05-17), keel notifications inbox leaked one to production (2026-06-23) — the last slipped through precisely because the guard had never actually been wired anywhere, including the Bounty CI this note once claimed ran it.
- **`{% include "…" with k=v %}` kwargs must be on ONE physical line.** Django's lexer accepts the inline-include syntax only when the entire `{% ... %}` tag opens and closes on the same line. Multi-line forms like `{% include "x.html" with \n  a=1\n  b=2\n%}` parse without raising an error but the whole `{% include %}` block renders as literal text in the HTML output — silent failure, no traceback. Adopting the shared `keel/components/` partials means passing 3–5 kwargs per include; keep them on one line even when it pushes well past 80 columns, or split into per-call `{% with ... %}{% include ... %}{% endwith %}` blocks if line length is unbearable. Caught 2026-05-16 during yeoman Wave 2 batch 3 — three of four collaboration-panel sub-includes rendered as raw text until collapsed to single-line. The single-line `attachment_list` include worked fine alongside the broken multi-line ones, which is the diagnostic signal.
- **Status pills — default to text + dot, not filled colored pills.** The standard visual treatment for a status field is `● Label` — a 6-8px colored dot followed by the status label in body text color. Reserve filled / heavily-colored pills for *exception* states the user must act on: URGENT, OVERDUE, NEEDS INFO, BLOCKED, FAILED. Routine workflow states (RECEIVED, SCHEDULED, DRAFT, IN PROGRESS, COMPLETED, MONITORING, RESEARCHING, INTRODUCED, etc.) MUST use the dot+text treatment. A row that paints 8 distinct routine statuses as filled colored pills creates color-soup that obscures the records the user actually needs to attend to — by making every row shout, none of them are heard. Implementation lives in the shared `docklabs-v2.css` as `.dl-status-dot` and `.dl-status-pill` (exception variant). The 2026-05-11 suite design audit identified this as the single highest-impact change across the suite; baseline reference is Dan's stated taste: "I don't like the status tags and their colors — I find those distracting."
- **One pill per row.** On list tables and card grids, at most ONE field per row may render as a pill / badge. Adjacent status-shaped fields (priority, position, location, type, agency code, days-left, etc.) MUST demote to plain muted text — color-soup three-pill rows (Lookout's STATUS + PRIORITY + POSITION, Beacon's STATUS + location-tag + PRIMARY, Bounty's agency + POSTED + DAYS LEFT, Purser's TYPE + per-month status grid) violate this rule. Pick the most actionable field as the pill; everything else is plain text with optional dot prefix. If two fields genuinely both need pill-level emphasis, the design is wrong and one of them should move out of the table row entirely.
- **Detail-page layout reference — Yeoman's invitation detail page.** Every product's detail page MUST be benchmarked against `https://yeoman.docklabs.ai/invitations/<id>/`: serif page title + ≤2 muted sub-pills + one plain-text subtitle line; card sections with icon + right-aligned small-caps label; narrow (~380px) sticky right rail with Activity / Quick Info; header action row of ≤4 labeled buttons (one filled primary) or labeled-primary + ≤2 icon-only outline + `▾` overflow dropdown. As of the 2026-07-21 suite audit every product's detail header conforms to this rule — the former cautionary tales (Beacon's Company-detail cluster and Lookout's 5-control bill-detail header) are both resolved: Beacon via beacon#122, and Lookout's bill detail now ships Follow + a single filled primary + `▾` overflow. When in doubt: open Yeoman's invitation detail page and mirror the proportions.
- **Bootstrap Icons 1.11.3** via CDN.
- **Typography — "Civic Institution" v3 editorial stack (self-hosted WOFF2).** Authenticated app surfaces use **Fraunces** (serif display/headings — `var(--font-display)`), **Instrument Sans** (body — `var(--font-sans)`), and **JetBrains Mono** (data/labels/eyebrows — `var(--font-mono)`). The `@font-face` declarations + the three CSS vars live in `docklabs-v2.css`; `app.html`/`auth.html` preload `fraunces-latin.woff2` + `instrument-sans-latin.woff2` for first paint. **Never hardcode a family in new CSS/inline styles — always reference the vars** so the whole authenticated suite stays on one stack. **Poppins (Google Fonts) is retained intentionally only on two non-authenticated surfaces:** the public/marketing layout (`public.html` + its `.hero-section`/`.stats-bar`/`.landing-section` classes, for CT state brand alignment) and the HTML email templates (web-safe fallback face — `'Poppins','Helvetica Neue',Helvetica,Arial`). It was removed from the authenticated app/auth chrome in v0.56.3 (it was being fetched but never rendered there). Do not reintroduce a suite-wide Poppins `<link>`.
- **Shared components in `keel/core/templates/keel/components/`:**
  - `stat_card.html` / `stat_cards_row.html` — KPI metric cards. Every dashboard MUST use these; do not hand-roll `<div class="card border-primary">` stacks. Accepted colors: `green`, `gold`, `red`, `blue`, `purple`, `orange`, `teal`. Use `url=` to make the card clickable as a filter shortcut.

### Summary card click-through rule (suite-wide)

**Every summary card on every dashboard MUST link through to a destination that is most relevant to the user, not a generic unfiltered list.**

- **If the metric is a "mine" / "owned by me" / "assigned to me" count and the user has ≥1 matching record:** the card links to the underlying list page **with the `mine=1` filter applied** (or whatever the equivalent personal-scope query param is on that list view). The user lands on a view of *their* records, not the whole population.
- **If the user has 0 matching records:** the card links to the **unfiltered** list page so the user sees something useful (the broader population, an empty state with a call to action, or the curated "all" view) instead of an empty filtered page.
- **If the metric is global (e.g. "Pending Approvals", "All Open Cases"):** the card links to the relevant filtered list (`?status=pending`, `?status=open`) — the destination is "what this number represents", never a generic landing page.
- **No card should be a dead link or link to the bare list page when a more specific destination exists.**

**Implementation pattern.** In the dashboard view, compute the personal count and pass a precomputed URL into the template:

```python
my_count = Company.objects.filter(relationship_owner=user).count()
ctx['my_companies_url'] = (
    reverse('companies:company_list') + '?mine=1' if my_count else reverse('companies:company_list')
)
```

Then in the template:

```django
{% include "keel/components/stat_card.html" with value=stats.companies label="My Companies" icon="bi-building" color="blue" url=my_companies_url %}
```

The list view MUST honor the personal-scope query param (e.g. `?mine=1` filters to `relationship_owner=request.user` / `assigned_to=request.user` / `created_by=request.user` as appropriate). Use a consistent param name within a product; `mine=1` is the suite default.

**Why:** A dashboard's job is to give the user a single click to "see my work" or "see what needs attention." Linking every card to the bare list page forces the user to refilter every time and undercuts the whole point of a personalized summary. Linking to an empty filtered view when the user has nothing is worse — they see a wall of nothing and bounce. The rule is: the card's number IS the link's filter, except when that filter would be empty, in which case fall back to the unfiltered view.
  - `sidebar.html`, `topbar.html`, `fleet_switcher.html`
  - `empty_state.html`, `deadline_card.html`, `page_tabs.html`
  - `chart.html`, `chart_scripts.html`
- **Sidebar markup:** Every `base.html` sidebar block must use the structured `.sb-item` / `.sb-icon` / `.sb-item-label` markup that `keel/layouts/app.html` expects. Do not use bare `<a>` tags — they render as an unstyled flat list.
  ```django
  <a class="sb-item{% if request.resolver_match.url_name == 'index' %} active{% endif %}" href="{% url 'dashboard:index' %}">
    <span class="sb-icon"><i class="bi bi-speedometer2"></i></span>
    <span class="sb-item-label">Dashboard</span>
  </a>
  ```
- **Authenticated pages must extend `base.html`** (which extends `keel/layouts/app.html`), not `base_public.html` (which uses the marketing `keel/layouts/public.html` and drops the sidebar). Bounty's `portal/federal_opportunities.html` was a real bug caused by this mistake.
- **Template tags:** Use `keel_tags` (sortable_th, role_badge, unread_count, dict_get) before writing product-specific versions.
- **Accessibility:** WCAG 2.1 AA minimum — skip links, focus-visible styles, semantic HTML, ARIA labels.
- **Global keyboard shortcut ⌘K / Ctrl+K** opens the shared search modal defined in `keel/layouts/app.html` (`#keelSearchModal`). The modal submits a GET to `{% block search_action_url %}/search/{% endblock %}` — products that don't yet have a search endpoint can leave the block unset (it will 404 on submit, which is honest). Don't remove the modal or the keybinding; they're part of the shared chrome.
- **Notification preferences link.** `keel.notifications` ships a preferences view at `/notifications/preferences/`. The shared sidebar user dropdown surfaces it automatically via `sidebar_user_menu_default` in `keel/layouts/app.html`, guarded with `{% url 'keel_notifications:preferences' as notif_prefs_url %}` so products missing the namespace don't crash. **Django template variables MUST NOT begin with an underscore** — the guard variable is `notif_prefs_url`, not `_notif_prefs_url`. The underscore prefix raises `TemplateSyntaxError` on every render.

**Why:** Users navigate between products; visual inconsistency erodes trust and creates confusion. The shared components exist so every product's dashboard, sidebar, and chrome look identical out of the box.

## Keel Integration (Minimum Required)

Every DockLabs product MUST include:

1. **INSTALLED_APPS:** `keel.core`, `keel.security`, `keel.notifications`, AND `django.contrib.humanize` (shared keel templates — `comment_section.html`, `collaborator_list.html`, `collaboration_panel.html`, `attachment_list.html`, `quick_info.html` — all `{% load humanize %}` for `naturaltime` / `filesizeformat`; product crashes with `TemplateSyntaxError` if humanize isn't in INSTALLED_APPS).
2. **Middleware (in order):**
   - `keel.security.middleware.SecurityHeadersMiddleware`
   - `keel.security.middleware.FailedLoginMonitor`
   - `keel.accounts.middleware.ProductAccessMiddleware`
   - `keel.core.middleware.AuditMiddleware` (at end)
3. **Models (extend from Keel):**
   - `AuditLog(AbstractAuditLog)`
   - `Notification(AbstractNotification)`
   - `NotificationPreference(AbstractNotificationPreference)`
   - `NotificationLog(AbstractNotificationLog)`
4. **Settings:**
   - `KEEL_PRODUCT_NAME` (TitleCase display string — sidebar brand, login card title), `KEEL_PRODUCT_CODE` (lowercase machine key — must match `ProductAccess.Product` values like `'beacon'`, `'harbor'`, `'helm'`), `KEEL_PRODUCT_ICON`, `KEEL_PRODUCT_SUBTITLE`. The split between NAME and CODE is structural — every ACL / `ProductAccess` query reads `KEEL_PRODUCT_CODE` (via `keel.core.utils.get_product_code()`), and every user-visible string reads `KEEL_PRODUCT_NAME`. Never use `KEEL_PRODUCT_NAME.lower()` in new code: that ambiguity caused the feedback-widget casing bug fixed in v0.36.0 and the split in v0.42.0 exists to make it impossible.
   - `KEEL_AUDIT_LOG_MODEL`, `KEEL_NOTIFICATION_MODEL`
   - `KEEL_FOIA_EXPORT_MODEL` (concrete FOIAExportItem model)
   - `LOGIN_REDIRECT_URL = '/dashboard/'`
   - `KEEL_FLEET_PRODUCTS` (canonical 9-product list with `/dashboard/` urls)
   - `KEEL_OIDC_CLIENT_ID`, `KEEL_OIDC_CLIENT_SECRET`, `KEEL_OIDC_ISSUER` (production)
   - `EMAIL_BACKEND = 'keel.notifications.backends.resend_backend.ResendEmailBackend'` (production)
   - `DEFAULT_FROM_EMAIL = 'DockLabs <info@docklabs.ai>'`
   - `SECURE_SSL_REDIRECT = False` — Railway's healthcheck sends plain HTTP; the proxy handles TLS termination. Setting this `True` causes `301` healthcheck failures.
5. **URLs:** Include `keel.requests.urls` for feedback/support requests, `keel.foia.urls` for FOIA export. Must define a `path('dashboard/', …, name='dashboard_alias')` if the real dashboard view lives elsewhere.
6. **Context processor:** `keel.core.context_processors.site_context`

**Why:** This is the baseline that gives us audit trails, security monitoring, notifications, consistent branding, and a working suite-wide SSO.

**Pin keel by version tag, not branch SHA — `main` is rebased.** In `requirements.txt` use `keel @ git+https://github.com/okeefedaniel/keel.git@v0.18.1`, not `@<sha>`. Branch SHAs can be orphaned by a force-push and break CI in every consumer.

## Workflows & Status Tracking

- **Any model with a `status` field MUST use `keel.core.workflow.WorkflowEngine`** with declarative `Transition` definitions. No ad-hoc status updates in views.
- **Use `AbstractStatusHistory`** to create an immutable transition log for every status-bearing model.
- **Use `WorkflowModelMixin`** on the model itself so it exposes `transition()`, `can_transition()`, `get_available_transitions()`.
- **Use `WorkQueueMixin`** for models that need work queue assignment and routing.

**Why:** Ad-hoc status management in views bypasses role checks, skips audit logging, and makes the transition rules invisible. Harbor's 4 declarative workflows are the reference implementation.

### Object-scoped roles (`obj=` parameter)

`WorkflowEngine.execute()`, `can_transition()`, and `get_available_transitions()` all pass an `obj=` argument down to `_user_has_role(user, required_roles, obj=None)`. The base implementation ignores it; subclasses use it to resolve roles that depend on the model instance — e.g. Helm's `ProjectWorkflowEngine` resolves the `'lead'` keyword by checking whether the user holds an active `ProjectCollaborator(role=LEAD)` row for the bound project. **Subclasses overriding `_user_has_role` MUST accept the `obj=None` keyword** even if they ignore it, or the engine will raise `TypeError` when keel passes it through.

**`WorkflowModelMixin` forwards `obj=self` to the engine** (since keel 0.40.2). Per-record role checks like `'lead'` would silently fall through to the base `_user_has_role` (which ignores obj) without this forwarding. Pre-0.40.2 the mixin dropped `obj` when calling the engine, so per-record role checks were broken any time they were called via `entity.get_available_transitions(user)` instead of directly against the engine. **Subclasses of `WorkflowEngine` that override `get_available_transitions` or `can_transition` MUST accept the `obj=None` keyword** for the same reason — without it, the mixin's call raises `TypeError`. None of the current product engines override these methods (they all subclass `_user_has_role` only); flag in code review if a future PR adds an override.

## Archive (keel.core.archive)

Any workflow-bearing model can opt into archive/unarchive. The primitive is intentionally small:

- **`ArchivableMixin`** — adds an indexed nullable `archived_at` timestamp and an `is_archived` property to the live row. The mixin does NOT define `archive()` / `unarchive()` methods; consumers wire those in their service layer so the live-row update, the retention-record write, the audit log, and notifications all happen in one `transaction.atomic` block.
- **`ArchiveQuerySetMixin`** — `.active()` / `.archived()` helpers for managers and querysets. Use as `class FooQuerySet(ArchiveQuerySetMixin, models.QuerySet): ...` and `objects = FooQuerySet.as_manager()`.
- **`ArchiveListView`** — generic `ListView` that returns archived rows ordered by `archived_at` desc, paginated 25/page. Subclass and set `model`, `template_name`, `archive_label`. Override `get_queryset()` to add per-user ACL filters when needed.
- **Template:** `keel/core/archived_list.html` — minimal layout consumers extend or replace.

### Required workflow convention

A consumer using `ArchivableMixin` MUST add an `archived` terminal status to its `WorkflowEngine` reachable from the natural "done" states. Example:

```python
PROJECT_WORKFLOW = WorkflowEngine([
    # ...
    Transition('completed', 'archived', roles=['lead', 'system_admin'], label='Archive'),
    Transition('cancelled', 'archived', roles=['lead', 'system_admin'], label='Archive'),
    Transition('archived',  'active',   roles=['lead', 'system_admin'], label='Unarchive'),
])
```

### Pair with `AbstractArchivedRecord` for retention compliance

`ArchivableMixin` is the soft-archive flag on the live row (fast filtering, no JOIN). `AbstractArchivedRecord` (existing — `keel/core/models.py`) is the **retention-policy row** with `retention_policy` (STANDARD 7y / EXTENDED 10y / PERMANENT), `retention_expires_at`, `metadata` JSONField, and `is_purged` / `purged_at`. Consumers should write **both** in their archive service: live-row `archived_at` + a per-archive `ArchivedRecord` subclass row. The pair separates UX speed from NARA-shaped retention bookkeeping. `purge_expired_archives` (existing keel mgmt command) consumes the retention rows.

### Audit actions

`AbstractAuditLog.Action` includes `archive` and `unarchive` choices. Consumer audit-log subclasses inherit these automatically — the column is a CharField and choices are advisory in Django, so no migration is required for products that already have a concrete `AuditLog` table on `0.15.x` schema.

### Reference implementation

Helm's `tasks.Project` is the first consumer (`tasks/services.py:archive_project` writes both `archived_at` and a `tasks.ArchivedProjectRecord(AbstractArchivedRecord)` row).

## Project Lifecycle Standard

Every workflow-carrying DockLabs product (beacon, bounty, lookout, harbor, purser — and any future product that shepherds "a thing" through stages) MUST follow the same high-level lifecycle so that a user moving between products encounters a familiar motion. The shape:

> **claim** → **invite collaborators** → **diligence (notes + attachments)** → **stage progression** → **handoff to Manifest for signing (optional)** → **signed-doc roundtrip: mark approved on source + file signed PDF back** → **downstream export (optional, product-specific)**

### Lifecycle diagram

```mermaid
flowchart LR
    subgraph Source["Source product (beacon / bounty / lookout / harbor / purser)"]
        direction TB
        POOL["Unowned pool"] -->|claim| CLAIMED
        CLAIMED["Claimed<br/>(principal driver assigned)"] -->|invite| COLLAB
        COLLAB["Collaborators<br/>LEAD / CONTRIBUTOR / REVIEWER / OBSERVER"] --> DILIGENCE
        DILIGENCE["Diligence<br/>notes + attachments"] --> STAGES
        STAGES["Stage progression<br/>(product-specific WorkflowEngine)"] --> READY{"Needs<br/>signature?"}
        READY -- no --> DONE["Closed / Archived"]
    end

    READY -- yes --> MANIFEST
    subgraph ManifestSvc["Manifest (optional — standalone fallback if absent)"]
        MANIFEST["SigningPacket<br/>ordered signers"]
    end
    MANIFEST -- completion webhook --> ROUNDTRIP

    subgraph SourceAgain["Back to source product"]
        ROUNDTRIP["on_manifest_approved():<br/>• status → approved<br/>• file signed PDF as Attachment<br/>• register for FOIA export<br/>• notify owner + collaborators"] --> DOWNSTREAM{"Downstream<br/>export?"}
        DOWNSTREAM -- bounty win --> HARBOR["Harbor: create state grant program"]
        DOWNSTREAM -- beacon incentive --> FILED["Filed on Opportunity"]
        DOWNSTREAM -- lookout testimony --> SUBMITTED["TrackedBill → TESTIMONY_SUBMITTED"]
        DOWNSTREAM -- none --> DONE2["Closed / Archived"]
    end
```

### Required primitives (all from keel — do not re-invent)

| Lifecycle piece | Keel primitive | Import |
|---|---|---|
| Claim / assignment | `AbstractAssignment` | `from keel.core.models import AbstractAssignment` |
| Collaborator invite | `AbstractCollaborator` | `from keel.core.models import AbstractCollaborator` |
| Notes (internal / external) | `AbstractInternalNote` | `from keel.core.models import AbstractInternalNote` |
| Typed document attachments | `AbstractAttachment` | `from keel.core.models import AbstractAttachment` |
| Stage progression | `WorkflowEngine` + `WorkflowModelMixin` + `AbstractStatusHistory` | `from keel.core.workflow import WorkflowEngine, Transition`; `from keel.core.models import WorkflowModelMixin, AbstractStatusHistory` |
| Manifest signing handoff | `keel.signatures.client.send_to_manifest` + `keel.signatures.signals.packet_approved` | `from keel.signatures.client import send_to_manifest, local_sign, is_available`; `from keel.signatures.signals import packet_approved` |

Product-level models are concrete subclasses with the owning-entity ForeignKey added. Example for bounty:

```python
from keel.core.models import (
    AbstractAssignment, AbstractCollaborator, AbstractAttachment,
    AbstractInternalNote,
)

class OpportunityAssignment(AbstractAssignment):
    opportunity = models.ForeignKey(TrackedOpportunity, on_delete=models.CASCADE,
                                    related_name='assignments')

class OpportunityCollaborator(AbstractCollaborator):
    opportunity = models.ForeignKey(TrackedOpportunity, on_delete=models.CASCADE,
                                    related_name='collaborators')
    class Meta(AbstractCollaborator.Meta):
        unique_together = [('opportunity', 'user'), ('opportunity', 'email')]

class OpportunityAttachment(AbstractAttachment):
    opportunity = models.ForeignKey(TrackedOpportunity, on_delete=models.CASCADE,
                                    related_name='attachments')

class OpportunityNote(AbstractInternalNote):
    opportunity = models.ForeignKey(TrackedOpportunity, on_delete=models.CASCADE,
                                    related_name='notes')
```

### Canonical role vocabulary (Collaborator.Role)

**LEAD / CONTRIBUTOR / REVIEWER / OBSERVER.** These are the ONLY acceptable collaborator roles. Products MUST NOT introduce product-specific role names (e.g. "Sponsor", "Champion"). If a product needs finer-grained roles, model them as tags on the collaborator, not as new role enum values.

### Manifest handoff rules

1. **Standalone deployability is non-negotiable.** A product deployed without Manifest MUST still work end-to-end. Gate every "Send to Manifest" control behind an `is_available()` helper that checks for `MANIFEST_URL` + API key. When unavailable, hide the control and offer a local "Mark approved + upload signed PDF" affordance that writes to the same `Attachment` collection and advances the same workflow status. Do not render controls that silently no-op.
2. **No cross-product foreign keys.** The link from a source product to a Manifest packet is a string reference (`manifest_packet_uuid` on the attachment; a `ManifestHandoff` back-pointer row on the source side). Products and Manifest may live in separate Postgres instances. Treat the link like an external URL.
3. **Best-effort outbound calls.** If Manifest is unreachable at handoff time, the user-facing source action MUST still succeed. Wrap the Manifest call in try/except, log on failure, mark the handoff row `failed`, surface a retry control.
4. **Roundtrip is the definition of "done."** When Manifest completes a packet, the source product's `on_manifest_approved(signed_pdf)` hook MUST: (a) attach the signed PDF to the source object's `Attachment` collection with `source=MANIFEST_SIGNED` and the Manifest packet UUID filled in, (b) advance the source's workflow status to its product-specific "approved" state via `WorkflowEngine.transition()`, (c) notify the owner and all active collaborators, (d) register the attachment with `keel.foia.export` so it's FOIA-discoverable.
5. **Downstream export happens AFTER the roundtrip, not in place of it.** Bounty's "push to Harbor on grant win" and Beacon's "file state incentive" are downstream of the Manifest roundtrip, not substitutes for it.

### Provenance and cross-product linkage

When the Manifest handoff (or any downstream export) crosses a product boundary, follow the existing **Cross-Product Linkage** rules (see that section below): carry `source_product` / `source_url` / `source_label`, drop an activity-stream entry on the receiving record, treat the call as best-effort, and gate UI on `is_available()`. The signed-doc roundtrip is just a specific case of cross-product linkage.

### How to wire the Manifest handoff in a product

```python
# In the source product's views.py or services:
from keel.signatures.client import send_to_manifest, local_sign, is_available

if is_available():
    handoff = send_to_manifest(
        source_obj=tracked_opportunity,
        packet_label=f'Internal Approval: {opp.title}',
        signers=[{'email': user.email, 'name': user.get_full_name()}],
        attachment_model='opportunities.OpportunityAttachment',
        attachment_fk_name='tracked_opportunity',
        on_approved_status='approved',
        created_by=request.user,
        callback_url=request.build_absolute_uri(
            reverse('keel_signatures:webhook')
        ),
    )
else:
    # Local-sign fallback — user uploads a signed PDF manually.
    handoff = local_sign(source_obj=tracked_opportunity, signed_pdf=upload, ...)
```

```python
# In the source product's signals module:
from django.apps import apps
from django.dispatch import receiver
from keel.signatures.signals import packet_approved

@receiver(packet_approved)
def on_packet_approved(sender, handoff, source_obj, signed_pdf, **kwargs):
    attachment_cls = apps.get_model(*handoff.attachment_model.split('.'))
    attachment_cls.objects.create(
        **{handoff.attachment_fk_name: source_obj},
        file=signed_pdf,
        source='manifest_signed',
        visibility='internal',
        manifest_packet_uuid=handoff.manifest_packet_uuid,
    )
    source_obj.transition(handoff.on_approved_status, user=handoff.created_by,
                          comment='Signed via Manifest handoff')
```

Products MUST mount the webhook route so Manifest can reach it:

```python
# product/urls.py
path('keel/signatures/', include('keel.signatures.urls')),
```

And configure three settings (all optional — product runs standalone when unset):

- `MANIFEST_URL` — base URL of the Manifest deployment.
- `MANIFEST_API_TOKEN` — outbound auth.
- `MANIFEST_WEBHOOK_SECRET` — HMAC secret for inbound completion webhooks. Webhook rejects all requests when unset.

### Reference implementation

**Harbor's `Application` is the reference** for the full lifecycle end-to-end: `ApplicationAssignment` (claim), `ApplicationDocument` / `StaffDocument` (pre-`AbstractAttachment` split), `ApplicationComment` (notes), `ApplicationComplianceItem` (checklist), `Award` + `SignatureRequest` (Manifest handoff). New products and retrofits should read harbor before implementing.

**Why:** Users navigate between products constantly and need a consistent mental model. Products re-implementing variants of "claim / invite / diligence / stage / sign" drift over time — different role names, different invite lifecycles, different approval mechanics — and erode the suite's coherence. Pinning the lifecycle in keel prevents this drift and centralizes the places where the pattern evolves.

## Scheduling (keel.scheduling)

Suite-wide registry + run log + admin dashboard for scheduled management commands. **GitHub Actions is the suite's canonical scheduler** — every product ships a `.github/workflows/cron.yml` that runs management commands inside its production Railway container via `railway ssh`. Keel does NOT invoke commands itself; this module provides observability on top of the GitHub-Actions-driven pattern. (Earlier deployments used Railway cron services and cron-job.org; both are deprecated for new work.)

**Three pieces:**

1. **Registry** — declare a scheduled command with the `@scheduled_job` decorator on its `BaseCommand` subclass. The decorator registers a `ScheduledJobSpec` in a module-level dict at import time:

   ```python
   from django.core.management.base import BaseCommand
   from keel.scheduling import scheduled_job

   @scheduled_job(
       slug='helm-notify-due-tasks',
       name='Helm — Daily due-task notifications',
       cron='0 9 * * *',          # display only — runs externally
       owner='helm',
       notes='Fires task_due_soon and task_overdue. Idempotent via Task.last_*_notif_at.',
   )
   class Command(BaseCommand):
       help = 'Fire daily task notifications.'

       def handle(self, *args, **opts):
           ...
   ```

2. **Run log** — the decorator wraps `Command.handle()` so every invocation creates a `CommandRun` row capturing `started_at` / `finished_at` / `status` / `error_message` / `duration_ms`. Errors are captured AND re-raised so the cron exits non-zero. If the `ScheduledJob` row hasn't been synced yet (DB not ready, missing migration, etc.), `handle()` still runs — the run-log machinery never breaks the actual job.

3. **Dashboard** at `/scheduling/` — staff-only single page listing every job in this service with: name, owner product, cron expression, last run, status, recent-24-runs sparkline, success rate, admin-editable `enabled` flag + `notes` field. Per-job page at `/scheduling/<slug>/` shows the last 100 runs.

**Library-shipped jobs use `expected_when`.** A job declared inside keel is importable on every product that installs its app, but usually has work on only some of them. Pass `expected_when=<zero-arg predicate>` to `@scheduled_job`; when it returns False, `sync_scheduled_jobs` creates no row (and removes a stale one with no run history), so `/scheduling/` and the canary's `cron_expected_but_silent` flag ignore the job on that service. `keel-reconcile-org-product-access` is expected only on Keel; `keel-mentions-retry-failed-deliveries` only where Beacon is configured (`keel.mentions.beacon.is_available`). Product-owned jobs don't need it. A predicate that raises counts as expected.

**Sync command:** Run `python manage.py sync_scheduled_jobs` on every deploy (idempotent) so the DB stays in step with the in-code registry. Admin-edited fields (`enabled`, `notes`) are preserved across syncs. Orphaned rows (in DB but no longer declared) are flagged on the dashboard but NOT deleted automatically — admins decide whether to clean up.

**Per-service scope:** Each Railway service has its own DB and its own `/scheduling/` showing only that service's jobs. There is no cross-service aggregation in v1; a future Helm "fleet scheduling" view could pull each product's jobs via its helm-feed.

**`enabled` flag is display-only.** Toggling `enabled=False` does NOT pause the cron — only GitHub Actions can do that (disable the workflow or comment the schedule line). Use `enabled=False` to mark a job as expected-disabled so the dashboard doesn't flag missing runs.

### GitHub Actions workflow pattern (canonical, every product)

Each product's `.github/workflows/cron.yml` follows this shape. Reference implementations: [`helm/.github/workflows/cron.yml`](../helm/.github/workflows/cron.yml) (smallest) and [`lookout/.github/workflows/cron.yml`](../lookout/.github/workflows/cron.yml) (most schedules — 9 jobs).

1. **`on.schedule:`** — one `cron:` entry per scheduled job. The `github.event.schedule` value at runtime is what the `Pick command` step keys off to choose which `manage.py <cmd>` to run.
2. **`on.workflow_dispatch:`** — manual trigger with a `command` input so you can fire any registered job on demand from the Actions tab. The choices in the dropdown should mirror the `@scheduled_job` slugs.
3. **Railway CLI install** — pinned to **v4.36.1**. Newer versions (≥ v4.44.0) ship a broken `railway ssh` that returns Unauthorized for valid project tokens. `railway variables` and `railway status` work fine on the same broken versions; the regression is scoped to ssh. Bypass `install.sh` (always grabs latest) and pull the x86_64 tarball directly.
4. **Ephemeral SSH key** — `ssh-keygen -t ed25519 -N '' -f ~/.ssh/id_ed25519 -q`. `railway ssh` requires an SSH keypair under `~/.ssh`; the GitHub runner ships without one, so every run must generate a throwaway key first. Without it, `railway ssh` fails with "No SSH keys found in ~/.ssh/", every cron run silently fails, and `flags.cron_silent_24h` trips the canary 24h later.
5. **The actual command** — `railway ssh --service <product> "cd /app && /opt/venv/bin/python manage.py <cmd>"`. Runs inside the production container, so the command inherits prod env (DATABASE_URL, API keys, etc.) and the prod DB connection without exposing either to the GitHub runner.

**Required GitHub secret per product repo: `RAILWAY_API_TOKEN`, the account-level shape.** As of 2026-10-14 one account token is set on all ten DockLabs repos and every `cron.yml` passes explicit `--project` / `--environment` UUIDs; helm and lookout were converted from the older project-scoped shape in the same pass so there is one value to rotate (mint at Account → Tokens, then `printf '%s' "$T" | gh secret set RAILWAY_API_TOKEN --repo okeefedaniel/<repo>` per repo). The two shapes, for reference:

- **Project-scoped token** (retired shape; secret name: `RAILWAY_TOKEN`). Created via Project → Settings → Tokens, bound to one project + one environment. Auto-binds at runtime, so `railway ssh --service <product>` works with NO `--project` / `--environment` flags. No repo uses it any more.
- **Account-level API token** (the standard; secret name: `RAILWAY_API_TOKEN`). Created via Account → Tokens, one token covers every project under the account. Does NOT auto-bind, so `railway ssh` MUST be passed explicit `--project <uuid> --environment <uuid>` flags (project / environment IDs are not secrets; `railway status --json` after `railway link` prints them). Reference: [`harbor/.github/workflows/cron.yml`](../harbor/.github/workflows/cron.yml).

The CLI distinguishes the two by env var name: `RAILWAY_TOKEN` is validated as a project token (rejected as "Invalid RAILWAY_TOKEN" if it's actually an account token); `RAILWAY_API_TOKEN` is validated as an account token (then needs project flags to disambiguate). Don't try to cross-feed them — the CLI's error message points the wrong direction if you do.

**Operationally, the account-token shape is simpler** for multi-product accounts: one token covers every product, rotates once, set once per repo. The project-token shape is simpler at runtime (no flags in the `railway ssh` line) but requires N tokens to mint, rotate, and audit. The 2026-05-16 onboarding pass (harbor, bounty, yeoman) used the account-token shape because Railway's dashboard now defaults to that flow for accounts without a Pro workspace.

**Demo services are NOT scheduled.** GitHub Actions cron workflows target `--service <product>`, the production service only. Demo seed data is regenerated on each `seed_*` run from `run_startup()`; demo doesn't need its own cron.

**Why this exists:** Cron jobs were running in production with no visibility. The old pattern (Beacon's `compute_health_scores`, `generate_cadence_reminders`, `send_adoption_report`) had docstring comments saying "run daily via cron" but no record of whether they actually ran, no error capture, no place to find them all in one view. Picking GitHub Actions over Railway cron services / cron-job.org also puts the schedule in git — anyone can grep `.github/workflows/cron.yml` to see what's scheduled, see the history of changes, and review schedule edits as PRs. `/scheduling/` adds the runtime observability layer on top.

## Ops canary (keel.ops)

Suite-wide JSON metrics endpoint + flag chip partial for detecting silent regressions (audit pipeline stopped writing, cron stopped firing, notifications stopped delivering). Designed to be polled by an external monitor (GitHub Actions, BetterUptime, Pingdom, etc.) and to render inline on staff dashboards. The suite polls every 6 hours (see **Operating notes** below).

**Three pieces:**

1. **Payload builder** — `keel.ops.canary.build_canary_payload(extras_callable=None)` returns a dict of counters + five boolean `flags` + a top-level `healthy`. The flags read entirely from keel-shipped tables:
   - `audit_silent_24h` — no rows in `settings.KEEL_AUDIT_LOG_MODEL` in 24h.
   - `cron_silent_24h` — no `keel_scheduling.CommandRun` rows in 24h.
   - `cron_failures_24h` — at least one `CommandRun(status='error')` in 24h.
   - `cron_expected_but_silent` — no `CommandRun` in 24h **and** this service has an enabled, at-least-daily `ScheduledJob` declared more than 24h ago. Critical (flips `healthy`), unlike `cron_silent_24h`, which is advisory because a service with no cron is merely quiet. Added after the suite's cron sat dead 2026-10-21 → 2026-12-05 behind an expired Railway token with every canary green. Mark a job `enabled=False` in `/scheduling/` to exempt it.
   - `notifications_failing` — at least one `KEEL_NOTIFICATION_LOG_MODEL` row with `success=False` in 24h.
   - `audit_constraint_missing` — the AuditLog `user_id` column is nullable again (the Approach D schema guarantee is gone).
   **Only `cron_failures_24h`, `notifications_failing` and `audit_constraint_missing` gate `healthy`.** The two silence flags are advisory: an idle or pre-beta deployment with no traffic and no cron legitimately writes nothing in 24h, and they used to trip every canary on a quiet app. They still render as chips.
   A `None` counter (model not installed, table missing, query error) disables its flag — better to surface "not measured" than to false-positive.

2. **View** — `keel.ops.views.canary_view(extras_callable=None)` returns a Django view. Auth: staff session OR `Authorization: Bearer $KEEL_METRICS_TOKEN`. Without the token, no external monitor can reach the canary. The bundled URL include is the no-extras path; products with product-specific gauges build their own thin wrapper:

   ```python
   # product/api/metrics.py
   from keel.ops.canary import _safe_count
   from keel.ops.views import canary_view

   def _product_extras(now, last_24h, last_1h, **_):
       return {
           'projects_active': _safe_count('myapp.Project', status='active'),
           # ...
       }

   metrics = canary_view(extras_callable=_product_extras)
   ```

   ```python
   # product/urls.py
   path('api/v1/metrics/', metrics, name='metrics')
   # OR — for products without extras:
   path('api/v1/metrics/', include('keel.ops.urls')),
   ```

3. **Inline partial** — `keel/components/canary_flags.html` renders the four flags as colored chips (green = OK, red = tripped) plus a small "raw JSON" link. Admin-only sub-cards on dashboards include this so the same canary state visible to the external poller is visible at a glance in-product. **Always gate the view (not the template) via `keel.ops.canary.user_can_view_canary(user)`** so the template can stay dumb:

   ```python
   # product/dashboard/views.py
   from keel.ops.canary import FLAG_LABELS, build_canary_payload, user_can_view_canary
   if user_can_view_canary(request.user):
       try:
           ctx['canary'] = build_canary_payload(extras_callable=_product_extras)
           ctx['canary_flag_labels'] = FLAG_LABELS
       except Exception:
           ctx['canary'] = None
           ctx['canary_flag_labels'] = FLAG_LABELS
   ```

   ```django
   {% if canary %}
   {% include "keel/components/canary_flags.html" with canary=canary metrics_url="/api/v1/metrics/" %}
   {% endif %}
   ```

   The helper returns True only for Django superusers and users carrying a `system_admin` `ProductAccess` role for the current product (resolved via `settings.KEEL_PRODUCT_CODE`). **Do not gate on `user.is_staff`** — `seed_keel_users` force-sets `is_staff=True` on every demo user so the Django admin works for every role flavor, which means the historical `user.is_staff and canary` template gate leaked ops infrastructure to every demo agency_admin / analyst / reviewer. Fixed suite-wide in keel v0.45.0. The `canary_view` endpoint (`/api/v1/metrics/`) applies the same gate to its session-auth fallback path — bearer-token pollers are unchanged.

**Settings:** `KEEL_METRICS_TOKEN` (bearer-auth secret for external pollers). Products can wire their existing env var name into this setting — helm uses `KEEL_METRICS_TOKEN = os.environ.get('HELM_METRICS_TOKEN', '')` so its existing GH Actions secret keeps working without rotation. Reads `KEEL_AUDIT_LOG_MODEL`, `KEEL_NOTIFICATION_MODEL`, `KEEL_NOTIFICATION_LOG_MODEL` (the same standard keel settings used everywhere else) to resolve the canary tables — no new model settings to wire.

**Reference implementation:** Helm's [`api/metrics.py`](../helm/api/metrics.py) is the first consumer — it adds project lifecycle gauges, task-bucket counts, and FOIA queue depth as extras, and is polled by GitHub Actions every 6 hours via [`.github/workflows/canary.yml`](../helm/.github/workflows/canary.yml) which opens a de-duped `canary`-labeled GitHub issue on failure and closes it on the next healthy poll.

**Operating notes (2026-10-14 re-enable):**
- **Cadence is every 6 hours, staggered** (`M */6 * * *`, one minute offset per product). Every flag is a 24h window, so the only cost is detection latency; `*/15` across 8 private repos was ~23k Actions minutes/month, 6h is ~1k. Don't raise it without a minutes argument.
- **Every canary.yml has three jobs:** `metrics` (poll, `continue-on-error`, `timeout-minutes: 5`), `notify` (open a de-duped `canary` issue when unhealthy) and `resolve` (close the open `canary` issue with a comment when healthy). The resolve job exists because the notify de-dupe is title-based: a stale open issue silently swallowed every later alert, and six repos sat that way from June to October.
- **A 403 `canary access denied` is almost always secret drift, not code.** The GitHub `<PRODUCT>_METRICS_TOKEN` secret and the Railway env var are set by hand on two sides; five repos had GitHub secrets from 2026-06-07 while Railway held rotated values. Diagnose with `gh secret list --repo okeefedaniel/<p> --json name,updatedAt` and a curl using the Railway-side value; fix by piping `railway variable list --service <p> --kv` into `gh secret set` so the value is never printed.
- **Lookout's `cadence_breach_present` reads the DECLARED cron** from the synced `ScheduledJob` row, so every `@scheduled_job(cron=...)` must match `cron.yml`, and the four session-gated sub-hourly jobs must be `enabled=False` on `/scheduling/` whenever `SESSION_ACTIVE=false`. Flip both together in January.
- **Scheduled workflows auto-disable after 60 days without repo activity.** Renovate commits keep the repos warm; if a canary goes quiet, check the Actions tab for a "disabled" banner before anything else.

**Why this exists:** Without an external poller hitting `flags.healthy`, a silent regression (audit pipeline broken, cron stopped firing) goes undetected for weeks — see [`incidents/2026-04-25-audit-gap.md`](../helm/incidents/2026-04-25-audit-gap.md), where the Helm audit log went 4 weeks with zero writes before anyone noticed. Centralizing the canary in keel means every product gets the same alert path for free by mounting one URL, and the in-dashboard chip rendering means staff don't need to leave their workflow to read the same state.

## Communications (keel.comms)

- **Use `keel.comms` for all email communications** that are entity-routed (tied to a grant, request, case, etc.). Do not build product-specific email sending.
- **MailboxAddress** provides deterministic routing addresses (e.g., `harbor+grant-4821@mail.docklabs.ai`). Link to product entities via `CommsMailboxMixin` (GenericForeignKey).
- **Thread/Message models** handle RFC 5322 threading with Message-ID/In-Reply-To/References headers.
- **Postmark integration** for delivery tracking (pending, sent, delivered, bounced, failed).
- **Built-in PostgreSQL FTS** on Message for full-text search.
- **Settings:** `COMMS_MAIL_DOMAIN`, `COMMS_POSTMARK_SERVER_TOKEN`.

**Why:** Communications are the most commonly FOIA-requested category. Centralizing them in Keel ensures every product's correspondence is searchable, auditable, and FOIA-exportable without product-specific email plumbing.

## Search (keel.search)

- **Use `keel.search.SearchEngine`** for all search functionality. Subclass it with your model, `search_fields` dict, and `trigram_fields`.
- **Three-tier search:** instant typeahead (<30ms) with prefix/FTS/trigram fallback, full ranked search with `SearchRank`, and extensible filters.
- **AI chat search:** Subclass `SearchChat` for natural language search with Claude-powered keyword extraction and streaming SSE responses.
- **Reusable views:** `instant_search_view()` for typeahead JSON, `chat_stream_view()` for SSE AI chat.
- **Global ⌘K modal submits to `/search/`** — products should wire an endpoint matching this convention when they adopt search.
- **PostgreSQL required:** GIN indexes on `search_vector` fields. Not compatible with SQLite for search features.

**Why:** Consistent search UX across products. Centralized AI integration via `keel.core.ai` settings.

## Programmatic API (`/api/v1/`)

Every product that exposes machine-callable endpoints follows the same shape so integrations (Boswell, Helm, Dex, future agents) can speak one dialect across the suite.

- **Django REST Framework + drf-spectacular.** Resource endpoints are DRF `ViewSet`s registered on a `DefaultRouter`. Hand-rolled `JsonResponse` views are acceptable only for specialized intake/webhook endpoints with non-CRUD semantics (e.g. `/api/v1/intake/*`, `/api/v1/helm-feed/*`); everything resource-shaped goes through DRF.
- **Per-user Bearer token auth.** Tokens are SHA-256 hashed and stored on the product's profile model (e.g. `BeaconProfile.api_token_hash`). Plaintext is never persisted. Wrap the lookup in a custom DRF `BaseAuthentication` subclass — the same class that powers your hand-rolled intake endpoints. Service accounts (Boswell, Helm aggregators) carry an `acting_on_behalf_of` FK so audit log lines can record both the service and the human it acts for.
- **Pagination envelope is `{total, limit, offset, results}`.** Subclass `LimitOffsetPagination` and override `get_paginated_response`. Default 50, max 200. Do not ship the bare DRF `LimitOffsetPagination` shape (`{count, next, previous, results}`) on `/api/v1/` — clients across the suite expect the four-key form.
- **OpenAPI 3 schema is auto-generated.** Mount `drf-spectacular` at `/api/schema/` (raw), `/api/docs/` (Swagger UI), `/api/redoc/` (ReDoc). Register an `OpenApiAuthenticationExtension` for your bearer auth class so the schema declares the `bearerAuth` scheme correctly. Per-endpoint reference docs live in the schema, not in markdown — so they cannot go stale. Markdown API docs (`docs/API.md`) cover only auth, pagination, permission model, and links to the live schema.
- **Permission model:** read endpoints accessible to any valid token; write endpoints accessible to any token, with field-level gates for moderator-only fields (e.g. `approval_status`). Reuse the role helpers in product `core.models` (`can_moderate_companies`, etc.) rather than duplicating role checks in serializers.
- **Backwards-compatible intake fields stay supported.** When a write endpoint historically accepted "soft" inputs that get-or-create related records (Beacon's `organization` field on contact create), preserve that behavior in the DRF write serializer — don't force callers to upgrade to explicit FKs in lockstep with the migration.
- **Throttle classes are explicit per-ViewSet.** The default suite throttle (`anon`/`user`) is a guardrail for SessionAuth-backed admin pages; bearer-token clients should set `throttle_classes = []` on the ViewSet (or define their own scoped class) so legitimate integrations aren't capped at 120/min.

**Why:** Three forces are pulling in this direction at once. (1) Long-term: products will sprout more API surface (companies, opportunities, packets, FOIA exports), and a hand-rolled `JsonResponse` per endpoint compounds drift. (2) Self-documenting: the OpenAPI schema is the contract Boswell/Helm/external partners read against, and it has to stay accurate. (3) Suite coherence: a Boswell or Helm developer should be able to call `/api/v1/companies/` on Beacon and `/api/v1/grants/` on Harbor with the same auth header, the same pagination envelope, and the same permission story. Beacon is the reference implementation.

## Calendar Integration (keel.calendar)

- **Use `keel.calendar` for all calendar sync.** Do not integrate directly with Google/Microsoft APIs.
- **Register event types** with `CalendarEventType` in `AppConfig.ready()`.
- **Service API:** `push_event()`, `update_event()`, `cancel_event()`, `check_availability()`.
- **Provider-agnostic:** Google Calendar and Microsoft Outlook providers. Resolution order: explicit > event_type > `KEEL_CALENDAR_PROVIDER` setting.
- **Optional persistence:** Configure `KEEL_CALENDAR_EVENT_MODEL` and `KEEL_CALENDAR_SYNC_LOG_MODEL` for audit trails.
- **iCal export:** `generate_ical()` and `generate_single_ical()` for download/feed.

**Why:** Multiple products need calendar features (hearings, deadlines, reviews). Centralizing prevents N provider integrations and ensures consistent event formatting.

## Notifications

- **Register notification types** using `keel.notifications.registry` for every significant event.
- **Use `notify()` from `keel.notifications.dispatch`** — never create Notification objects directly.
- **Default channels:** in-app + email. Let users control via NotificationPreference.
- **Use `link_template`** from the notification catalog for consistent deep-linking across products.
- **Preferences page:** `keel.notifications` provides `/notifications/preferences/` (URL name `keel_notifications:preferences`). The shared sidebar user dropdown already links to it — do not build a product-specific preferences page.
- **Click-through:** inbox rows link at `keel_notifications:open` (`/notifications/<pk>/open/`), which marks the notification read server-side and then 302s to `notification.link`; a notification with a blank link falls back to the inbox. It is a GET that mutates state, deliberately — the alternative reintroduces the JavaScript dependency whose failure made every row unclickable (see the htmx anchor rule under UI & Frontend). Consequence worth knowing: `read_at` is evidence of delivery, not proof of attention, because a prefetching browser can set it slightly before a human looks. Cross-product deep links resolve because the redirect allow-list is widened with `keel.core.utils.fleet_product_hosts()` (the hosts declared in `KEEL_FLEET_PRODUCTS`). **Do not hand-roll a second open-redirect check** — pass `extra_hosts=` to `keel.core.utils.safe_redirect_url()` so the guard lives in one place.

**Why:** Consistent notification UX across products; Helm aggregates notifications and needs a standard structure.

## AI Integration

- **Use `keel.core.ai.get_client()` and `call_claude()`** for all Anthropic API calls. Do not instantiate the client directly.
- **Use `keel.core.ai.parse_json_response()`** for structured output parsing.
- **Model setting:** `KEEL_AI_MODEL` (defaults to claude-sonnet-4-20250514).

**Why:** Centralizes API key management, model version control, and token limits.

## Collaboration & Notes

- **Project lifecycle:** Any product shepherding "a thing" through stages MUST use the standard lifecycle primitives — see **Project Lifecycle Standard** above.
- **Claim / assignment:** Extend `keel.core.models.AbstractAssignment` for the explicit claim gesture. Do not conflate "create record" with "claim record."
- **Collaborators:** Extend `keel.core.models.AbstractCollaborator`. Canonical roles are LEAD / CONTRIBUTOR / REVIEWER / OBSERVER only — do not add product-specific role enum values.
- **Internal notes:** Extend `keel.core.models.AbstractInternalNote` (provides `is_internal` visibility flag, plus the `mentions` M2M added in 0.42.0). Do not create custom note models without this pattern.
- **Document attachments:** Extend `keel.core.models.AbstractAttachment` for uploaded files, including signed PDFs returned from Manifest. Provides the applicant-visible / staff-only `visibility` split.
- **Comments with visibility:** Always support internal (staff-only) and external visibility.

### @-mentions on notes (`keel.mentions`, added 0.42.0)

`AbstractInternalNote` carries a `mentions` M2M to `KeelUser`. The `keel.mentions` module ships the picker widget, parser, dispatch, and a polymorphic `MentionDelivery` ledger (idempotent get-or-create on every dispatch).

- **`@username`** — DockLabs user mention. Fires `note_mentioned` via `keel.notifications.notify()` — in-app + email, user-mutable via the standard preferences UI.
- **`@beacon:contact-slug`** — Beacon contact mention. Best-effort cross-product POST to `/api/v1/intake/contact-mentions/` on Beacon (the existing `is_available()` pattern); Beacon appends a `ContactNote` + `ContactMentionProvenance` row to the contact's record. The external person is **not** notified — this is provenance / relationship-tracking, not communication. Picker shows zero contacts when Beacon isn't configured.

**Per-product integration is 5 steps** (see `keel/mentions/README.md`):
1. Add `keel.mentions` to `INSTALLED_APPS`
2. Include `path('keel/mentions/', include('keel.mentions.urls'))`
3. Inherit `MentionFormMixin` + use `MentionableTextarea` on the comment form's `content` field
4. `python manage.py makemigrations <app> && migrate` — the inherited `mentions` M2M generates a through-table migration per concrete subclass
5. Add `prefetch_related('mentions')` to list views rendering notes (prevents N+1)

**Lockstep rollout (required).** Bumping keel to 0.42.0 forces every consuming product to migrate their concrete `AbstractInternalNote` subclasses. Bump the keel pin AND ship the per-product migration in the **same PR**. Skipping the migration causes a 500 on the next comment save. CI gate: `python manage.py makemigrations --check`. Run `python manage.py check_mentions_wiring` post-merge to verify integration.

**Idempotency.** `MentionDelivery` carries two partial `UniqueConstraint`s — one per recipient kind — plus a `CheckConstraint` enforcing exactly one shape per row. Re-saving a note never double-notifies or double-writes to Beacon. Removing a mention by editing the note does NOT retract a delivered notification (once sent, sent).

**Rollback is forward-only.** The M2M through-table and `MentionDelivery` rows are an audit trail; do not `migrate <app> zero` on them. Orphaned tables after a keel-pin rollback are harmless and preserve audit continuity.

**Helm inbox surface.** `keel.mentions.helm_inbox.build_inbox_items(user)` returns the recent unread user mentions in the Helm `UserInbox.items[]` shape — wrap into your product's `/api/v1/helm-feed/inbox/` to surface mentions in the "Awaiting Me" column. Beacon contact mentions are excluded from this surface (contacts aren't Helm users).

**Why:** Harbor's comment system is the reference — government staff need to add internal-only notes that applicants can't see. Every workflow-carrying product needs the same claim / collaborate / diligence primitives, and pinning them in keel prevents drift. The @-mention layer extends the collaboration surface so a note can summon a colleague (in-suite) or annotate a contact (cross-product, Beacon-only in v1) without out-of-band Slack.

## FOIA Compliance

- **FOIA awareness is a core tenet of every product.** Any content submitted by or on behalf of an agency — interactions, notes, documents, financial records, schedules, applications, testimony, communications — must be exportable to Admiralty via the FOIA export pipeline.
- **Communications are the highest priority.** If a product adds emails, messages, letters, public comments, hearing transcripts, or any correspondence, these **must** be registered as FOIA-exportable types.
- **Keel owns the export pipeline.** `keel.foia` provides `AbstractFOIAExportItem`, `FOIAExportRegistry`, `submit_to_foia()`, and `bulk_submit_to_foia()`. Products create a concrete `FOIAExportItem` subclass.
- **Admiralty owns the FOIA workflow.** Request intake, scope, search, determination, response, and appeal all live in Admiralty, not Keel. Products only push records to the export queue.
- **Register exportable types** with `foia_export_registry.register()` in `AppConfig.ready()`. Use `FOIAReadyAppConfig` as the base class for automatic validation.
- **Add export buttons** to detail views via `FOIAExportMixin` and `{% load foia_tags %}{% foia_export_button record "type" "product" %}`.
- **Every export captures:** full content, timestamp, author identity, IP address (`request.audit_ip`), content hash (SHA256 for dedup), and associated entities.
- **Cross-database linking:** `foia_request_id_ref` is a string reference to Admiralty (no FK — products and Admiralty may use separate databases).
- **Settings required:** `KEEL_FOIA_EXPORT_MODEL = 'core.FOIAExportItem'`.
- **Validate with:** `python manage.py foia_audit` (use `--fail-on-error` in CI/CD).

**Why:** DockLabs products operate in a government transparency context. FOIA staff must be able to one-click export any agency-submitted record to Admiralty without developer intervention. Incomplete FOIA coverage is a legal liability.

## Groups & Tags on Entity Records

Products that classify records (contacts, stakeholders, applicants, opportunities, bills) MUST subclass keel's `AbstractTag` and `AbstractGroup` from [`keel.core.models`](keel/core/models.py). These primitives ship with keel ≥ 0.34.0 and provide the getdex-style split that's been standard suite convention since keel 0.11.x — now as real abstracts you inherit, not just a pattern you reimplement.

- **`AbstractTag`** = a categorical label (industry, region, program). Often enumerated via a product-specific `TagType` `TextChoices` enum declared on the subclass. Shared across many entity types within a product. Fields on the abstract: `id` (UUID PK), `name`, `slug`, `description`, `color`, `is_system`, `created_at`. Subclasses add the product-specific axis (e.g. `tag_type`, an `agency` scope FK) and any uniqueness constraints (Beacon: global unique on name; Yeoman: per-agency unique on slug).
- **`AbstractGroup`** = a user-curated cohort of records ("Inbound", "VIPs", "Board Candidates", "Reporters", "Bioscience Cluster"). Independent of any organizational parent FK. Fields on the abstract: `id`, `name`, `slug`, `description`, `color`, `is_system`, `created_by`, `created_at`, `updated_at`. Subclasses pick a concrete name (`ContactGroup` in Beacon, `OpportunityGroup` if Bounty adopts, etc.) and declare uniqueness.

### Required pattern

```python
from keel.core.models import AbstractTag, AbstractGroup

class Tag(AbstractTag):
    class TagType(models.TextChoices):
        INDUSTRY = 'industry', _('Industry')
        # ...
    tag_type = models.CharField(max_length=20, choices=TagType.choices, default=TagType.CUSTOM)

    class Meta(AbstractTag.Meta):
        constraints = [models.UniqueConstraint(fields=['name'], name='unique_tag_name')]

class ContactGroup(AbstractGroup):
    class Meta(AbstractGroup.Meta):
        constraints = [
            models.UniqueConstraint(fields=['name'], name='unique_contactgroup_name'),
            models.UniqueConstraint(fields=['slug'], name='unique_contactgroup_slug'),
        ]
```

**Uniqueness is per tenant going forward.** The example above shows Beacon's constraints as they exist today (global on `name` / `slug`). Under the "Tenancy" principle, tags and groups are tenant-owned: new subclasses declare `UniqueConstraint(fields=['tenant', 'slug'])` (or `tenant` plus the product's own axis), and the existing global constraints are scheduled to be replaced — see `docs/TENANCY.md`.

### Suite contract

- **Both are M2M on the entity** — a record can carry any number of tags AND any number of groups. Neither implies an org/parent affiliation — that is the job of a `Company` / `Organization` FK.
- **Parent FK (e.g. `Contact.company`) MUST be nullable.** A contact the user knows personally, or one that arrived via external intake without an organization, belongs to no company but still lives in the product — typically surfaced via an "Inbound" system group. Do not invent a sentinel "Inbound" company to satisfy a NOT NULL constraint; groups are the right primitive for that.
- **System groups are seeded lazily by the code that needs them** (e.g. intake API calls `get_or_create(slug='inbound', defaults={'is_system': True, ...})`), not via migrations. This keeps the pattern portable and avoids data migrations every time a new intake source appears.
- **Detail templates / list pages must tolerate `entity.company is None`** and simply omit the company — a contact without a company is just a contact, not an "orphan." The canonical URL should be by primary key (`/contacts/<id>/`), not scoped under a company slug. `get_absolute_url()` should always use the pk-based route.
- **Reference implementations:** Beacon's [`companies.Tag`](../beacon/companies/models.py) (with `TagType` enum) and [`companies.ContactGroup`](../beacon/companies/models.py); Yeoman's [`yeoman.InvitationTag`](../yeoman/yeoman/models.py) (agency-scoped).

**Why:** Real-world CRM-style data includes lots of people who don't neatly belong to an organization — inbound leads, journalists, personal contacts, event attendees. Forcing every contact to attach to a company creates sentinel-company pollution ("Inbound", "Unknown", "Individual") that corrupts reporting and duplicates the job groups already do well. The getdex model — entities have many groups, many tags, and optionally an org — is a better fit. Pinning the abstracts in keel prevents the per-product drift that produced Yeoman's `InvitationTag` (no description/created_at) and Beacon's `Tag` (no slug/color) growing in different directions.

## Cross-Product Linkage (Provenance)

When one DockLabs product creates a record in another (e.g., Yeoman creates a Contact in Beacon from a speaking-engagement request), the receiving product **MUST** capture a link back to the originating record so a user inspecting the new record can navigate to whatever drove its creation.

- **Receiving product accepts provenance fields** on its intake API (typically `source_product`, `source_url`, `source_label`). Persist these on the created record AND drop a row in the receiving product's activity stream / interaction log that surfaces the link to users browsing that record's history.
- **Sending product passes the provenance** when calling the intake API, but treats the call as best-effort — a 4xx/5xx from the other product MUST NOT block the originating workflow. Wrap the cross-product call in a try/except and log on failure; the user's primary action (submitting a speaking request) succeeds regardless.
- **Standalone deployment must still work.** Provenance fields are always optional. A product deployed alone (with no peers calling it) functions identically; the fields stay blank. Likewise the sending product gracefully no-ops when its peer's URL/API key isn't configured (`if not BEACON_INTAKE_URL: return`).
- **No hard FKs across product DBs.** Provenance is a string slug + URL, never a database foreign key. Products may live in separate Postgres instances, and the linked record may be deleted or moved without breaking the receiver. Treat the URL like an external link.
- **Suite-mode enrichment is additive.** When products are deployed together, the activity-stream entry can render the source URL as a clickable link with the product's icon/label. When deployed alone, the same entry still reads correctly as plain text.
- **Gate the UI, not just the wire call.** Cross-product action controls (e.g. an "Add to Beacon" button on a Yeoman invitation) MUST be hidden when the peer isn't configured — don't render a button that silently no-ops or errors. Expose an `is_available()` helper in the integration service module (returns True when both the peer URL and API key are set), pass its result into the template context, and wrap the control in `{% if peer_available %}`. This way the same template works in standalone, two-product, and full-suite deployments without per-environment branches.
- **Why:** Users navigating from a Beacon contact need to answer "where did this come from?" without leaving Beacon. Without a link back, cross-product creation produces orphan records that look manually entered, which erodes trust in the data and makes audit/FOIA review harder.

## Security

- **CSP:** Configure `KEEL_CSP_POLICY` in settings. `SecurityHeadersMiddleware` adds Content-Security-Policy, Permissions-Policy, X-Content-Type-Options, and Cross-Origin-Opener-Policy headers automatically.
- **Brute-force protection:** `FailedLoginMonitor` auto-locks after N failures (default 10 in 15-min window). Configurable via settings.
- **Admin IP allowlist:** `AdminIPAllowlistMiddleware` restricts `/admin/` access via `KEEL_ADMIN_ALLOWED_IPS` (CIDR and single IP).
- **File uploads:** Use `keel.security.scanning.FileSecurityValidator` on all file upload fields.
- **Upload limits:** Honor `KEEL_MAX_UPLOAD_SIZE` and `KEEL_ALLOWED_UPLOAD_EXTENSIONS`.
- **Session security:** 1-hour session expiry, HTTPONLY cookies, SameSite=Lax.

**Why:** Government-facing products require defense in depth. Centralizing security policy prevents products from shipping with missing headers or inconsistent protections.

## Testing

- **Test runner:** pytest with `keel_site.settings` as the default DJANGO_SETTINGS_MODULE. The baseline keel test suite lives at `keel/tests/` and covers `keel.comms.sanitize`, `keel.search.engine` (column-name allowlist), `keel.security.alerts` (failed-login filter), `keel.oidc.validators` (claim-scope mapping), `keel.core.middleware.AuditMiddleware` (try/finally isolation), and `keel.core.workflow.WorkflowEngine`. Run with `pytest keel/tests/` from the keel repo root. New keel features must ship tests or explain in the PR why they can't.
- **Products with zero tests at 2026-04-19:** Beacon, Bounty, Yeoman, Helm, Lookout, dokeefect-django. Government procurement questionnaires ask about coverage — these are the gaps.
- **FOIA compliance:** `python manage.py foia_audit --fail-on-error` gates CI for any product that registers with `keel.foia.export`.
- **Model/migration drift:** every product's CI runs `python manage.py makemigrations --check --dry-run` in the test job, so a model edit that never got its `makemigrations` fails the build. **All 9 products carry the gate as of 2026-07-14** — don't ship a new product without it. Put the step before `migrate` so it fails fast (8 of 9 do; helm runs it after, harmlessly).

  **Why it's a gate and not a convention.** Drift is silent. Nothing breaks at runtime, nothing 500s, and the product deploys fine — it surfaces when the *next* person runs `makemigrations` for their own change and finds an unrelated migration mixed into it. Harbor is the worked example: `signatures/models.py` declared `validators=[FileSecurityValidator()]` on two FileFields (e613e27, the CSO audit), the migration was never generated, and `main` sat dirty for three weeks because CI never ran the check ([harbor#79](https://github.com/okeefedaniel/harbor/pull/79)). It stayed invisible locally because whoever generated the migration also ran `migrate`, so their dev DB was consistent while `main` was not.

  **Two shapes, both acceptable.** Most products run it unscoped, so a newly-added app is covered automatically. **helm and purser scope theirs to first-party app labels** (`makemigrations helm_core dashboard helm_tasks --check --dry-run`) so that a keel pin bump introducing drift in keel's *own* apps can't break product CI. The scoped form's cost is that a new app is silently unguarded until someone adds it to the list — **if you add an app to helm or purser, add it to the list too.** Both lists cover every local app with a `migrations/` directory as of 2026-07-14.

  **A `validators=`-only AlterField is state-only** — validators aren't enforced at the DB level, and `sqlmigrate` renders such an operation as an explicit `-- (no-op)`. Applying one is a `django_migrations` bookkeeping row and no DDL, so it's safe to land on a live product. Confirm with `sqlmigrate` rather than assuming.

## Deployment & Configuration

- **Startup:** Use `keel.core.startup.run_startup()` in Railway Procfile. It runs migrate, collectstatic, configures Site objects, and optionally seeds demo users (`DEMO_MODE=true`). Pass `extra_commands` for product-specific post-startup tasks.
- **Startup failures MUST be fatal.** `run_startup()` already exits with the failed command's return code, but several products (bounty, harbor, helm, yeoman as of 2026-04-22) ship their own `startup.py` with a local `run()` helper that defaults `fatal=False`. Every invocation of migrate / collectstatic / ensure_dokadmin in those scripts **must** pass `fatal=True`, or a failed migration becomes a log line that nobody sees while gunicorn happily starts on top of a broken schema. Observed symptom: a deploy "succeeds" (Railway status: SUCCESS, healthcheck responds) but the DB is partially migrated or entirely empty, and every page 500s with `UndefinedTable` until someone notices. Default to failing loud.
- **Email:** Resend backend via Keel in production, console backend in development.
- **Static files:** WhiteNoise compressed manifest storage.
- **Database:** PostgreSQL everywhere — production, CI, AND local development. Use `dj-database-url`. **The old "SQLite in dev" convention is decommissioned as of keel 0.24.3** — too many features require Postgres (search via `keel.search`, FTS via `keel.comms`, `tsvector` columns on `Bill.search_vector` and friends, raw `regexp_replace` in `lookout/bills/views.py`, etc.) and the carve-out kept growing. The previous setup also masked entire bug classes: tests passed on SQLite that would fail on Postgres, and tests failed on SQLite for code that worked fine on Postgres.

  **Local setup, one-time per machine:**
  ```bash
  brew services start postgresql@16     # or whichever 14+ version is installed
  createdb <product>_dev                # e.g. createdb beacon_dev
  ```

  **Per-product `.env` (or shell):**
  ```bash
  DATABASE_URL=postgres://$(whoami)@localhost:5432/<product>_dev
  ```

  Each product's `.env.example` MUST ship a working `DATABASE_URL=postgres://...` line (uncommented, with a sensible default), not an empty value or a commented-out placeholder — an unset `DATABASE_URL` silently falls back to SQLite via Django's default and reintroduces the divergence this convention closes.

  **Test runner:** test commands inherit the same `DATABASE_URL`. Django's `manage.py test` will create + drop a `test_<product>_dev` database on each run; pytest-django does the same. CI services (`postgres:16` containers in `.github/workflows/ci.yml`) already match this, so local + CI + prod are all on the same engine.

  **Why this is worth the 5-minute onboarding cost:** the Lookout `regexp_replace` test failure (2026-05-02) was the clearest symptom — production code that's been working fine for months suddenly looked broken because the test runner happened to default to SQLite. The fix isn't to refactor every Postgres-specific feature out (impossible — search, FTS, and JSONB are foundational), it's to stop pretending the dev environment is engine-agnostic.

### Keel releases — fragments, one-step cut, immutable tags

Keel ships to every product via an immutable git **tag** pin
(`keel @ git+https://github.com/okeefedaniel/keel.git@vX.Y.Z`). Two rules keep
this sane, and `scripts/release.py` enforces both. This replaces the old
"bump `__version__` + `pyproject.toml` in every commit" rule — that was a
workaround for the cache trap (below) that made every parallel keel branch fight
over the next version number and conflict on the top of `CHANGELOG.md`.

**1. During development, add a changelog fragment — do NOT touch the version
files or `CHANGELOG.md`.** Drop one file under `changes.d/<slug>.<category>.md`,
or run:

```bash
python scripts/release.py note fixed "**\`.foo\`** no longer NPEs on bar"
```

Parallel branches each add their own fragment file, so they never collide on the
version number or the changelog. See `changes.d/README.md`.

**2. Cut a release with one command (maintainer; serialize — one cut at a time):**

```bash
python scripts/release.py cut patch --summary "One-line headline."   # 0.54.2 -> 0.54.3
python scripts/release.py cut patch --dry-run                        # preview first
```

`cut` collates the fragments into a new `## vX.Y.Z` CHANGELOG section, bumps
`keel/__init__.py` + `pyproject.toml` together, commits `release: keel vX.Y.Z`,
tags `vX.Y.Z`, and pushes the branch + tag.

**Why the tag is load-bearing — the pip cache trap.** Pip's `git+https://...`
resolver caches a keel install by package name+version (`keel==X.Y.Z`), not by
git ref. If a consumer pinned a *branch*, or a ref was re-pushed without a new
version, products rebuilding on Railway see `Requirement already satisfied:
keel==X.Y.Z` and reuse the stale wheel — deploys "succeed" but run code from days
ago. An immutable **tag per release** defeats this: the version moves, the cache
key changes, the wheel rebuilds. So **every shipping change reaches consumers
only through a tagged release, and consumers pin tags — never a branch, never an
untagged SHA.** The release tool always tags; never hand-bump and forget to tag.
**Caught 2026-05-15**: four bumps shipped to `main` over two sessions with no
matching tags; Helm CI failed consuming `v0.44.0` with `pathspec 'v0.44.0' did
not match any file(s)` until they were tagged after the fact. (An untagged
`main` bump fails consumers the same way today — that's why `cut` does the tag.)

**Consumers bump their pin in their own PR — not in keel, not bundled into a
feature PR.** A product's `requirements.txt` pin update is a per-app change gated
by that app's own CI; bundling it into a feature PR is what makes
`requirements.txt` conflict across parallel app work. Target end state: auto-bump
PRs (Renovate) so every app tracks the latest keel tag automatically and its CI
gates each bump; until that lands, bump pins in small dedicated PRs, landed last.

**Renovate is now live (all 9 products).** Each product ships
`.github/workflows/renovate.yml` + `.github/renovate.json` (a custom regex
manager scoped to keel only) that bumps both the `requirements.txt` pin and the
reusable-workflow pin to the latest keel tag, and auto-merges once that repo's
CI is green.

**Cadence is twice weekly — Mon & Thu 06:00 UTC** (trimmed from the original
~6h to conserve Actions minutes). So a product can legitimately sit up to ~3.5
days behind a fresh keel tag: **"the fleet is behind" is the normal steady
state, not evidence of breakage.** Before concluding Renovate is broken, check
in order: (1) `git fetch` — stale local clones lie about the current pin;
(2) the keel tag's timestamp vs the last Renovate run (`gh run list --workflow
renovate.yml`) — a tag cut *after* that day's run waits for the next one;
(3) the repo's **Dependency Dashboard** issue, which states what Renovate
detected and whether a branch is pending. Use `workflow_dispatch` to force an
immediate cycle. All three misled us on 2026-07-14 — see below.

**A dependency cap that contradicts keel's floor silently parks the fleet.**
Renovate's regex manager string-replaces the version tag; it does NOT resolve
dependencies. So it will happily open a keel bump whose `pip install` cannot
resolve, CI fails, and because automerge waits for green CI the PR sits open
**indefinitely without erroring** — it reads as "Renovate is broken." Landed
2026-07-14: keel ≥ 0.57.1 requires `Pillow>=12.2.0`, while harbor, lookout,
yeoman, manifest carried a scaffold-era `Pillow>=10.4,<12.0` cap — a hard
`ResolutionImpossible` that made keel ≥ 0.57.1 uninstallable on those four.
The cap traced to the initial scaffold, not to any real Pillow 12
incompatibility (none of the four import `PIL` or declare an `ImageField`;
Pillow is purely transitive via Django image validation + keel avatars).
**When adding or keeping a version cap on a dep keel also declares, check it
against keel's `pyproject.toml` floor** — the two must be able to co-resolve,
or every consumer silently stops taking keel releases.

**Local dev venvs do NOT auto-track the pin — Renovate can't touch your machine.**
After you `git pull` a merged keel bump, `requirements.txt` moves but `.venv`
keeps the old keel until something runs `pip install`. Testing against a stale
venv produces false bugs that don't exist on demo/prod (CSP `unsafe-inline`
console floods, favicon-manifest 500s — all symptoms of an old keel, fixed
versions back). Two tools close this loop (both in `keel/scripts/`):
- `sync_venvs.py` — brings every product's `.venv` to its `requirements.txt`
  keel pin (`pip install -r requirements.txt` + best-effort `migrate` +
  `collectstatic`); idempotent, a product already on its pin is a no-op.
  `python3 keel/scripts/sync_venvs.py --check` reports drift (exit 1 if any);
  no args syncs all; pass product names to scope.
- `install-dev-hooks.sh` — one-time per machine. Installs local
  `post-merge` / `post-checkout` git hooks in every repo that call
  `sync_venvs.py <product>` whenever a pull/checkout changes `requirements.txt`.
  So a Renovate keel bump auto-resyncs your venv the moment you pull it.

New-machine onboarding: clone the repos, then run
`bash keel/scripts/install-dev-hooks.sh` once. Hooks live in local `.git/hooks`
(not committed), so they're per-machine. A nightly launchd/cron calling
`sync_venvs.py` is a reasonable backstop (mirrors `scripts/nightly.sh`).

**Version strings MUST be valid PEP 440.** Pip's build backend validates `pyproject.toml` version against PEP 440 and fails the wheel build otherwise. Safe forms:
- Release: `0.11.14`, `0.12.0`
- Pre-release: `0.12.0a1` (alpha), `0.12.0b1` (beta), `0.12.0rc1` (release candidate)
- Dev snapshot: `0.12.0.dev0`
- Local identifier (rarely needed): `0.12.0+internal.build1` — dots only, no hyphens after `+`

**Do NOT use hyphens in arbitrary positions** (e.g. `0.12.0-design-v3-preview`). Pip rejects them with `configuration error: 'project.version' must be pep440` and the product's demo/prod build dies at `Getting requirements to build wheel`. Descriptive version labels belong in commit messages and the plan file, not the version string itself.

### Repo visibility — pre-beta posture

**DockLabs is pre-beta software. The default policy is private.** Only two repos are public: **`keel`** (the shared library) and **`harbor`** (the only product Dan wants on the public showcase surface). The other eight products are private: `admiralty`, `beacon`, `bounty`, `helm`, `lookout`, `manifest`, `purser`, `yeoman`.

**Why keel is public** — structural necessity. Every product's `requirements.txt` pins `keel @ git+https://github.com/okeefedaniel/keel.git@vX.Y.Z`. With keel public, pip resolves anonymously in Railway builds and GitHub Actions CI. No tokens, no per-service secrets, no rotation. The moment keel goes private, **every product's `pip install -r requirements.txt` fails** at build time with `fatal: could not read Username for 'https://github.com'`. Existing containers keep serving (the wheel is baked into the running image), so the failure is latent and lands on the next push — typically hours or days later, often noticed by someone unrelated.

**Why harbor is public** — Dan's product decision. The other agency-facing products carry customer-identifying content (real agency names, deployment runbooks, FOIA workflows) that we keep behind authentication. Harbor is the public-facing showcase.

#### What breaks if you flip the visibility policy

If you ever flip **keel** private (or make a different product the dependency for some new product), four cross-repo references break and must be wired explicitly. Diagnosed live 2026-05-16 when keel was briefly flipped private:

**1. Reusable GitHub Actions workflows (immediate, suite-wide).** Every product's `.github/workflows/ci.yml` references keel's reusable security workflow via `uses: okeefedaniel/keel/.github/workflows/security.yml@vX.Y.Z`. When keel is private, consumer CI can't resolve it unless keel explicitly opts in: **Settings → Actions → General → Access** → "Accessible from repositories owned by the user account 'okeefedaniel'".

**Symptom:** CI runs report `conclusion=failure` with **0 jobs / 0 check runs**, and GitHub displays the workflow `name` as the file path (`.github/workflows/ci.yml`) instead of the declared name (`CI`). That's the canonical signature of a workflow-parse failure on an unresolvable `uses:` reference. Railway's Wait-for-CI gate then silently SKIPs every deploy with `skippedReason="CI check suite failed"` — see the **Railway "Wait for CI" gate** known deviation. **Existing deploys keep serving the previous image**, so prod looks healthy (200 on `/health/`) while every push silently no-ops.

**2. pip install of private keel from product `requirements.txt`.** With keel private, both Railway builds and CI need credentials at build time. The standard fix:

- Create a fine-grained PAT (`okeefedaniel` resource owner, Repository access = `keel` only, Permissions = Contents:Read-only).
- Store as a GitHub Actions secret named `KEEL_INSTALL_TOKEN` on every consumer repo (8 private products).
- Store as a Railway env var of the same name on every consumer service (16 services: prod + demo for each product).
- Rewrite the pin to `keel @ git+https://${KEEL_INSTALL_TOKEN}@github.com/okeefedaniel/keel.git@vX.Y.Z` OR inject auth via `git config --global url."https://${TOKEN}@github.com/".insteadOf "https://github.com/"` before `pip install`.

**Symptom:** `pip install` fails with `fatal: could not read Username for 'https://github.com': No such device or address`. **Action when flipping keel private:** force a redeploy on at least one product immediately so you catch this on day-zero, not on someone else's next push.

**3. Documentation / runbook references.** Markdown files (`keel/CLAUDE.md`, plan files under `~/.claude/plans/`, etc.) embed `github.com/okeefedaniel/<repo>` URLs. They 404 for unauthenticated readers, and Slack/Linear link previews stop unfurling. No code change needed — just know the audience shrinks.

**4. Cross-repo `gh` CLI in CI.** The auto-injected `GITHUB_TOKEN` is scoped to the calling repo. Cross-repo `gh api repos/okeefedaniel/<other>/...` calls need a separate secret. Not currently used (cron and audit-feed workflows are all same-repo), but flag it if a future workflow adds cross-product `gh` calls.

#### Quick audit after any visibility flip

```bash
# 1. Verify CI passes on every product (catches the reusable-workflow break)
for p in admiralty beacon bounty harbor helm lookout manifest purser yeoman keel; do
  gh run list --repo okeefedaniel/$p --limit 1 --json conclusion,name,headSha
done

# 2. Force a redeploy on one product to surface any pip-install break
railway link -p yeoman -e production && railway redeploy --service yeoman
```

### Railway CLI access

- **The Railway CLI is installed and authenticated** (`railway` command, logged in as `inbox@okeefeweb.com`). Use it for managing env vars, checking deploy status, and triggering deployments across all 10 DockLabs services.
- **Project structure:** Each product is its own Railway project with `<product>` (production) and `<product>-demo` services in the same project, sharing a single Postgres service.
- **Useful commands:**
  - `railway link -p <project> -e production` — link to a project
  - `railway service status --all` — check all services in the linked project
  - `railway variable set KEY=VALUE --service <service> --skip-deploys` — set env vars without triggering a deploy
  - `railway variable list --service <service> --kv` — list env vars
  - `railway up --service <service> --detach` — manual deploy (for services without auto-deploy)
  - `railway ssh --service <service> -- <command>` — run a command on the remote service (e.g., `railway ssh --service admiralty-demo -- python manage.py seed_keel_users`). Use this for management commands that need to hit the live database. **Do not confuse with `railway run`**, which executes locally with remote env vars injected — it won't find `manage.py` unless you're in the right local directory.
- **Auto-deploy:** Services auto-deploy on `git push` to `main`.

### Railway deployment notes

- **`SECURE_SSL_REDIRECT` MUST be `False`** on Railway — the healthcheck sends plain HTTP and a `True` setting makes it 301-redirect, failing the check and blocking deploys. Preventive: Keel's settings sets it to `False`; product settings should not override.
- **Bounty has a legacy `core_user` table** alongside the current `keel_user`. Some old FK constraints may reference `core_user`. If migrations fail with "FK violation on core_user", the recovery pattern is: (1) drop the offending FK constraint, (2) copy missing users from `core_user` to `keel_user` if needed, (3) re-add the FK pointing at `keel_user`.

## Data Patterns

- **`RunPython` data migrations MUST be idempotent.** A migration that re-runs (manual `migrate <app> zero`, restored DB snapshot with stale `django_migrations` row, deploy crashloop re-applying migrations) silently accumulates duplicates — bounty's `OpportunityAssignment` ate 26 dupe rows this way before being noticed. When the underlying model legitimately allows multiple rows per key (assignment history, audit logs), a DB-level UNIQUE can't backstop it; the migration itself must guard. Use `keel.core.migration_utils.idempotent_backfill(model, key_fields, rows)`: it filters out rows whose `key_fields` tuple already exists before `bulk_create`. Also: never write a `reverse()` that does `Model.objects.all().delete()` — that wipes real user data along with the backfill. Use `migrations.RunPython.noop` if there's no clean reverse.
- **Compliance tracking:** Use `keel.compliance` (ComplianceTemplate, ComplianceObligation, ComplianceItem) instead of product-specific compliance models.
- **Fiscal periods:** Use `keel.periods` for any product dealing with fiscal years/months.
- **Archived records:** Use `AbstractArchivedRecord` with retention policies for data governance.
- **Generic relations:** `MailboxAddress`, `CalendarEvent`, and `FOIAExportItem` all use GenericForeignKey to link to product entities. Follow this pattern for new cross-cutting models.

---

## Known Deviations

- **KEEL_FOIA_EXPORT_MODEL** is currently set on Beacon only (`foia.FOIAExportItem`). Harbor, Manifest, and Admiralty wire `keel.core.foia_urls` (the audit-log time-range export) but do not register records with the `keel.foia.export` registry; they rely on the legacy audit-log pipeline. The two pipelines will be collapsed in a future Keel release — see the deprecation banner at the top of `keel/core/foia_export.py`.
- **keel.core.foia_urls** is included in Admiralty, Beacon, Harbor, and Manifest.
- **`keel.requests` mount-path drift:** admiralty/beacon/harbor/helm/manifest mount at `/keel/requests/`; bounty/lookout mount at `/feedback/`; purser and yeoman don't include the module. Unify in a follow-up so the feedback widget always has a stable endpoint.
- **`/search/` endpoint is registered on all 8 products** with product-specific `keel.search`-backed views. The shared ⌘K modal resolves correctly on every product.
- **Bounty has a legacy `core_user` table** with orphan FK constraints. Most were dropped during the Phase 2b cleanup, but some product-specific tables may still reference it. See Railway deployment notes for the recovery pattern.
- **Signing workflow deduplication — partial.** Harbor and Manifest both ship a `signatures/` app; `keel.signatures` hosts the cross-product handoff layer (`ManifestHandoff`, `send_to_manifest`, inbound webhook, `packet_approved` signal — see the Project Lifecycle Standard section). **Phase (b) landed in 0.15.0:** the byte-identical `services.py` (~641 lines) moved to `keel.signatures.services`; both products' `signatures/services.py` are now 1-line re-exports. The shared module resolves the bespoke `SigningPacket` / `SigningStep` / `SignaturePlacement` models at runtime via `apps.get_model('signatures', …)` and imports the compat layer from the absolute path `signatures.compat` (both products register the app under that label). **Still deferred:** phase (c) compat.py unification (harbor embeds harbor-specific role enums, manifest uses its own `SignatureRole` model — they don't share cleanly yet), phase (d) pytest coverage of the signing flow, and phase (e) model consolidation via `SeparateDatabaseAndState`.
- **Helm feed pipeline is wired for all 8 products.** `keel.feed` provides the shared framework (`helm_feed_view` decorator + `fetch_product_feed` client). All 8 products expose `/api/v1/helm-feed/` with real-time metrics from live data. Helm's `fetch_feeds` management command pulls data into `CachedFeedSnapshot`. **Deployment:** set `HELM_FEED_API_KEY` as a shared env var on **all 10 Railway services** (8 products + Helm + Keel — Keel needs it for the audit-feed aggregator, see below). In `DEMO_MODE`, auth is bypassed and `seed_helm` provides static demo data as a fallback. Feed endpoint files: `harbor/api/helm_feed.py` (reference), `bounty/api/helm_feed.py`, `beacon/api/helm_feed.py`, `admiralty/foia/helm_feed.py`, `manifest/signatures/helm_feed.py`, `lookout/api/helm_feed.py`, `purser/purser/helm_feed.py`, `yeoman/yeoman/helm_feed.py`.
- **Cross-product audit feed pipeline (keel ≥ 0.40.1).** `keel.feed.audit_feed_view` decorator + `fetch_product_audit` client power Keel's `/audit/` page (left sidebar, staff-only — superuser OR `system_admin` / `agency_admin` `ProductAccess`, **scoped per-product** so an agency_admin of Beacon cannot read Harbor's audit rows). All 9 products mount `/api/v1/audit-feed/` against their concrete `AuditLog`: admiralty (`foia/audit_feed.py`), beacon (`api/audit_feed.py`), bounty (`api/audit_feed.py`), harbor (`api/audit_feed.py`), helm (`api/audit_feed.py`), lookout (`api/audit_feed.py`), manifest (`signatures/audit_feed.py`), purser (`purser/audit_feed.py`), yeoman (`yeoman/audit_feed.py`). Reference template: `keel/feed/audit_feed_example.py`. Note that beacon's `AuditLog` (in `core/models.py:303`) doesn't inherit from `AbstractAuditLog` but has the same field shape — works fine because `audit_feed_view` reads fields by name and tolerates the missing `deep_link_snapshot` via `getattr(entry, 'deep_link_snapshot', '')`. Aggregator tolerates products without the endpoint: 404/ConnectionError surfaces as gray "pending" chip, 401/403 as "unauthorized", 5xx/JSON-parse as "error", timeout as "timeout". The page renders chip statuses before filter UI (incident-response scan order), and includes click-to-filter cells, deep-link entity columns via `deep_link_snapshot` (with `javascript:` / `data:` / protocol-relative URL allowlist), security-event row tints + jump pill, mobile filter drawer below 768px. Per-product result cap is 200 with a visible "200+" affordance on the chip. **Deployment requires `HELM_FEED_API_KEY` set on Keel's own Railway service** (same suite-wide value as the products) — without it, every chip shows "unauthorized." See "Django doesn't auto-import env vars" footgun below.
- **Railway "Wait for CI" gate — silent SKIPPED deploys.** All 9 services are wired to GitHub source with Railway's Source → Check Suites toggle ("Wait for CI") enabled (helm, manifest, harbor, admiralty, beacon, yeoman, lookout, bounty). When the GitHub Actions check suite fails on a commit, Railway records the deploy with `status=SKIPPED` and `skippedReason="CI check suite failed"` — no build logs, no error in the dashboard, the previous SUCCESS image keeps serving. `railway redeploy` redeploys the last successful image (still stale for code changes — but sufficient for env-var-only changes, since variables are injected at runtime); only `railway up` (uploads tarball, bypasses GitHub gate) ships new code. **Diagnose:** `railway deployment list --service <name> --json | jq '.[].meta.skippedReason'` — if the reason is "CI check suite failed", fix the failing CI step (it's almost always Bandit B602 on `subprocess.run(..., shell=True)` in `startup.py`, or a keel pin pointing at a rebased orphan SHA, or a Django app with a broken `import *` re-export). **A fourth cause: any non-CI workflow that runs against main's HEAD** — a scheduled or `workflow_dispatch` run (e.g. the Canary poller) stamps its check suite onto the HEAD commit, so a red canary blocks deploys of a commit whose actual CI is green. Bit admiralty + bounty 2026-07-22 during a metrics-token rotation (canary 403'd in the window before `railway redeploy` propagated the new token). Immediate fix: `gh run rerun <id> --failed` once the underlying condition clears — the re-run's conclusion replaces the failure in place. Structural fix (shipped 2026-07-22 to admiralty, bounty, helm canary.yml): the poll step uses `continue-on-error` and `notify` keys off the step outcome, so the canary workflow always concludes success and alerts only via the de-duped `canary`-labeled issue. New monitoring workflows MUST follow this shape — never let a prod-health check fail its check suite. Bounty's toggle is now ON (verified 2026-07-22 — an env-var deploy was SKIPPED on red CI and needed `railway redeploy`). Purser is believed to have the toggle off and ship even when CI is red — unverified since this note was first written.
- **`DEMO_PASSWORD` env var (added 0.19.0, removed 0.20.1).** keel 0.19.0's CSO security pass added a `_validate_demo_password` boot tripwire that required `DEMO_PASSWORD` to be set to a non-default value on every `DEMO_MODE=True` service, otherwise Django refused to import. The intent was to close the parallel `/accounts/login/` attack surface that the suite-wide `demo2026!` fallback opened, but the import-time crash crash-looped all 9 demo services on 2026-04-27 once the keel pin propagated faster than the env var did. 0.20.1 makes demo users passwordless (`set_unusable_password()`), so the credential, the env var, the `_INSECURE_DEMO_PASSWORD` sentinel, and the validator are all gone. **Action required when bumping a product to keel ≥ 0.20.1:** also update any product-specific seed commands (`seed_demo`, `seed_demo_users`, `seed_data.py`, etc.) to call `set_unusable_password()` instead of `set_password(DEMO_PASSWORD)`, and drop the `DEMO_PASSWORD` setting from `settings.py`. Otherwise the seed command silently writes a real Django hash on every demo user (using whichever fallback the product hardcoded — typically `demo2026!`), re-opening the form-login attack surface that this whole change exists to close. The `DEMO_PASSWORD` Railway env var is ignored after the bump and can be left in place or stripped.
- **Per-user inbox endpoint (`/api/v1/helm-feed/inbox/`) is the per-user companion to the aggregate helm-feed.** Powers Helm's "Awaiting Me" column. `keel.feed.helm_inbox_view` (added in 0.18.0) handles auth, rate limiting, per-user-per-path caching (NEVER cache by path alone — that would leak between users), and OIDC-sub → KeelUser resolution via `SocialAccount(provider='keel', uid=sub)`. Each peer wraps a `build_inbox(request, user) -> dict` function with `@helm_inbox_view`. Unknown sub returns 200 + empty `items[]` (not 404) so Helm's aggregator renders cleanly. Returns the `UserInbox` shape from `helm.dashboard.feed_contract`: `items[]` (id, type, title, deep_link, waiting_since, due_date, priority) + `unread_notifications[]`. **All 8 peers wired (2026-05-18):** Manifest (`signatures/helm_inbox.py` — signing steps), Harbor (`api/helm_inbox.py` — review + processing assignments), Admiralty (`foia/helm_inbox.py` — FOIA requests with statutory_deadline as due_date), Purser (`purser/helm_inbox.py` — submission reviews via Program.reviewers M2M), Bounty (`api/helm_inbox.py` — high-relevance OpportunityMatches), Lookout (`api/helm_inbox.py` — TrackedBills where user is principal driver in active stages), Beacon (`api/helm_inbox.py` — due KeepInTouch reminders + owned companies pending approval), Yeoman (`yeoman/helm_inbox.py` — open Invitations where user is assigned coordinator / principal / delegate).
- **`AbstractTag` and `AbstractGroup` adoption (added in 0.34.0).** Suite-wide tagging primitives now live in `keel.core.models`. Adopted products: **Beacon** (`companies.Tag` with `TagType` enum, `companies.ContactGroup` with `created_by.related_name='created_contact_groups'`); **Yeoman** (`yeoman.InvitationTag` with per-agency scoping). **Not yet adopted:** Bounty, Harbor, Lookout, Admiralty, Manifest, Purser, Helm. They have no tag/group needs today; reach for the abstracts when a product first wants to classify records. See the "Groups & Tags on Entity Records" section for the contract.
- **Suite-wide keel pin state (2026-05-14).** All 9 products pinned to `keel @ v0.41.0`. v0.41.0 contains the cross-product audit feed (`audit_feed_view` + `/audit/` page + `fetch_product_audit`), Dan's `KEEL_PRODUCT_NAME` / `KEEL_PRODUCT_CODE` split, the `HELM_FEED_API_KEY` settings wiring fix, and the v0.40.x notifications-inbox hook. The canonical `.dl-status-dot` rule still ships out of `docklabs-v2.css`; verification check unchanged from prior audits: `curl https://demo-<product>.docklabs.ai/static/css/docklabs-v2.*.css | grep -c dl-status-dot` should return **22** (was 17 when this note was written; the rule set grew — verified 22 suite-wide in the 2026-07-21 audit).
- **PR-after-tag keel releases hit the pip-cache trap.** `.dl-status-dot` was added in keel via PR #20 *after* v0.38.0 was tagged but `keel/__init__.py` was not bumped. Products whose pip wheel cache for `keel==0.38.0` was populated before PR #20 merged keep serving the pre-PR-#20 CSS forever (silent — no error, just missing styling). Bounty + Yeoman tripped on this during the 2026-05-13 design audit cycle. **Resolution:** cut a no-code-change keel v0.38.1 release to defeat the cache; bump the affected products. **Prevention:** the rule in "Keel version bumping — the pip cache trap" above isn't optional — *any* PR that changes shipping files (CSS, templates, Python) must bump `keel/__init__.py` + `pyproject.toml` in the same commit, not "before the next release."
- **Suite design audit (2026-05-11 → 2026-05-13) — what shipped.** See `/Users/dok/Code/CT/.gstack-suite-audit-20260513/SUITE-DESIGN-AUDIT.md` for the per-product delta. Headline: status-pill ➜ `.dl-status-dot` rule is now live suite-wide; Helm gained a 4-stat top-row strip; Manifest dashboard identity matches URL; Harbor sidebar flattened; Purser Program Status Grid rewritten as glyph+dot; Admiralty active-step callout borders stripped; Bounty opportunity titles in Fraunces serif; Yeoman invitations list demoted from 8 colored pills to dot+text (`needs_info` → exception pill). Reference page for detail-page layout is still Yeoman's `/invitations/<id>/`; reference for list-page status treatment is now Yeoman's `/invitations/`.
- **Two audit carry-forwards.** (1) CI smoke test that asserts `.dl-status-dot` is present in deployed `docklabs-v2.css` — would have caught the Bounty/Yeoman stale-wheel regressions at deploy time rather than via DOM inspection. (2) Yeoman's legacy `_status_badge.html` inclusion template is orphaned but kept; clean up in a follow-up. ~~(3) Local-only `claude/audit-feed-mount` branches on 7 product repos depend on `keel.feed.audit_feed_view`~~ — **landed 2026-05-14:** all 8 product PRs merged + deployed; keel `v0.40.1` tagged with the decorator; Keel `/audit/` page live. Only Beacon remains pending (see audit-feed pipeline entry above).
- **Django doesn't auto-import env vars into `settings`.** Setting an env var on a Railway service exposes it to the container as `os.environ['FOO']`, but Django's settings module only sees env vars it **explicitly reads** — i.e. `FOO = os.environ.get('FOO', '')` has to exist in `<service>_site/settings.py`. Code that does `getattr(settings, 'FOO', '')` will silently get the empty default otherwise. Discovered while shipping the audit-feed: Keel's Railway env had `HELM_FEED_API_KEY` set, but `keel_site/settings.py` didn't read it; the /audit/ chip row showed every product as "unauthorized" (lock icon) despite identical 43-char keys on both sides. Fix is one line (PR #25). **Review checklist:** any new `getattr(settings, '<UPPER_NAME>', ...)` in code MUST be paired with `<UPPER_NAME> = os.environ.get('<UPPER_NAME>', '')` in the consumer service's `settings.py`. Mirror the existing `KEEL_API_KEY = os.environ.get('KEEL_API_KEY', '')` pattern at `keel_site/settings.py:314`.

---

## Completed cleanup (Phase 2b.5)

These items were completed during the Phase 2b OIDC rollout session:

1. ✅ **Cookie SSO decommissioned.** `KEEL_SUITE_DOMAIN` / `SESSION_COOKIE_DOMAIN` blocks removed from all 9 products.
2. ✅ **Bounty and Manifest on their own Postgres.** `DATABASE_URL` flipped from Harbor's shared DB to each project's own Postgres service (`ballast` for Bounty, `shinkansen` for Manifest).
3. ✅ **Purser auto-deploy fixed** and runtime `pip --force-reinstall` workaround removed from `start.sh`.
4. ✅ **Beacon has `keel.notifications`** in INSTALLED_APPS and URLs wired.
5. ✅ **User state consolidated.** All 10 DBs paved to a single `dokadmin` user; zombie `dan/dan2/dan3/...` users cleaned up. Adapter fixed to prevent recurrence (preferred_username linking + unconditional username assignment).
6. ✅ **`AutoOIDCLoginMiddleware`** deployed to all 9 products for seamless fleet switching.
7. ✅ **`SuiteLogoutView`** + Keel `suite_logout_endpoint` for cross-product logout chain.
8. ✅ **Message suppression** for "signed in as" and "signed out" toasts.
9. ✅ **Demo branding** — "Demo" prefix on roles and product name in `DEMO_MODE`.
10. ✅ **Dashboard greeting** only on Helm (auto-fades, once per session).

---

*Last updated: 2026-12-21.*

## Design Partner

Dan O'Keefe — Commissioner of Economic Development, State of Connecticut. Leads the Department of Economic and Community Development (DECD). Built the DockLabs suite to solve real state government problems. He is the design partner for every product in the suite.
