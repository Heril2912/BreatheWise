# BreatheWise — Iteration 1 Shared Foundation Completion Report

**Prepared:** 22 November 2026 (Asia/Kolkata)  
**Version:** 1.0  
**Purpose:** Common handoff for agents beginning feature development on separate Git branches.  
**Status:** Iteration 1 delivery baseline, with evidence qualifications below. This is not a production-readiness certificate.

## 1. Executive outcome

Iteration 1 established the common foundation intended to support BreatheWise's Family Day Planner, Sustainable Journeys, and Home Air Action Plan. The work progressed from focused authentication screens to household membership, application-level guardianship, privacy defaults, shared dashboards, data integrity, and final verification.

Feature branches should extend this foundation rather than create separate authentication systems, role portals, household models, privacy rules, or dashboard shells.

**Evidence boundary:** The user has progressed through the iteration and requested its completion report. The latest supplied implementation handoff is Phase 1D.3. It reports live household/guardian data and passing checks. Phase 1E and 1F implementation prompts were issued, but their resulting handoffs, current repository, final commit, and final acceptance results were not supplied for this report. Consequently, this report distinguishes reported implementation from requirements whose final evidence must be checked in the repository. Missing evidence is not a finding that the implementation is missing.

## 2. Sources and authority

| Source | Use and limitation |
| --- | --- |
| Conversation decisions through 22 November 2026 | Current product direction, phase scope, privacy decisions, temporary development policy, and branch-based next steps |
| Supplied phase-1a.5-handoff.md | Reports initial UI completion; explicitly defers persistent authentication/authorization |
| Supplied phase-1d.3-handoff.md | Latest supplied implementation evidence; reports shared shell, live dashboard sources, guardian flows, privacy/security modals, and checks |
| Earlier research.md | Product/architecture context; its no-Docker setup decision is superseded |
| Phase 1B–1F prompts in this conversation | Required implementation and verification scope; prompts alone do not prove completion |

Authority order for incoming agents: applicable user instructions and repository instructions; actual current code/migrations and approved contracts; latest relevant implementation handoffs; this summary; historical proposals. Resolve contradictions explicitly. Do not resurrect the rejected original Phase 1A preview or its superseded “approved foundation” specification.

## 3. Iteration scope and completion record

| Phase | Scope delivered or required | Evidence status |
| --- | --- | --- |
| 1A.1–1A.5 | Login; registration/recovery; household onboarding; administrator/member dashboard UI | Reported implemented in supplied 1A.5 handoff |
| 1B | Persistent adult accounts, recovery codes, server sessions, frontend authentication integration | Required baseline; inspect implementation and 1B handoff |
| 1C.1 | Household creation, memberships, active context, authorized dashboard data | Later live data reported in 1D.3; inspect detailed tests/migrations |
| 1C.2 | Invitations, joining, role changes, removal/leave, last-administrator protection | Administrator management reported in 1D.3; concurrency details require repository evidence |
| 1C.3 | Managed children, explicit guardianship, privacy defaults, membership dependencies | Profile/guardian/privacy integration reported in 1D.3; inspect invariant tests |
| 1D.1–1D.3 | Shared shell; refined administrator/member experiences; responsive/accessibility consistency | Reported completed in supplied 1D.3 handoff |
| 1E.1 | Request lifecycle, scoped caching, cancellation, targeted refresh | Prompt issued; final implementation evidence not supplied |
| 1E.2 | Transactions, constraints, concurrency, idempotency, stale-edit protection | Prompt issued; final implementation evidence not supplied |
| 1E.3 | Measured queries/payloads, bounded lists, connection efficiency | Prompt issued; measurements not supplied |
| 1F.1 | Integrated flow verification and defect fixes | Prompt issued; final results not supplied |
| 1F.2 | Browser acceptance, reproducible setup, iteration closure | Prompt issued; final acceptance document not supplied |

## 4. Product and technical foundation

### Stack and local operation

- Frontend: React, TypeScript, Vite; vanilla CSS tokens and component styles.
- Backend: FastAPI and Pydantic; modular services and persistence boundaries.
- Persistence: PostgreSQL, SQLAlchemy, Alembic.
- Separate frontend/ and backend/ applications.
- Backend-local backend/.venv; pip-based dependencies, no uv requirement.
- Docker PostgreSQL on the Mac; native PostgreSQL remains a supported development alternative through configuration.
- Hosted Gemini belongs behind a future backend adapter; feature implementation must not introduce browser-side privileged provider secrets.

Preserve the established commands:

```bash
docker compose up -d postgres
docker compose stop
```

BreatheWise's existing development database uses its own configuration on port 5432; ai-hiring uses a separate configuration on port 5433. These are session-recorded values, not a reason to overwrite current environment files. Do not modify ai-hiring containers/databases or print credentials. Retain the existing PostgreSQL 16 Alpine setup unless a separately authorized migration is required.

### Identity and sessions

Adults have individual accounts. Children have managed profiles without credentials. The baseline requires server-managed opaque sessions, protected cookies, server-side revocation/expiry, CSRF protection, and exact credentialed development origins.

Passwords require adaptive hashing. Recovery codes are single-use, high-entropy secrets whose plaintext is shown only at issuance. Recovery, code consumption, password replacement, and session revocation must have consistent transactional behavior.

Email ownership is unverified until a real verification flow exists. Email hints cannot prove invitation recipient identity. No email delivery should be claimed without implementation.

### Household authorization

Roles are scoped to each household. An adult may be an administrator in one and a member in another. Membership IDs, URL parameters, cached role flags, and hidden UI controls do not authorize operations.

The foundation requires active membership and record-specific permission checks on every protected operation, safe response filtering, last-administrator protection, and revocation after membership loss. Removing household membership does not delete the adult's account or unrelated memberships.

### Guardianship and privacy

Guardianship is an explicit application relationship, not verified legal authority and not a consequence of administrator status. The baseline requires explicit acceptance by an additional guardian and protection against an active child losing all active guardians.

Non-guardian administrators must not receive private child details or infer them from counts, summaries, errors, or navigation. Ordinary adult directories disclose permitted display names/roles, not private emails.

Privacy defaults distinguish:
1. Detail visibility: private, selected adults, household.
2. Permission to participate in future matching.
3. Permission to use busy intervals for future scheduling.

Saving defaults does not implement planner/route processing or automatically authorize every future record. Feature contracts must define per-record visibility, consent, and changes to existing records.

## 5. Current interface and reported integration

The 1D.3 handoff identifies:

| Component/source | Reported responsibility |
| --- | --- |
| HouseholdShell.tsx | Shared workspace, navigation, household context, account controls |
| AdminDashboardPage.tsx | Household administration overview and existing management actions |
| MemberDashboardPage.tsx | Member overview, directory, guardian attention, personal controls |
| HouseholdPrivacyModal | Current adult's own household privacy preferences |
| AccountSecurityModal | Account/security access |
| getHouseholdMembers(householdId) | Permitted adult directory |
| getChildProfiles(householdId) | Caller-authorized managed profiles |
| getMyPendingGuardianInvitations(householdId) | Intended recipient's pending proposals |

These names are implementation references from the supplied handoff, not guarantees that later refactors retained them.

Reported routes include /dashboard, /household/admin, and /household/member. /dashboard must resolve real session and household membership, never default to a synthetic member. Inspection URLs using ?fixture=1 were documented: verify they are development-only and cannot bypass production authorization.

Future features should use ordinary product labels. Keep internal F01/F02/F06 identifiers out of user-facing navigation. Do not fill incomplete features with fake tasks, AQI, trips, impact figures, or success messages.

## 6. Data-handling invariants feature branches must preserve

- Validate input and authorize on the backend independently of frontend validation.
- Filter permitted records/fields before returning them or constructing AI context.
- Scope frontend data by current user, household, and record where appropriate.
- Prevent late responses from restoring data after account/household changes or logout.
- Keep one-time secrets out of general caches, URLs, analytics, and browser persistence.
- Distinguish empty, unavailable, forbidden, stale, and uncertain-write outcomes.
- Use explicit transaction boundaries for related changes; never display success for a partial save.
- Enforce uniqueness and referential integrity in PostgreSQL where appropriate.
- Protect cross-row invariants with transaction-safe concurrency logic.
- Detect stale consequential edits rather than silently overwriting.
- Retry writes only when their server-backed semantics make repetition safe.
- Store instants in UTC and retain appropriate IANA time-zone context.
- Preserve versions, units, provenance, and unknown/null semantics in future feature records.
- Update executable API contracts and frontend types together; do not hand-edit generated files.

The precise implementations and test evidence for 1E must be checked before relying on them.

## 7. Verification evidence and limitations

The supplied Phase 1D.3 handoff reports the following historical results:

| Check | Reported result |
| --- | --- |
| Frontend TypeScript/build | Passed; 40 modules |
| Frontend lint | Zero errors/warnings across 22 files |
| Backend Ruff lint/format | Passed |
| Backend pytest | 34 passed in 11.62 seconds |

These results were reported by the implementation agent at that checkpoint. They were not rerun for this report, do not describe the latest post-1F state, and do not independently prove complete authorization/concurrency/accessibility coverage.

The handoff supplies manual review instructions, but does not establish that all manual checks were performed. No final 1E performance measurements, 1F consolidated results, production deployment evidence, or explicit final user acceptance were supplied here.

### Known retained limitation

The user intentionally kept a temporary development password policy. The 1D.3 handoff reports minimum 8 characters and the earlier handoff maximum 128, with configuration in frontend/src/shared/passwordPolicy.ts and backend/app/core/config.py. Confirm current values in code. Preserve authorized local testing behavior; verify production protection separately. Strengthening a rule does not strengthen already-created test passwords.

Other scope limits: no email verification/delivery unless subsequently implemented; bearer invitations require private sharing; application guardianship is not legal verification; archive is not permanent deletion; domain-feature privacy processing remains to be implemented.

## 8. Parallel feature branch plan

The user has chosen separate branches for subsequent agents. The following is the recommended ownership split, not a claim that branches already exist.

| Branch | Feature ownership | Reuse from common foundation |
| --- | --- | --- |
| feature/f01-family-planner | Activities, responsibilities, proposals, accepted changes | Identity, memberships, privacy defaults, versions, household context |
| feature/f02-journeys | Trips, voluntary matching, route adapter, impact assumptions | Same foundation; explicit matching consent and eligible participants |
| feature/f06-home-air | Home profile, reviewed guidance, accepted home actions | Household access, personal permissions, shared interface/data patterns |

Keep feature views/modules namespaced. No branch should create a second login, household membership table, global administrator flag, or incompatible error envelope.

A designated integration owner coordinates shared changes to:
- Authentication/session/CSRF and authorization helpers.
- Shared shell, tokens, account/context state, and global routing.
- Dependency manifests/lockfiles.
- API generation and shared schemas.
- Migration integration and cross-feature interfaces.

Shared ownership is coordination, not a ban on necessary fixes. Propose the change, agree scope, and ensure every dependent branch receives it.

### Cross-feature interfaces

Planner owns responsibility/proposal rules. Journeys owns route feasibility and journey data. Home air owns evidence-backed recommendations and accepted home actions. Call another module's application interface rather than writing directly into its records.

Agree request/response, permissions, transaction boundaries, and retry semantics before cross-feature work. AI cannot authorize assignments, manufacture route facts, or directly bypass persisted business rules.

## 9. Branch creation and local isolation

First select a verified common commit containing the intended Iteration 1 work. Do not create branches from different unreviewed local states. Record the exact commit in the repository completion document. No SHA is available in the supplied evidence.

From a clean, current local main that already contains the chosen baseline, example commands are:

```bash
git status --short
git rev-parse HEAD
git worktree add -b feature/f01-family-planner ../BreatheWise-f01 main
git worktree add -b feature/f02-journeys ../BreatheWise-f02 main
git worktree add -b feature/f06-home-air ../BreatheWise-f06 main
```

Examples only: no commits, branches, worktrees, tags, or pushes were created for this report. If branch/path names already exist, inspect and reuse or choose alternatives rather than overwriting.

Worktrees isolate files, not databases, ports, or environment variables. If several agents run applications:
- Use separate logical development/test databases and environment files.
- Use unique frontend/backend ports with matching API/CORS configuration.
- Never run destructive tests against another branch's database.
- Share one PostgreSQL server where practical; do not start unnecessary servers.
- If resources are limited, edit in parallel but serialize heavy verification.

## 10. Migration and merge discipline

Each feature owns its schema changes, but Alembic history is shared.

- Generate revisions from the actual branch baseline.
- Do not edit another branch's already-applied migration.
- On integration, inspect migration heads and schema compatibility.
- Do not assume an Alembic merge revision resolves incompatible DDL.
- Test integrated migrations against a fresh isolated database and the required upgrade path.
- Do not modify another worktree's database while reconciling branches.

Before integration: update against the common branch using the repository's agreed merge/rebase policy, resolve conflicts deliberately, regenerate clients, and run affected tests/build checks. Avoid rewriting shared published branch history without coordination.

Every feature handoff should include changed contracts/migrations, permissions, fixtures versus live integration, checks actually run, limitations, and dependencies on other branches.

## 11. Entry checklist for every incoming agent

1. Read applicable repository instructions, latest completion/handoffs, and assigned feature scope.
2. Confirm branch/worktree, baseline SHA, git status, environment, ports, and database.
3. Inspect the real common implementation and generated-contract workflow.
4. Preserve identity, household, guardian, privacy, and integrity invariants.
5. Agree shared-file/contract changes with the integration owner.
6. Build only the assigned feature slice, with honest loading/failure/empty states.
7. Verify relevant success, authorization, failure, persistence, and concurrency boundaries.
8. Deliver a focused reviewable branch handoff; do not claim unperformed checks.

## 12. Closure assessment

**Report status:** Suitable as a common orientation and branch handoff reference.  
**Engineering closure evidence:** Partial in the supplied material; latest direct handoff is 1D.3.  
**Before declaring a verified common baseline:** Check the repository's 1E/1F evidence, unresolved blockers, fixture isolation, migration state, temporary-policy production guard, and exact baseline commit.  
**User acceptance and deployment:** Not asserted by this report.

The next work can proceed on separate feature branches once the integration owner confirms the common commit and records any remaining limitations. This report does not approve deployments, activate obsolete rule packs, or certify production readiness.

