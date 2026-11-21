# Decision register and Iteration 0 feasibility

Version 1.0 | 21 November 2026 | Owner: coordinator

## Evidence honesty
This pack establishes decisions and check procedures. It contains no executed feasibility results, working code, measured RAM figures or verified credentials. Mark checks Pending until evidence exists. Distinguish user decisions, source-supported facts, recommendations and assumptions. An official documentation page is not proof that the user's billing account or target location can access a feature.

## Decisions
| ID | Status / origin | Decision and rationale |
| --- | --- | --- |
| D-01 | Approved: user | Remove Docker due to local RAM constraints. Native local processes are the default. |
| D-02 | Approved: user | Retain React/TypeScript/Vite, FastAPI/Pydantic, PostgreSQL/SQLAlchemy/Alembic and hosted AI. |
| D-03 | Approved: user | Frontend/backend are separate folders and applications. |
| D-04 | Pack recommendation | One repository, modular backend and short task branches/worktrees support coordinated delivery. |
| D-05 | Approved product direction | F01 planner, F02 journeys, F06 home-air; recipes and rejected conflict detector excluded. |
| D-06 | Approved: user | Eco-routing first for eligible requests; ordinary routing for conflicts/incompatibility/failure. |
| D-07 | Approved product direction | Matching permission, visibility, constraints and acceptance are enforced before changes. |
| D-08 | Pack recommendation | Root AGENTS.md plus nine prompt documents; backlog/task template live in delivery document. |
| D-09 | Pack recommendation | One native PostgreSQL server; isolated logical databases and serialized heavy local checks. |
| D-10 | Proposed default; verify I0-01 | npm frontend and uv backend dependency tooling; pin supported compatible versions. |

## Feasibility checks and evidence required
| Check | Procedure | Passing evidence / response to failure | Status |
| --- | --- | --- | --- |
| Rules discovery | Open repository root and inspect active instructions; ask agent to identify scope and no-Docker rule | Correct discovered entry point; explicit attach/resolve if absent | Pending |
| Machine capacity | Inspect OS, architecture, available memory and installed tools without printing secrets | Supported runtime matrix and comfortable process budget; serialize if overloaded | Pending |
| Native database | Verify install/start/connect, isolated dev/test databases and local access settings | Connection and minimal transaction result; research hosted alternative if native install unsuitable | Pending |
| Authentication | Compare reuse vs established library/provider; define session/logout and recovery | Chosen documented flow with household access examples | Pending |
| Google routing | Confirm target-region/mode coverage, credentials and enabled APIs; test eligible and fallback requests | Sanitized real result and fallback reason; record unsupported capabilities honestly | Pending |
| Air/weather | Check coverage, pollutants, units, timestamps, AQI convention, grid/station resolution and permitted use | Representative response with freshness and spatial limits; reduce claims if coarse/unavailable | Pending |
| AI | Verify supported model/SDK and structured-output validation with a minimal request | Valid result plus bounded invalid/timeout handling; no fixture presented as live | Pending |
| Home evidence | Review official source-control, ventilation and filtration guidance | Approved source IDs with applicability and limits | Pending |
| Deployment | Verify source-based frontend/backend builds, durable DB, secrets, migration and cost | Recorded feasible deployment path without requiring local Docker | Pending |

Probe one representative request for each high-risk integration, not an exhaustive benchmark. Set a task-specific time and cost boundary before a probe. No credentials means blocked live verification, not permission to fabricate results. Continue contracts or fixtures explicitly labelled as such.

## Open decisions before dependent implementation
- Target city/country and first demonstration travel mode. Do not infer target region solely from the user's location.
- Exact runtime/library versions and local process/worker limits.
- Authentication, recovery, session expiration and guardian/driver eligibility.
- Environmental provider, AQI convention, freshness policy and regional applicability.
- Google capabilities, licensing, allowed storage and quota/cost ceilings.
- Impact baseline inputs, estimation factors, uncertainty and completion evidence.
- Deployment host and notification delivery scope. In-app is the initial recommendation; email/SMS are not implicit requirements.
- Retention/deletion for profiles, private locations, provider data and AI metadata.

## Research and capability sources
URLs are reference starting points, not vendored guarantees. Recheck capabilities before implementation. Official Antigravity and Google Routes pages were consulted while preparing this pack on 21 November 2026; remaining sources are starting references for the assigned probes.

| Source | Use and limitation |
| --- | --- |
| Uploaded PromptWars_Universal_Project_Blueprint.docx | Working method and stack; earlier example files are consolidated here; current user instructions override defaults. |
| https://antigravity.google/docs/rules/ | Rule discovery and activation; verify installed surface/version. |
| https://antigravity.google/docs/projects | Worktree modes; interface and availability may differ. |
| https://git-scm.com/docs/git-worktree | Concurrent checkout mechanics; no isolation of external processes. |
| https://developers.google.com/maps/documentation/routes/eco-routes | Eco-routing eligibility and restrictions, including intermediate waypoints; recheck region/mode and billing. |
| https://fastapi.tiangolo.com/advanced/generate-clients/ | Generated API/client approach; verify installed schema/tool versions. |
| https://www.postgresql.org/docs/current/datatype-json.html | JSONB capabilities; does not justify storing all records as unstructured JSON. |
| https://alembic.sqlalchemy.org/en/latest/branches.html | Migration branches and reconciliation. |
| https://ai.google.dev/gemini-api/docs/structured-output | Structured generation; independently enforce domain validity. |
| https://www.epa.gov/indoor-air-quality-iaq/guide-air-cleaners-home | Home filtration/source-control guidance; apply within actual household and regional context. |
| https://www.airnow.gov/aqi/aqi-basics/ | US AQI context; not interchangeable with Indian AQI. |
| https://cpcb.nic.in/ | Starting point for Indian official air-quality conventions; locate current relevant guidance during research. |

## Research entry template
ID; question/claim; classification; primary source and date; checked date; representative input; sanitized observed result; limitations; cost/access dependencies; decision affected; owner; status; next review trigger. Preserve unknowns instead of filling them with guessed facts.

## Decision update template
ID; prior decision; new decision; reason/evidence; product and contract effects; affected documents; owner/date. Current approved constraints remain in effect until changed by an authorized decision.

## Iteration 0 exit
We know the target environment and essential integration availability; have a feasible authentication and deployment direction; understand regional routing and environmental limitations; can explain the three feature flows and AI boundary; and can assign the foundation slice without unresolved foundational choices. A blocked capability is resolved by a documented scope/fallback decision. Detailed feature algorithms can still be refined in their own bounded research tasks.
