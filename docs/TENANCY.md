# Tenancy — architecture and plan

Status: **proposal, not implemented.** Written 2026-12-21 against keel v0.58.3.
Principle: [`CLAUDE.md` → "Tenancy — shared by default, dedicated on request"](../CLAUDE.md).

This document holds the target architecture and the phased plan. It does not describe how the suite behaves today except in section 1. Nothing here may be quoted to a customer as a current capability.

## 1. Where the suite is today

The suite was built so that any subset of products can be deployed for one customer. It was not built so that several customers can share a database.

What exists:

- `keel_accounts.Organization` is the customer entity. Every non-superuser belongs to exactly one, enforced by a database check.
- `OrganizationProductSubscription` gates which products an organization's users can be invited to and which products appear in their token.
- The OIDC `organization` scope carries `organization` (slug) and `organization_name`. Every product requests it, and `ProductAccessMiddleware` exposes `request.organization_slug`.
- Several products scope by something narrower than the customer: by agency, by a per-record visibility zone, or by record owner and collaborators. One product has a fail-closed, agency-scoped manager on its main model. One has a scoping chokepoint with a CI guard and per-surface leak tests for its visibility zones. Both are patterns this plan reuses.

What does not exist:

- No product table carries the organization. Products do not read the organization claim, and a product database does not know which organization a user belongs to.
- No uniqueness constraint, singleton settings row or human-readable sequence number is per customer.
- Feeds, exports, search, caches, upload paths, scheduled commands and role-based notification fan-out have no customer dimension.
- Service-to-service calls authenticate with shared keys that do not name a customer.
- Keel's own administrative and aggregation surfaces are not scoped by organization.
- Nothing is enforced by the database.
- `system_admin` bypasses per-record access rules across a whole deployment.

Consequence: each production database must hold one customer until the product has completed the plan below.

## 2. Decisions this plan assumes

These are recommendations awaiting the owner's confirmation. If one changes, the affected sections change with it.

| # | Decision | Assumed answer |
|---|---|---|
| D1 | Parties that share records inside one deployment (an agency and its quasi-public partner): one tenant or two? | One tenant. Record-visibility zones stay as rules inside the tenant. |
| D2 | Canonical tenant model | `keel_accounts.Organization`. No other model is called tenant. |
| D3 | Meaning of "dedicated" | A separate deployment of the same release holding one tenant. No in-process routing between databases. |
| D4 | Is Keel shared by all customers? | Yes by default. A dedicated customer may also have a dedicated Keel, or run standalone. |
| D5 | Tenant resolution | The signed-in user's organization. Hostname or URL slug only where there is no signed-in user. |
| D6 | Row-level security in the first product slice | Yes. |
| D7 | `system_admin` | Administrator of one tenant. Only superusers cross tenants, explicitly and audited. |
| D8 | First product | Yeoman, then Beacon. |

## 3. Target architecture

### 3.1 Model

- **Tenant = `keel_accounts.Organization`.** One row per customer, held in Keel and mirrored into each product database that customer uses. `slug` is the identifier that is the same in every database and becomes immutable after creation.
- **Every model declares a tenancy class:**
  - `tenant` — customer-owned, with a required `tenant` foreign key. The default.
  - `reference` — public or vendor data shared by all tenants and writable by none.
  - `platform` — operational tables with no customer content.
  - `identity` — users, organizations, product access.

  A system check fails when a model has no declaration.
- **Uniqueness is per tenant** on every `tenant` model. Singletons become one row per tenant.
- **Divisions inside a tenant are unchanged.** Agency scoping, visibility zones and per-record collaborators apply after tenant isolation.

### 3.2 What keel ships: `keel.tenancy`

| Piece | Purpose |
|---|---|
| Tenant context | A context variable holding the current tenant, with `tenant_context(org)`, `platform_context(reason=...)` and `for_each_tenant()` for commands, threads and tests. |
| `TenantMiddleware` | Resolves the tenant per request, sets the context and the database setting, and clears both when the request ends. |
| `TenantScopedModel` | Abstract base adding the `tenant` key, filled from the context on save. |
| `TenantManager` | Default manager that filters by the current tenant and raises when there is none. An `all_tenants` manager works only inside `platform_context`. |
| `EnableTenantRLS` | Migration operation that enables and forces row-level security on a table and creates its policy. |
| `check_tenancy` | System check and command: every model declared, no null tenants, every `tenant` table has its policy, no global unique constraint on a `tenant` model. |
| `keel.testing.tenancy` | Test harness: two tenants with data in each, asserting that every URL, API route, feed, export and search returns nothing from the other. |
| Helpers | Tenant-prefixed cache keys and upload paths; tenant-aware feed decorators. |

**Existing abstract bases are not changed in place.** Adding a field to `AbstractAuditLog` or `AbstractAttachment` would force a migration into every product in the same pull request as its keel pin bump, which stalls Renovate automerge (the `keel.mentions` lockstep problem). Instead a product adds `TenantScopedModel` to its own concrete classes when it adopts tenancy, in its own migration.

keel's own concrete tables that live in product databases (comms, the signatures handoff, mentions, change requests, periods, compliance, reporting) gain the tenant key through keel migrations: nullable first, required in a later release once every product has backfilled.

### 3.3 Row-level security with Django

- **Policy**, for each `tenant` table, as both `USING` and `WITH CHECK`:

  ```sql
  tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  ```

  With the setting absent the comparison is null, so no row is visible or writable. That is the fail-closed default.
- **Setting the value.** Products use persistent connections (`conn_max_age=600`) and do not use `ATOMIC_REQUESTS`. `TenantMiddleware` therefore calls `set_config('app.tenant_id', <id>, false)` at the start of each request and resets it in a `finally` block and on `request_finished`. A `connection_created` handler initialises it to empty. A test proves the reset.
- **Roles.** Row-level security is skipped for superusers and, unless forced, for table owners. The application connects as a role that is not a superuser, does not own the tables and has no `BYPASSRLS`. Migrations run as the owner through a second connection URL.
- **Platform work.** Migrations, cross-tenant reports and tenant export use the owner connection inside `platform_context`, which requires a reason and writes an audit entry. Its call sites are allow-listed by a CI test.
- **Implicit join tables.** Django's automatic many-to-many tables have no tenant column. Their policy requires the parent row to be visible. Where that is too slow, use an explicit through model.
- **Lookups before the tenant is known.** Sign-in, inbound mail by mailbox address, webhooks and per-record public tokens. Users, sessions and organizations sit outside policy. The rest go through a small set of named resolver functions that return only a tenant and a record id, then enter that tenant's context.
- **If a transaction pooler is ever introduced**, session settings stop being safe. The fallback is `ATOMIC_REQUESTS` with a transaction-local setting.

### 3.4 Tenant resolution

1. Signed-in user with an organization: that organization. The SSO adapter mirrors the organization from the token into the product database and sets `user.organization`.
2. Superuser with no organization: no tenant until one is chosen through an "act as tenant" control. Each switch is audited.
3. No signed-in user: hostname mapping or a tenant slug in the URL for public pages; a resolver function for tokens, webhooks and inbound mail.
4. Service calls: the tenant is named in a signed token (section 3.6).
5. Standalone deployment with no Keel: a setting names the one tenant.
6. If two sources disagree, the request is refused.

Per-tenant hostnames for every product can follow later with branding. They require each hostname to be registered as a sign-in redirect address and wildcard certificates on the host.

### 3.5 Shared and dedicated: cells

- Keel records each **deployment cell**: a name, a kind (`shared` or `dedicated`) and the base URL of each product in it. An `Organization` points at its cell.
- The shared pool is a cell with many tenants. A dedicated customer is a cell with one. Demo is a cell. A standalone product is a cell with one product.
- Fleet-switcher and aggregator URLs come from the tenant's cell, not a hard-coded list.
- Every cell deploys the same commit of each product and the same keel tag. Row-level security stays on in dedicated cells. There is no single-tenant code path and no per-customer fork.
- A tenant is exportable, importable and deletable as a unit: every `tenant` table filtered by tenant, plus its files. That tool moves a customer between cells and serves offboarding.

Rejected alternative: one running application connected to many databases, choosing one per request. Django routes databases per model, migrations would run against every database on each deploy, a bad migration would reach every dedicated customer at once, and the isolation a dedicated customer is paying for would be weaker.

### 3.6 Aggregators and service tokens

- Shared static bearer keys are replaced by short-lived tokens signed by Keel, each naming the calling service, the target product and the tenant. Products verify the signature and enter that tenant's context.
- Interim step needing no new signing code: per-product static keys, a required `tenant` parameter, the tenant in every feed cache key, and Helm's snapshot unique per `(tenant, product)`.
- Helm fetches per tenant. Keel's audit page filters by the viewer's organization as well as by product.
- Cross-product intake carries the tenant the same way. A product refuses intake for a tenant outside its cell.

### 3.7 Branding, settings, audit, keys

- Branding and product settings are per-tenant rows.
- Audit rows carry the tenant. Platform actions record the tenant acted on and the reason.
- Per-tenant encryption keys (a data key per tenant, wrapped by the deployment key) are a later phase and not a current capability.

### 3.8 Demo and standalone

- **Demo** keeps its own service and database, because demo data is wiped and reseeded and a bad demo deploy must not touch production. It seeds named demo tenants; seeding two makes each demo site a live isolation test.
- **Standalone** stays valid: one product, one tenant, no Keel, no cross-product foreign keys. The tenant key is a local foreign key inside the product's own database.

### 3.9 Hard parts and tradeoffs

1. **Database roles.** Each product needs a second, restricted role and connection URL.
2. **Connection reuse.** A missed reset carries a tenant setting into the next request.
3. **Abstract changes stall Renovate.** Avoided by product-side adoption; each product carries its own migration.
4. **Raw SQL, Django admin, threads and scheduled commands** bypass view-level scoping. Until a product has row-level security on, its isolation is only as good as its tests.
5. **One user, one organization.** A person working for two customers needs two accounts. Usernames and emails are unique across all customers.
6. **External users** (applicants, public requesters, external signers, invited stakeholders) are not members of the customer organization. Each surface needs an explicit rule for the tenant they act in.
7. **Jurisdiction-specific reference data.** Tenancy isolates customers; it does not make a product built around one state's legislature, statutes or fiscal calendar usable for another.
8. **Visibility zones** sit below the tenant. Both filters must apply, on every surface the zone work already covers.
9. **Dedicated cells cost operations**: services, schedules, canaries and secrets multiply per customer. Automate provisioning before the second one.
10. **Integer primary keys** complicate tenant export and import. Prefer UUID keys on `tenant` models.
11. **Files** need tenant-prefixed paths and durable storage for export and deletion to be complete.

## 4. Plan

Sizes are relative: S about a day or two, M about a week, L two weeks or more.

### Phase 0 — Principle and control plane (keel)

| Item | Size |
|---|---|
| 0.1 Principle in `CLAUDE.md` and this document | S |
| 0.2 Scope Keel's administrative and audit surfaces by organization, with tests | M |
| 0.3 Make `Organization.slug` immutable; link `Agency` to an organization | S |
| 0.4 Redefine `system_admin` as tenant-scoped; inventory every bypass | S |

### Phase 1 — keel primitives (dormant until a product opts in)

| Item | Size |
|---|---|
| 1.1 Tenant context, middleware, `TenantScopedModel`, `TenantManager` | M |
| 1.2 SSO adapter mirrors the organization into the product database | S |
| 1.3 `EnableTenantRLS`, connection handlers, owner and application role support | M |
| 1.4 `check_tenancy` | M |
| 1.5 `keel.testing.tenancy` leak harness | M |
| 1.6 Tenant-aware feed decorators, cache-key and upload-path helpers | S |
| 1.7 Nullable tenant on keel's concrete product-side tables | M |

### Phase 2 — First product end to end: Yeoman (M)

The smallest slice that delivers real isolation in one product:

1. Tenant key on every customer-owned Yeoman model, including its audit, notification and export models. Backfill as in section 5.
2. The existing agency-scoped manager applies tenant first, then agency.
3. The public request form and intake API resolve the tenant from the URL or key.
4. Helm feed, audit feed, inbox, calendar file and attachment paths become tenant-aware.
5. Row-level security on; application on the restricted role.
6. CI: `check_tenancy`; the two-tenant harness across every URL; a test that a request without tenant context sees no rows; a test that the connection setting is cleared.
7. Exit test: two demo tenants, each signed in, neither visible to the other anywhere including Helm.

### Phase 3 — Beacon (L)

Tenant on all customer-owned models; per-tenant uniqueness; per-tenant branding; tenant applied above the visibility zone in the existing scoping chokepoint; tenant-aware intake and mention endpoints; commands iterate tenants; row-level security.

### Phase 4 — Remaining products

| Product | Reason for the order | Size |
|---|---|---|
| Admiralty | Receives FOIA exports from the others | M |
| Helm | Aggregation must be per tenant before any feed holds two tenants | M–L |
| Harbor | Largest; make its agency filter fail closed in the same pass | L |
| Manifest | Receives handoffs from several products | M |
| Purser | Small | S–M |
| Bounty | Mostly reference data plus per-tenant preferences | M |
| Lookout | Mostly reference data | M |

### Phase 5 — Cells and operations

| Item | Size |
|---|---|
| 5.1 Cell registry in Keel; fleet URLs from the tenant's cell | M |
| 5.2 Signed service tokens replacing shared feed and intake keys | M |
| 5.3 Tenant export, import and delete, including files | L |
| 5.4 Dedicated-cell runbook and provisioning script | M |
| 5.5 Require tenant on keel's concrete tables | S |

### Phase 6 — Later

Per-tenant hostnames and branding across products (M); per-tenant encryption keys (L); convergence of the separate `Agency` models (M).

## 5. Migrating existing data

All existing data in a product database becomes one tenant. Per product, in separate deploys:

1. **Add** a nullable `tenant` column to each customer-owned table. Safe under the old code.
2. **Backfill** with a data migration that follows the "Data Patterns" rules in `CLAUDE.md`:
   - The home tenant is named by a required setting. The migration stops with an error if the setting is missing or the organization row does not exist. It never guesses.
   - It refuses to run if the database already shows more than one customer and no explicit mapping was given.
   - It updates only rows where the tenant is null, in batches, so a re-run changes nothing.
   - Reverse is `RunPython.noop`.
3. **Verify** with `check_tenancy --assert-no-null` in CI and at startup. Startup failures are fatal, so a failed check stops the deploy and the previous image keeps serving.
4. **Adopt** in code: managers, middleware, feeds, exports, commands. Optionally run first in a mode that logs a query without tenant context instead of refusing it.
5. **Constrain**: make the column required and replace global unique constraints with per-tenant ones, building the new index before dropping the old.
6. **Enforce**: create the policies and switch the application to the restricted role. Ship this alone; switching the role back is the rollback.

Before step 2 each product database needs an `Organization` row for the real customer with the same slug as in Keel. A command creates it from the setting.

## 6. Rollout through the release mechanism

1. keel changes land with fragments; a maintainer cuts a tag.
2. Renovate bumps each product's pin. Behaviour does not change, because the primitives are dormant.
3. A product adopts in its own pull request with its own migrations and tests. The pin bump lands separately, first.
4. keel-side tightening (5.5) ships only after `check_suite_versions` shows every product on a keel that has backfilled.
5. Each enforcement step is one product and one deploy.

## 7. CI gates

- `check_tenancy`.
- The two-tenant leak harness, required for every product that has adopted.
- An allow-list test for `platform_context` and `all_tenants`.
- Delivered through keel's reusable security workflow so the gates arrive with the pin bump.

## 8. Not determined

- The database role each product currently connects as, and whether media storage is durable.
- Whether the hosting platform supports wildcard custom domains.
- Primary key types per model, which sizes the export and import work.
- Query performance with the tenant predicate; no measurements were taken.
