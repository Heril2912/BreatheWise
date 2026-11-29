# BreatheWise — Code Quality and Repository Cleanup

**Prepared:** 29 November 2026 · Asia/Kolkata  
**Purpose:** detailed implementation prompt for Antigravity's next code-quality phase.  
**Scope:** directory ownership, frontend/backend maintainability, React/voice warnings, navigation consistency, unused files and minimal necessary comments.

## Review of the supplied response

Antigravity reports that it removed Journey and Home Air frontend pages, introduced `CompactAqiDisclosure`, updated accessibility behavior, deleted several unreferenced components and removed some backend imports. It reports a passing frontend build, Python compilation and 27 passing in-process/mocked tests.

That is useful progress, but it does not yet establish project-wide code quality:

- The lint report still lists **28 warnings**, described as pre-existing and involving voice/React hooks. Their exact diagnostics and runtime implications were not supplied. Do not assume they are harmless or that all are the same warning.
- The response describes selected deletions and import cleanup, rather than a complete inventory of active, obsolete, generated and historical files.
- Several heavily edited orchestration/UI files warrant responsibility-level review. Large reported line ranges identify inspection targets; file length alone does not prove poor design or justify splitting everything.
- The response explicitly leaves browser/VoiceOver, forced-colors and live PostgreSQL/LM Studio/Kokoro/Open-Meteo behavior unverified. The 27 passing tests do not establish those outcomes.
- This conversation contains the implementation report and planning documents, not the current application source or complete repository tree. The map below is grounded in the report and must be confirmed in Antigravity's workspace.

The supplied PromptWars blueprint favors clear boundaries, small authoritative documentation and evidence based on actual behavior. It does **not** establish an official requirement to fill source files with comments or achieve an arbitrary score/test count. The latest user preference supersedes the earlier blanket comment-removal direction: keep brief comments when they explain a necessary invariant, unusual constraint or non-obvious reason.

## Directory map grounded in the response

Paths below are repository-relative. They are known inspection targets, not a claim that their present contents were independently audited.

| Reported location | Intended responsibility and next review |
| --- | --- |
| `frontend/src/app/App.tsx` | Application composition, authenticated navigation and page selection; inspect scattered destination definitions and excessive orchestration |
| `frontend/src/features/navigation/DualRailSidebar.tsx` and its CSS | Navigation presentation and interaction; inspect repeated entries, leftover page branches and accessibility state |
| `frontend/src/features/household/HouseholdShell.tsx` | Household-scoped shell, active context and shared layout; inspect duplicated navigation/lifecycle responsibilities |
| `frontend/src/features/assistant/AssistantPage.tsx` and its CSS | Assistant integration; inspect the boundary between transcript rendering, proposal actions, speech lifecycle and transport/state coordination |
| `frontend/src/components/CompactAqiDisclosure.tsx` and its CSS | Compact AQI presentation; retain one authoritative renderer and check all result states |
| `frontend/src/features/planner/DailyAgendaView.tsx` | Agenda interaction and rendering; inspect repeated date/status/action mapping and oversized render branches |
| `frontend/src/features/planner/ActivityFormModal.tsx` | Activity input/review; inspect form state, validation, update omission semantics and dialog behavior |
| `frontend/src/features/household/AdminDashboardPage.tsx`, `ManagedProfilesSection.tsx`, `HouseholdPrivacyModal.tsx` | Administrative/profile/privacy views; preserve role and guardian boundaries while reducing repeated UI logic |
| `frontend/src/features/auth/` | Authentication/recovery/account security; preserve session and accessible input behavior |
| `frontend/src/features/onboarding/` and `frontend/src/features/landing/` | Entry flows and product navigation/copy; remove obsolete destinations without damaging onboarding |
| `frontend/src/api/` | Existing authenticated transport/contracts; preserve CSRF, request cancellation, deadlines and safe errors |
| `frontend/src/styles/main.css`, `tokens.css` | Global foundations and tokens; keep feature-specific rules beside their feature |
| `backend/app/ai/forecast_cache.py`, `prompt.py`, `speech_formatter.py` | Existing forecast/prompt/speech owners reported in the response; inspect actual imports and contract boundaries before moving anything |
| `backend/app/modules/planner/` | Planner ownership described in the project plan; confirm current routers/services/domain/persistence structure |
| `tools/` and `.local-ai/` | Inspect tracked service/launcher source under tools; preserve local model/runtime/cache contents and working environments |
| `backend/tests/`, existing frontend/browser tests, `docs/`, README | Behavior evidence and operational documentation; separate active checks from proven obsolete duplicates |

The previous report says `PageHero`, `TodayScheduleCard`, `HomePlanningOverview`, `ActivitiesPage`, `ConversationPage`, `VoiceOrb`, Journey/Home Air page files and page-only API wrappers were deleted. Verify the current tree; do not recreate them as part of refactoring. Inspection of `TypedAssistantSection.tsx` was reported, but its active/deleted status is not established by that report.

---

## BEGIN IMPLEMENTATION PROMPT

You are working on **BreatheWise**, following the completed accessibility/interface cleanup pass. Implement a thorough, behavior-preserving code-quality and repository-cleanup phase in the actual repository.

The user authorizes reversible refactoring and deletion of proven irrelevant or unused project files/navigation. They want readable, maintainable code, clear directory ownership, very few necessary comments and a clean application. Complete the work; do not return only an audit or a suggested folder tree.

### 1. Define success by the resulting code

Deliver these outcomes:

1. Every retained application destination has a clear purpose and consistent navigation behavior. Journey and Home Air remain removed as pages.
2. Large UI/orchestration files have clear responsibilities, with cohesive components or modules extracted where that materially improves maintenance.
3. React, voice and asynchronous state handling no longer carry unresolved actionable warnings or obvious lifecycle/race defects in the reviewed scope.
4. Proven unused first-party code, files, assets, navigation entries and dependencies are removed through reference and runtime-boundary checks.
5. Frontend contracts, backend schemas, CRUD workflows, AQI evaluation and deterministic speech stay consistent.
6. Directory structure reflects actual ownership without unnecessary frameworks, layers or file proliferation.
7. Short source comments remain only where they preserve understanding of a necessary reason, invariant or operational constraint, plus legally/tool-required constructs.
8. Existing checks and focused behavioral evidence support the final state. Report actual limitations rather than a quality score.

This is refactoring and cleanup of the current product, not a redesign, feature expansion, architecture replacement or deployment phase.

### 2. Establish the baseline and repository inventory

Read applicable `AGENTS.md`, current handoffs and active configuration. Inspect `git status` before editing. Preserve unrelated edits and user-owned/untracked files. Do not stash, reset or clean the working tree automatically.

Use read-only discovery from the actual repository root:

```bash
git status --short
git ls-files
rg --files -g AGENTS.md -g package.json -g pyproject.toml -g '*lock*' -g '*config*' -g '!node_modules/**' -g '!.git/**' -g '!.venv/**' -g '!.local-ai/**'
rg -n -i 'journeys?|home[-_ ]?air|bw-env-review|TypedAssistantSection|CompactAqiDisclosure' frontend/src backend/app tools
```

Adjust nonexistent paths instead of treating those examples as the definitive tree. Do not search model weights, virtual environments, dependency trees, caches or private audio/transcripts.

Inspect actual manifests and scripts before running checks. Record the current frontend build/type/lint result and exact warning diagnostics. Reuse the previous handoff as context, but do not call a warning pre-existing without an attributable baseline or earlier evidence. Capture failures accurately, including the exit status of the real command when logging output.

Create a concise working inventory by directory and identify exceptional files individually:

| Classification | Treatment |
| --- | --- |
| Active runtime source/contract | Keep; improve its owner and clarity as needed |
| Active test/fixture/setup/operational tool | Keep if it protects or supports a retained workflow |
| Generated output | Keep the source-of-truth generator; regenerate only when necessary |
| Historical migration or decision/evidence record | Preserve unless a specific, safe removal reason exists |
| Proven obsolete/duplicate/unused first-party file | Delete after confirming all consumers and entry points |
| Uncertain ownership or external use | Retain with a precise reason; do not guess or block unrelated cleanup |

Inspect dynamic imports, router registration, package scripts, test discovery, CSS URLs, assets referenced by HTML/configuration, model/service launchers and background jobs. A file can be active without a direct TypeScript/Python import.

Keep a compact deletion record while working: path, former purpose, why obsolete, consumer checks and replacement where applicable. Include it in the single final handoff; do not create one report per directory.

### 3. Refactor in bounded steps and complete the authorized work

Work in this sequence so each step remains reviewable:

1. Baseline and actual ownership map.
2. Obsolete navigation and proven dead-file cleanup.
3. React/voice warning fixes and lifecycle correctness.
4. Cohesive frontend extraction and shared formatting cleanup.
5. Backend boundary/type/error cleanup where actual issues exist.
6. CSS/assets/dependencies/documentation cleanup and final verification.

Use short internal plans for substantial cross-file changes, then implement. Do not pause after each step to request approval for already authorized reversible work. Preserve working behavior after each meaningful change; stop optional expansion once the requested cleanup and its material risks are covered.

Do not introduce arbitrary line-count targets or split files mechanically. A smaller file is useful only if ownership, comprehension or testability improves. Avoid creating dozens of tiny pass-through components, `utils` dumping grounds or abstraction layers used once without a clear reason.

### 4. Make navigation coherent and remove irrelevant destinations

Inspect `App.tsx`, `DualRailSidebar`, `HouseholdShell`, dashboard shortcuts, footer, landing/onboarding links, account menus and current-page persistence.

Where destination definitions are duplicated and drifting, establish one small typed source of truth for destination identity, label and relevant navigation metadata. Place it with the current application/navigation owner. Reuse it where appropriate rather than maintaining independent string lists in multiple components.

Keep current navigation technology unless inspection proves a specific defect cannot be repaired within it. Do not add a router library as a generic code-quality improvement. Avoid circular imports from navigation definitions back into the app or mounted pages.

Required behavior:

- Journey and Home Air do not return in desktop/mobile menus, shortcuts or page registries.
- Remove dangling links, dead click handlers, hidden placeholders and buttons advertising unavailable features.
- Preserve intentional account, recovery, household, privacy, legal, invitation and role-specific flows even if they are not primary navigation destinations.
- Keep the assistant and retained schedule/planner entry points easy to reach, including the existing “View schedule” and schedule-upcoming actions.
- If the current app retains `/journeys` and `/home-air` aliases to `/dashboard`, keep that compatibility behavior explicit and separate from visible destination entries. Retired aliases are not active feature pages.
- Invalid/persisted removed destinations resolve to the existing authenticated default without a blank page, loop or unauthorized destination.
- Active-state styling, titles, focus handling, browser history and back/forward behavior stay consistent with the actual implementation.
- Role-filtered navigation remains a usability layer. Backend authorization remains mandatory.
- Shared metadata must not erase meaningful differences between desktop, mobile, footer and authenticated/public flows.

Do not delete a menu item merely because it is secondary. Relevance means support for a retained product task, not frequency of use.

### 5. Improve frontend structure around real responsibilities

Start with the reported hotspots, confirming their actual contents:

| Area | Refactoring objective |
| --- | --- |
| `App.tsx` | Compose providers, authentication/context gates and page resolution; move unrelated rendering/workflow details to their existing owner |
| `AssistantPage.tsx` | Clearly separate transcript/card rendering, pending proposal actions, conversation requests and speech resource lifecycle |
| `DualRailSidebar.tsx` | Render coherent navigation using shared destination definitions; isolate genuinely independent menus rather than duplicating navigation state |
| `DailyAgendaView.tsx` | Separate date grouping/derived view data, activity rows and genuinely independent action controls |
| `ActivityFormModal.tsx` | Keep form input, validation, submit mapping and accessible dialog behavior explicit; preserve create versus partial-update differences |
| Household administration/profile files | Extract repeated presentation or form behavior without merging distinct member/guardian permissions |

Suggested ownership is a guide, not a required new folder tree:

- `app/` owns composition and app-level navigation/context.
- `features/<feature>/` owns its UI, feature hooks, view models and feature-specific formatting.
- `components/` owns truly shared presentation/interaction primitives.
- `api/` owns the existing authenticated transport and wire contracts.
- `styles/` owns global foundations/tokens; component and feature styles stay beside their consumers.

Use existing folders when they already express those boundaries. A component used only by the assistant generally belongs in the assistant feature; keep `CompactAqiDisclosure` shared if it genuinely serves multiple areas or is the established environmental presentation owner. Do not move it merely to satisfy a diagram.

For extracted hooks/components/modules:

- Give each one a coherent responsibility and meaningful name. Keep imports explicit; avoid broad barrel exports that create cycles.
- Keep one owner for each meaningful state: active household, conversation/turn identity, active proposal/revision, pending mutation and speech session. Do not create a second authoritative copy while extracting code.
- Prefer derived values over effects that synchronize redundant state.
- Preserve stable list keys and proposal IDs. Do not use array indexes for mutable conversation or activity lists.
- Keep pure formatting and mapping functions pure. Network calls and side effects belong in the current request/workflow owners.
- Type props, action payloads and response states. Use existing discriminated outcomes rather than a new collection of contradictory boolean flags.
- Avoid unsafe casts, `any`, blanket non-null assertions or empty catch blocks used to silence uncertainty.
- Preserve actual API field names and semantics. A source rename must update all internal imports; a wire-contract change is outside scope unless required to fix a demonstrated defect and updated coherently.
- Keep independent validation at trust boundaries. Similar-looking frontend and backend checks are not automatically redundant code.
- Use `useMemo`, `useCallback` or memoized components only for a specific identity/performance requirement. Do not decorate every function or store all state in a new context.

Do not introduce Redux/Zustand, a form library, a generic workflow engine, a UI library or a new styling system for this cleanup.

### 6. Resolve the reported lint warnings and inspect voice lifecycle

The last report lists 28 warnings involving voice/React hooks but does not provide their individual messages. First obtain the actual diagnostics. Classify each by source and impact; fix actionable first-party issues without disabling rules.

In effect/dependency and callback fixes:

- Identify which state the effect intentionally observes and which resource it owns.
- Fix stale closure behavior by correcting ownership/dependencies or restructuring the effect. Do not blindly add dependencies when doing so restarts recording, inference or playback every render.
- Do not move changing values into refs solely to evade dependency checks. Refs are appropriate for imperative resources and deliberately current values when the lifecycle semantics require them.
- Register and remove matching listeners. Clear owned timers and prevent duplicate subscriptions.
- Abort supported pending work, and guard against late results using the existing request/turn/session identity. Cancellation must not revive obsolete proposals or overwrite a newer household/session.
- Release owned media tracks, recorder handlers, object URLs, audio nodes/players and other resources at the correct lifecycle boundary. Preserve any deliberately persistent resource owner.
- Preserve actual behavior under mount/unmount, navigation, interruption and the project's development lifecycle behavior. Avoid a resource fix that stops a valid new recording or speech response.
- Represent expected cancellation separately from a real failure. Do not show a failed-save error for audio cancellation.

Inspect the voice request chain sufficiently to preserve these semantics:

1. A finalized user turn is submitted once.
2. The existing interpretation/approval workflow owns mutations.
3. Only the current response may update the current transcript or play current audio.
4. Stopping/replaying TTS affects audio, not the saved activity.
5. Changing household or ending the voice session cannot display or play a stale prior-context result.

Target zero remaining actionable first-party warnings. If a warning cannot be resolved without changing a separately owned behavior or requiring unavailable evidence, identify its exact rule, location, attempted analysis and residual risk. Do not silence it, call it harmless, or claim the target was met.

### 7. Preserve the environmental UI and deterministic interpretation flow

Keep the recently introduced compact AQI disclosure. Review its implementation for clean ownership and correct data mapping rather than redesigning it again.

- One authoritative AQI summary, such as `AQI 237 · Very unhealthy`; expanded details contain provenance and limitations.
- `US_EPA`, internal severity enums and implementation metadata remain absent from the collapsed main view. The actual AQI convention remains available in details.
- Preserve `0` as a valid value where the contract permits it. Missing/unavailable/stale/partial states stay distinct; no fallback number or invented category.
- Severity mappings use the authoritative environmental result; CSS classes never determine domain severity. Do not rename backend enums to match nicer labels.
- Expansion is local UI state. It must not fetch AQI, call an LLM, replay TTS or reapply a proposal.
- Keep stable card identity and original historical forecast context.
- Consolidate duplicate labels/formatters only where they represent the same concept. UI summary, precise metadata and spoken wording can have different lengths while sharing one authoritative evaluation.

The established architecture is one interpretation call that detects activity context, followed by backend forecast/evaluation when relevant, then deterministic severity-based text/speech. Do not introduce a second routine model call, change the provider/model, alter thresholds or ask the LLM to determine AQI severity.

### 8. Improve backend code boundaries without rebuilding the backend

Inspect active routers, schemas, planner application services, environmental evaluation/cache code, AI adaptation and speech formatting. The current owner may live under `app/ai/` even if a historical architecture drawing suggested another directory. Inspect imports before considering moves.

Apply concrete improvements where supported by the current source:

- Keep route handlers concerned with validation/authentication/context and service invocation rather than burying a workflow in HTTP code.
- Keep CRUD/application services responsible for proposal lifecycle, authorization, concurrency, idempotency and commit boundaries.
- Keep deterministic domain rules and formatters separate from provider I/O and transport-specific response parsing.
- Normalize external provider data at the existing adapter boundary. Preserve the proven flat provider schema if that is what LM Studio supports; do not force a nested redesign.
- Reuse current typed schemas/enums and operation-specific contracts. Avoid duplicate ad hoc dictionaries or alternate versions of the same response model.
- Replace overly broad exception handling only with handling justified by the actual error path. Preserve cancellation/rollback behavior and user-safe error mapping; never swallow programming errors as successful empty results.
- Preserve deadlines, bounded retries and existing privacy-aware logs. Avoid adding retries around non-idempotent mutations.
- Fix mutable defaults, ambiguous return types, timezone-naive/aware mismatches or duplicate validation logic only where the actual code exhibits those issues.
- Avoid global mutable state that leaks between households or tests. Public forecast facts may be shared under the existing cache contract; private transcript/profile data must not enter shared forecast entries.
- Preserve async boundaries and thread/process ownership for blocking inference/speech work. Do not replace a functioning integration solely for stylistic consistency.
- Avoid import-time service startup, model loading, network calls or database mutations while extracting modules.

Do not build a generic repository framework, create parallel services beside accepted owners, move every module to match a new architecture template or rewrite ORM mappings unnecessarily. Existing Alembic migrations and database tables remain intact.

Backend endpoints left after removing a page may still be public contracts, called by the assistant or used by a launcher/background process. A repository search showing no frontend call is insufficient grounds to delete them. Retain uncertain external interfaces with a clear reason and continue other cleanup.

### 9. Remove unused files, irrelevant code and stale dependencies

This phase must include actual deletion of proven obsolete code, not only renamed folders or a TODO list.

Inspect for:

- Duplicate/legacy assistant implementations and unused preview or prototype pages.
- Unregistered page components, abandoned feature flags and dead navigation variants.
- Unused shared components/hooks/types after prior page removal.
- Page-only CSS, unused assets and duplicate icon wrappers with no remaining caller.
- Superseded scratch scripts, generated reports or temporary source copies that were mistakenly tracked and have no operational/historical purpose.
- Obsolete fixtures/tests for deleted behavior, while retaining tests of compatibility redirects and retained domain contracts.
- Dependencies/dev dependencies used solely by deleted code.

For every deletion, confirm static references and non-import entry points. A `rg` no-match exit status of 1 can mean no matches, not a failed application. Conversely, a no-match search alone does not prove a dynamically registered file is unused.

Check known deleted components from the previous handoff for remaining imports, selectors and references, without recreating them. Search string-based navigation and lazy paths as well as imports.

Preserve active launcher scripts even when nothing imports them. Preserve `.env.example`, lockfiles, framework configuration, generator inputs, model assets/venvs/caches, migrations, legal notices and meaningful evidence records. Do not read or expose `.env` secrets.

Do not run `git clean`, broad directory removal or automatic deletion of untracked files. Do not erase ignored runtime content or user data. For obsolete tracked code, use explicit, scoped removals and inspect the diff.

Remove a dependency only after checking source, build/test tooling, package scripts, configuration and runtime consumers. Update the existing lockfile through its current package manager. No broad version upgrades, environment rebuilds or model downloads.

Do not remove meaningful tests to get green checks or obsolete-looking backend code that remains a live contract. Remove only the genuinely unused variant when two implementations exist; migrate callers to the accepted owner before deletion.

### 10. Simplify CSS and formatting without a visual regression

- Remove dead selectors after tracing markup, dynamic class names and state variants.
- Consolidate repeated values through existing design tokens where they represent the same design decision.
- Keep global CSS limited to foundations, tokens and truly shared patterns. Keep feature rules with the feature.
- Reduce contradictory overrides, excessive selector specificity and unnecessary `!important`; preserve deliberate accessibility/forced-colors exceptions.
- Preserve focus-visible styles, reduced motion, semantic status text, labels, touch targets and zoom/reflow behavior from the last phase.
- Keep the assistant's inline left-aligned cards and reachable composer/speech controls. Avoid blanket overflow suppression that hides layout failures.
- Use one authoritative schedule/date formatter per actual concept, retaining household/activity timezone and supported all-day/date-only semantics. Do not mix UTC calendar dates with local date-only values or apply the viewer's timezone indiscriminately.

Do not introduce a redesign or blanket reformat the repository. Use current formatting/lint conventions and avoid mixing a formatter migration into the refactor.

### 11. Allow a small number of useful comments

This instruction supersedes the prior blanket request to remove ordinary comments.

Keep code readable through names, types, clear control flow and small cohesive units. Add or retain a brief comment only when it explains a necessary reason that is not clear from the code.

Examples of appropriate reasons, only where true in the implementation:

```ts
// Ignore replies from the previous household after a context switch.
```

```python
# Cancellation changes status only; omitted activity fields remain unchanged.
```

These are examples, not text to paste repeatedly. Prefer one or two short lines beside the owning invariant. Do not add the same explanation in every caller, narrate each line, describe obvious JSX/assignments, retain commented-out implementations or insert a tutorial into source.

Preserve copyright/license/SPDX notices, shebangs/encoding declarations and required compiler/lint/type/coverage/bundler metadata. Remove obsolete suppressions by fixing their cause; do not add new suppressions merely to hide diagnostics.

Do not treat prompt instructions, Pydantic field descriptions, API schema text, regex/SQL strings or runtime-consumed docstrings as ordinary removable comments. Retain those with actual contract/runtime value. Use language-aware edits rather than a regex that strips comment-looking text inside strings or URLs.

The supplied project blueprint does not establish an official comment quota or score target. Keep necessary engineering context concise; do not invent competition requirements.

### 12. Keep documentation small, current and authoritative

Update the existing README/current setup instructions when file moves, navigation or entry points would otherwise make them wrong. Correct current architecture/navigation documentation as needed.

Do not delete historical handoffs simply because they mention a removed feature. History is useful evidence, not live runtime code. Do not generate a new document per feature/refactoring step or create competing README/setup/architecture versions.

Where existing documentation is genuinely duplicated and obsolete, retain the current authoritative source, update incoming links and remove only copies without unique historical or operational value. Keep the supplied blueprint and existing meaningful decision/evidence records.

Use one final handoff for this phase. A compact directory/ownership map in it is enough; no exhaustive dump of dependencies or ignored files.

### 13. Non-negotiable behavior to preserve

1. Create, query, update and dedicated cancellation remain separate supported contracts. Backend derives/enforces CRUD family and allows at most the existing supported operation count.
2. An unresolved update cannot fall back to create. A UUID alone does not prove target selection.
3. Explicit approval applies the bound pending proposal/revision once, respecting authorization, stale versions and idempotency. Historical cards cannot apply another proposal.
4. Partial updates preserve omitted fields; cancellation retains schedule, location and description. Rejecting a draft differs from cancelling a persisted activity.
5. Exact time/all-day semantics and captured request-local relative dates remain correct. Moving an activity across dates keeps the same ID and yields consistent readback.
6. Committed state drives success messages; failure does not erase a saved record or falsely show success. TTS failure/retry never resubmits a mutation.
7. Outdoor eligibility, relevant environmental reassessment, shared forecast reuse, truthful coverage/freshness and approved severity rules remain unchanged.
8. Authentication, CSRF, record/household scoping, guardian/role checks, optimistic concurrency and stale-result guards remain intact.
9. The current local LLM/STT/TTS setup, models, interpreters, caches and explicit terminal workflow remain working. Do not reinstall or replace them.
10. Compact AQI UI, keyboard access, accessible overlays, visible focus and responsive composer controls remain usable after extraction.

No database reset, table drop, public deployment, push, paid service provisioning or external publication is part of this task.

### 14. Verify the changed boundaries with a small, meaningful set

Use actual project scripts and existing environments. The previous report named the following checks; confirm they still exist and run them when their boundaries are affected:

```bash
# From frontend/
npm run lint
npm run build
```

```bash
# From backend/, using the existing environment
.venv/bin/python -m pytest tests/test_iteration6_phase6a_integration.py tests/test_environmental_evaluator_4a.py tests/test_environmental_pipeline_4b.py tests/test_environmental_acceptance_4c.py tests/test_typed_loop_end_to_end.py -q --tb=short
```

These commands come from the supplied report, not a guarantee about the current tree. Locate renamed tests rather than recreating them to match these names. If existing build scripts already include type checking, do not repeat the same check solely to inflate the report. Compilation can catch syntax/import-related problems, but compilation alone does not establish backend runtime correctness.

Run mandatory configured checks and focused regressions. Add tests only when a changed high-risk behavior lacks useful coverage. Prioritize a few targeted cases over a new large suite or arbitrary test quota:

- Removed/invalid destination fallback and current navigation identity.
- Late response after household/session switch, if async ownership changed.
- No duplicate mutation/playback after lifecycle fixes.
- Partial-update/cancellation/readback invariants if backend or form mapping changed.
- AQI zero/unavailable/disclosure behavior if its renderer or mapping changed.

Use existing tests first and combine related checks. Avoid snapshots of file structure, tests of comment count, implementation-class assertions and new tests for every small extracted helper.

Perform one integrated UI/behavior sequence using disposable synthetic data:

1. Navigate the retained desktop/mobile destinations and exercise an old Journey/Home Air destination fallback.
2. In the assistant, create an activity at an explicit local time, approve once and read the saved result.
3. Move that activity to another date/time, approve/read back and confirm the same activity ID and preserved unrelated fields.
4. Expand/collapse AQI details using the keyboard; verify it has no request or mutation side effect.
5. Cancel the saved activity through the existing supported workflow and verify its final state.
6. If speech/async ownership changed, use one bounded recording/playback interruption or context-switch check to confirm stale work cannot affect the current session.
7. Check focus restoration for affected dialogs and the assistant at narrow width/zoom after extracted layout changes.

Do not repeatedly call live models or synthesize speech just to increase test counts. Mocked/in-process checks and live-service evidence must be reported separately. Use the existing isolated test configuration; do not substitute SQLite for PostgreSQL-specific behavior or reset shared databases.

If browser, screen-reader, database or model services are unavailable, complete independent work, report the exact missing check and provide a short reproducible follow-up. A previously passing mocked test is not proof that a new extraction works with every live service. Do not claim live verification that was not performed.

### 15. Final review and the single handoff

Inspect the final diff, including untracked files created during implementation. Check for accidentally removed shared code, forgotten imports, circular dependencies, obsolete references and unrelated edits.

Use the repository's existing handoff convention for **one** code-quality handoff. Include:

| Required evidence | What to return |
| --- | --- |
| Final architecture | Compact real directory/owner map showing where navigation, assistant state, voice resources, CRUD and environment formatting now live |
| Meaningful refactors | Before/after responsibility changes and why they improve maintenance; file sizes only if measured and useful |
| Deletions | Exact removed paths, short reason and how consumers were checked |
| Navigation | Retained destinations, removed entries and compatibility/fallback behavior |
| Warning resolution | Baseline and final warning counts by rule/category, with remaining actionable diagnostics identified explicitly |
| Comments | Concise policy and a few necessary retained examples, not a count target |
| Behavior preservation | Which invariants/checks were actually verified, and by what means |
| Checks | Exact commands/steps, observed results and mocked/live/manual distinctions |
| Limits | Specific unresolved external-contract questions, service/browser limitations or deferred issues with a reason |

Do not claim “production ready,” full accessibility compliance, complete dead-code elimination or a numerical quality score from build success. Summarize the concrete maintainability improvements and remaining limits.

Complete the authorized refactoring, unused-file removal and navigation cleanup now. The final deliverable is the improved working codebase plus this one accurate handoff.

## END IMPLEMENTATION PROMPT
