# Delivery, parallel agents and initial backlog

Version 1.0 | Owner: delivery coordinator | All implementation tasks initially unstarted

## Working method
Use short iterations and small complete slices through frontend, API, domain logic and persistence. Each slice has a demonstrable outcome. Build the common foundation first, then parallelize the three features. Working software and honest evidence determine progress.

Board: Backlog → Ready → In progress → Review → Integrated → Done. Track blocked reason and dependency explicitly. Begin with at most one active implementation task per feature agent. Reduce concurrency when RAM, external API budgets or coordination becomes the bottleneck.

## Roles
Product owner: user priorities and scope decisions.
Coordinator: prepares tasks; owns shared changes; coordinates contracts, migrations and integration; keeps backlog current.
Feature agents: implement bounded planner, journeys or home-air slices across their separate frontend/backend feature paths.
Reviewer: reviews acceptance, privacy, calculations and integration evidence; may be a focused separate session.

Start with a coordinator during Iteration 0. After the foundation, use up to three feature agents and a coordinator only when the machine can support them. Do not launch extra sessions merely because the tool allows them.

## Branches and worktrees
Protect main as the reviewed working baseline. Use short-lived task branches such as feat/planner-add-routine, feat/journeys-routing-fallback and feat/home-air-profile. Give each concurrent editing agent its own branch and Git worktree. Do not switch branches under another agent or let all agents edit the same working directory.

Antigravity's new-worktree mode is the preferred interface when available; normal Git worktrees are the fallback. Worktrees isolate checked-out files, not external databases, ports or provider quotas. Use 02_ARCHITECTURE.md's local resource rules.

Task workflow: latest main → task branch/worktree → focused implementation → checks → pull request → review → current-main merge candidate checks → merge. Update remaining branches after shared changes. Do not keep one permanent branch for all frontend and another for all backend, or a giant branch per entire feature.

Use a temporary integration/iteration-N branch from current main to combine related proposals and run cross-feature checks. Return fixes to owning branches. A passed older combination does not prove a later merge is safe. Recheck the actual candidate after material changes; use sequential merges and CI, or a supported merge queue if useful. Integration branches are disposable validation candidates, not a competing source of truth.

## Shared-file coordination
Coordinator owns lockfiles, shared settings, API composition, authentication, global styles/tokens, generated-client tooling and migration integration. A feature task declares any proposed shared-file change before editing. Feature agents keep feature-specific components/styles in their assigned folders.

New database migrations require a declared parent and reviewed schema ownership. Reconcile parallel Alembic heads deliberately; never delete an applied migration or wipe a database to hide conflicts. Validate clean installation and upgrade from the current main schema. Dependency changes are coordinated and lockfiles regenerated with the chosen manager, not manually reconciled line by line.

## Task template
Use the following fields in an issue or a later prompts/tasks/<task-id>.md file. Additional task files are future records, not part of this initial ten-document pack.

- Task ID, title, iteration, owner, branch/worktree and base commit.
- User outcome and requirement/feature references.
- Inputs and documents to read.
- In-scope behavior; explicit exclusions; owned paths; shared changes requiring coordination.
- Dependencies and open decisions, with blocked status when necessary.
- API/data/AI contract changes and representative fixtures.
- Acceptance criteria, critical failure cases and required checks.
- Time/attempt boundary for investigations; stop condition and fallback.
- Handoff: changed behavior, commit, commands/results, screenshots if useful, known limitations, next dependency.

Agents may not invent a passed check. A blocker report should identify the failing assumption, evidence, impact and smallest next action. Continue independent useful work without silently overriding the blocked decision.

## Initial backlog
| ID | Outcome | Dependency | Initial status |
| --- | --- | --- | --- |
| I0-01 | Inspect machine and pin compatible runtimes/dependency tooling; confirm rules discovery | None | Ready |
| I0-02 | Select authentication/session and household/guardian access model | I0-01; requirements review | Backlog |
| I0-03 | Verify target-region Google routes, eco eligibility, fallback, credentials, cost and terms | Target location and credential availability | Backlog |
| I0-04 | Select environmental source, AQI convention, freshness and spatial limits | Target location | Backlog |
| I0-05 | Verify hosted AI model/SDK, structured response and bounded failure path | Credential availability | Backlog |
| I0-06 | Review initial home-air guidance and evidence applicability | F06 research | Backlog |
| I0-07 | Agree first-slice contracts, database conventions and deployment feasibility | Findings above | Backlog |
| I1-01 | Separate runnable applications, native PostgreSQL, manifests, lockfiles and env examples | I0-01 and relevant decisions | Backlog |
| I1-02 | Real login/logout, household access and persisted simple routine | I0-02, I0-07, I1-01 | Backlog |
| I1-03 | Shared UI, error states, contract generation, focused CI and early staging | I1-01 onward | Backlog |
| I2-F01 | Add/edit/view one-off routines with permission checks | Working foundation | Backlog |
| I2-F02 | Real route selection, eco eligibility and ordinary fallback | Working foundation; I0-03 | Backlog |
| I2-F06 | Home profile save/edit and evidence-linked initial plan | Working foundation; I0-04/05/06 | Backlog |
| I3-F01 | Duplicate-request clarification and constrained reassignment proposals | I2-F01; relevant contracts | Backlog |
| I3-F02 | Permitted matching, invitation/approval and full-trip comparison | I2-F02; baseline method | Backlog |
| I3-F06 | Feasible alternatives and accepted home actions | I2-F06 | Backlog |
| I4-01 | Cross-feature accepted actions and stale-state handling | Relevant feature slices | Backlog |
| I5-01 | Resilience, accessibility, deployment and release evidence | Integrated required features | Backlog |

## Definition of ready
Outcome is bounded; feature references and relevant contracts are known; required credentials/data are available or a labelled fixture scope is agreed; ownership is clear; acceptance and failure cases are explicit. A fixture-only task must not claim production integration.

## Definition of done
The intended user action works through the real layers, persists correctly, survives refresh, enforces access and handles material failures. Required checks pass for the reviewed commit; contract/migration changes are integrated; limitations and evidence are recorded. AI-led functionality includes a real bounded provider verification before its integration gate is considered complete.

## Verification strategy
Backend: permissions, domain constraints, calculations, stale-state rejection and relevant transaction behavior. Frontend: significant input/error/approval interactions. Browser: a few critical integrated journeys, narrow viewport and keyboard use. Integration: controlled provider fixtures for repeatability plus bounded real-provider probes. Do not rerun a full suite after a text-only change unless it affects executable behavior.

No required test-count/coverage percentage. Run focused checks first, then required integration checks once. Broaden testing when a change, failure or unresolved risk justifies it. Set local concurrency conservatively and do not leave browser runners running.

## Iteration review and release
Demonstrate working outcomes and unresolved cases, record the actual commit, choose the next smallest useful task, and update decisions. Deploy the first usable slice early. Verify official competition requirements, deadline/time zone and submission fields before release; none are assumed in this pack. Publication, external messages and submission require the corresponding user authorization.
