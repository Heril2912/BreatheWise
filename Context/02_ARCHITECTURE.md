# Architecture and resource-conscious local environment

Version 1.0 | Owner: platform coordinator

## Approved stack
| Layer | Choice |
| --- | --- |
| Browser application | React, TypeScript, Vite |
| UI styling | Vanilla CSS design tokens with component/feature styles |
| API | FastAPI and Pydantic |
| Persistence | PostgreSQL, SQLAlchemy, Alembic |
| AI | Hosted Gemini through a replaceable server-side adapter |
| External integrations | Google Routes; air/weather provider selected by feasibility research |
| Checks | pytest, Vitest, Playwright where behavior warrants them |
| Repository automation | GitHub Actions if repository is hosted on GitHub |

Docker and Compose are removed by explicit user decision. MongoDB and MySQL do not replace Docker: they are alternative databases. PostgreSQL remains selected. No local database engine substitution merely to simplify a test; PostgreSQL behavior must be checked against PostgreSQL.

## Dependency decisions at kickoff
Select a mutually compatible supported Python runtime, Node runtime, PostgreSQL release, libraries and SDK. Record exact choices in the decision register, runtime configuration and lockfiles. Do not copy stale version numbers from this pack. Default to npm with its lockfile for frontend and uv with pyproject.toml/uv.lock for backend; verify these tools on the user's machine during I0-01. Do not maintain competing dependency managers or parallel requirement sources.

Add React Router when page navigation is introduced. Keep ordinary UI state local initially; introduce a query/state library only for an identified need. Use established authentication primitives or an identity provider after the authentication feasibility decision. Do not invent password hashing, cryptography or token protocols.

## Repository boundary map
| Path | Ownership |
| --- | --- |
| frontend/src/app/ | Shell, navigation and authenticated application context |
| frontend/src/components/ | Shared presentation components |
| frontend/src/features/planner/ | F01 UI |
| frontend/src/features/journeys/ | F02 UI |
| frontend/src/features/home-air/ | F06 UI |
| frontend/src/api/ | Generated types/client and transport integration |
| backend/app/core/ | Settings, security helpers, database session and safe errors |
| backend/app/modules/identity/ | Authentication integration |
| backend/app/modules/households/ | Membership and shared access |
| backend/app/modules/planner/ | Activities and planner proposals |
| backend/app/modules/journeys/ | Trips, invitations, impact |
| backend/app/modules/home_air/ | Profiles, recommendations and actions |
| backend/app/providers/ | Routing, environmental data and AI adapters |
| backend/app/ai/ | Runtime prompts and output validation |
| backend/alembic/ | Reviewed database migrations |
| backend/tests/ and frontend/tests/ | Layer-specific tests |
| tests/e2e/ | Cross-application checks |
| contracts/ | Generated OpenAPI snapshot and representative fixtures |
| prompts/ | Development context and task records |

Each application has its own dependency manifest, lockfile, environment example and build process. Future setup README and scripts describe the actual working commands after scaffold creation; they are implementation outputs, not missing files in this ten-document pack. There are no Dockerfiles or compose files in the planned setup.

## Native local process model
Use one native PostgreSQL server, one FastAPI development process, and one Vite process. Use a backend-local Python environment. Privileged provider calls run on the backend. Do not start local LLMs, Redis, queue workers or observability stacks by default. Run a browser test session only when needed; cap local parallel test workers and stop abandoned development processes.

Start with one running full application environment at a time. Other agents can edit and run focused checks in their worktrees. If the machine cannot support concurrent agents comfortably, reduce active sessions and serialize heavy tasks; no promise of a fixed RAM footprint is made.

Logical database isolation can use a separate development/test database per worktree within the same PostgreSQL server. Separate database names, credentials/access where needed, unique backend/frontend ports, and per-worktree environment files prevent collisions. Test reset tools must refuse production or shared household databases. Do not launch one database server for every agent.

If native PostgreSQL is impractical, research a hosted development PostgreSQL instance. Do not provision paid resources or upload personal household data merely to finish setup. A hosted option has connectivity, latency, security and cost trade-offs requiring an explicit recorded choice.

## Modular backend
Use a modular monolith with routers → application services → domain rules → repositories/provider adapters. Domain calculations must not depend on UI rendering or provider SDK types. Provider responses are normalized into internal schemas. Avoid generic abstraction layers with no second use.

Modules own their records and expose application interfaces. Cross-feature actions call these interfaces instead of bypassing another module's invariants. Home actions becoming planner activities use a stable source link and idempotent operation. Journey acceptance and related task changes must not create half-applied confirmations. Choose an appropriate transaction boundary while implementing the contract.

## Shared foundation and ownership
Coordinator owns dependency manifests/lockfiles, application entry points, root router composition, shared design tokens, authentication, migration integration, global error types and generated-contract tooling. Feature agents may propose changes to those files through a coordinated task. Ownership coordinates work; it does not prohibit an authorized bug fix.

Implement only the minimal shared mechanisms actually needed by the first slice. Do not build a universal workflow engine before implementing one real proposal flow. In-app notifications can begin with ordinary polling or refresh; real-time infrastructure requires a concrete need.

## Browser/API separation
Browser calls the configured API URL and never accesses PostgreSQL directly. Define exact development CORS origins. Choose a documented authentication method and apply its cookie/CSRF or bearer-token protections consistently. Production requires TLS and appropriately protected sessions. Browser map display keys, if required, are public credentials with strict restrictions; privileged server credentials remain server-side.

## Failure and deployment behavior
Provider failures preserve saved data and manual controls. Use request deadlines, bounded retries and safe logs. Log request IDs, provider status and timings while redacting tokens, exact private addresses and unnecessary profile content.

Deployment must support separate frontend and backend builds and durable PostgreSQL. Hosting remains open in Iteration 0. Do not assume an ephemeral application disk stores durable records. Prefer a host with source-based builds if avoiding local container tooling. Verify costs, idle behavior and migration execution before selecting a deployment platform.
