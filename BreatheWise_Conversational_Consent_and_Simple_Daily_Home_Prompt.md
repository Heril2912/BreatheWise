# BreatheWise conversational consent and simple daily home

28 November 2026

This is the next implementation prompt for Antigravity. It uses the latest screenshots, the two supplied LM Studio logs, and the implementation report in `Pasted text (3)(1).txt`. Give Antigravity this document, those attachments and access to the actual repository. This instruction supersedes earlier directions to show desktop assistant results in a separate right panel or a sample schedule in the marketing hero.

The intended result is a quieter product: a short public introduction for visitors; an actual daily schedule as the signed-in Home; one conversational assistant column with confirmations and results inline; and household administration in its own destination. Preserve the login appearance and the existing Speaking Orb visuals.

## Findings from the supplied evidence

- The assistant screenshots show a transition from one centred column to a two-column layout when a result card appears. This is the movement to remove. Changes, pending approval and save results should stay in the conversation.
- The latest screenshot already shows an `Ask before saving` control. Inspect and repair the existing preference and workflow instead of adding a second competing toggle.
- The implementation report attributes the earlier 409 regression to using the session revision in place of `workflowRevision`. It reports a frontend fix, working live CRUD and an unchanged backend. Those are reported results, not checks independently repeated in this workspace.
- The reported STT/Kokoro and browser visual checks were blocked. Do not assume the audio loop or responsive matrix has passed.
- One supplied model prediction interpreted an explicit “today at 6 PM” request as the following date while also describing it as today. This establishes a semantic inconsistency in that prediction; the provider log alone does not establish what the backend ultimately saved.
- The current schedule uses large scope pills, an always-visible bulk-delete toolbar and a tall empty-hour timeline. It also groups date-only items as “All day,” although a missing time does not necessarily mean an all-day activity.
- The screenshot shows Yoga in more than one scheduling section. Check record IDs before deciding whether these are separate activities or a projection bug; do not delete or merge records by title.
- The public hero includes a fictitious household schedule and a technical privacy/draft sentence the user no longer wants. Remove those, and reduce the public page rather than expanding it again.
- The household overview prioritizes an administrative banner, setup checklist and member directory. Everyday plans should be the signed-in entry point; administration should remain available under Household.

## BEGIN IMPLEMENTATION PROMPT

You are implementing the next BreatheWise refinement. Read this entire instruction and applicable repository instructions, inspect the actual code, provide a concise plan with real file paths, then implement all authorized checkpoints. Do not stop after planning or ask for approval between routine steps.

### 1. Scope and preservation rules

The work has four connected parts:

1. Keep assistant requests/results inside one stable conversation layout.
2. Restore the existing consent toggle and make natural positive replies apply the correct pending proposal through the current workflow.
3. Make the real daily household agenda the signed-in Home and simplify the schedule.
4. Reduce public landing content and separate household management from everyday planning.

Preserve the current login design, Speaking Orb renderer/appearance, authentication, household/guardian permissions, existing activity operations, retention behavior, speech providers and the recently repaired revision/idempotency handling. Do not replace the current code with the older Word document's source.

This request authorizes a narrow backend extension for conversational proposal resolution and any directly necessary correctness fix for the evidenced scheduling inconsistency. It does not authorize a backend redesign, new domain operations, an autonomous agent framework, provider migration or relaxed validation. Keep existing create/update/query/cancel/progress/completion contracts working.

Backend changes must be explicit, bounded and covered by focused checks. Prefer extending the existing turns/orchestration contract and reusing its apply/reject services. Do not introduce an independent write path or let the LLM persist records directly.

Keep uncommitted user work. Do not reset Git, restore whole directories, wipe the database, run destructive migrations, broadly revert history, change passwords or delete unrelated records. Do not auto-commit, push, merge or deploy.

### 2. Inspect the actual implementation first

Read the latest handoff, actual API routes/schemas, the conversation coordinator, session-policy update, proposal apply/reject handlers, schedule list/form and router. Use these reported paths as search leads, not proof of exact current contents:

- `frontend/src/features/assistant/AssistantPage.tsx` and its CSS.
- `frontend/src/features/planner/voice/useConversationCoordinator.ts`.
- `frontend/src/features/planner/voice/useSpeechPlayer.ts` and current capture/transcription integration.
- `frontend/src/api/assistant.ts` and the shared request client.
- `frontend/src/features/planner/PlannerPage.tsx`, `ActivityFormModal.tsx` and `dateTime.ts`.
- `frontend/src/features/household/TodayScheduleCard.tsx`, admin/member dashboards and `HouseholdShell.tsx`.
- `frontend/src/features/navigation/DualRailSidebar.tsx`.
- `frontend/src/features/landing/LandingPage.tsx`, its CSS and `FloatingNavbar.tsx`.
- `frontend/src/app/App.tsx`.
- Actual backend `turn_orchestrator.py`, router, interpretation/provider schemas, workflow services and existing tests.

Establish:

- Which revision protects session policy, which protects the pending workflow, and which version protects the activity record.
- Whether natural confirmation is already partially supported and where it is lost.
- Whether the consent preference is session-scoped or account-scoped, how it persists today and how its server update is acknowledged.
- The actual proposal lifecycle, expiry, idempotency keys, turn IDs, response envelope and operation types.
- Where the assistant switches CSS columns or attaches the separate result panel.
- How signed-in `/`, `/dashboard`, planner and household aliases currently resolve.
- The schedule's three states: `unscheduled`, `date_only` and `exact_time`, including real data types/timezone handling.

Keep the earlier fix: proposal actions use `workflowRevision`, policy updates use the session/policy revision, and record mutations use their actual entity version. Do not substitute one for another when adding spoken confirmation.

### 3. Stable assistant conversation with no result side panel

Use one full-width black assistant route with a bounded, centred conversation column. Opening a proposal, receiving a query result, applying a change or encountering an error must never switch the main layout to two columns, push the orb left or mount a persistent inspector.

Remove the separate right-side draft/saved/result component from the assistant layout. Reuse its useful information within ordinary assistant messages. Do not replace it with an automatically opened modal, sheet, expanded task card, new navigation option or floating result window.

Preserve the orb's renderer, particles, colours and animations. Only adjust the surrounding layout when necessary. Keep its horizontal position stable across all conversation states. Do not use an unrelated success animation to imply that a draft was saved.

The page should contain:

- A compact header with one consistent Home/back link, active household context, the existing `Ask before saving` switch and one separate, persistent navigation Menu button.
- A restrained “Plan with me” heading/supporting line on the initial state. It may compact after conversation begins if that does not cause disruptive shifts; it must not re-expand on every turn.
- The existing orb in a fixed parent grid region whose width is independent of whether there is a pending proposal.
- A readable conversation area underneath, with user text and assistant replies. Reserve reasonable space so the first message does not radically move the controls.
- A stable control/composer region with microphone/session control, Type instead and current speaker control. Existing voice actions retain their actual functionality.

Treat “separate menu” as one explicit navigation control independent of the conversation. Keep it in the header and use the existing accessible drawer. Do not generate a menu or extra option for every activity/result.

Remove default prompt-example chips from the initial assistant screen. A short invitation such as “What would you like to plan?” is enough. Essential help can live in a small Help affordance. Do not fill the first screen with examples or duplicate controls.

#### Inline content rules

Use concise natural text based on authoritative normalized data:

- Pending create: “Add Yoga tomorrow at 7 AM?”
- Pending update: “Move Yoga from 7 AM to 8 AM tomorrow?”
- Pending cancel: “Cancel Yoga tomorrow?”
- Pending date-only item: “Add Yoga for tomorrow, with the time not set?”
- Committed create: “Saved Yoga for tomorrow at 7 AM.”
- Committed date-only create: “Saved Yoga for tomorrow. The time is not set.”
- Query: a short authorized list in the assistant message, using human-readable dates/times.
- Failure: “I couldn't save that. Please try again.” followed by a useful recovery path where appropriate.

These are pattern examples, not permission to invent fields. If no time was supplied or validated, do not add 7 AM, midnight, a duration or an all-day label.

For read results, include enough text to answer the question. Longer lists can use an inline “Show more” disclosure or a normal View schedule link. Do not show a second result panel. After successful mutations, a discreet View schedule text link is optional within the same message; do not require it to finish the interaction.

For pending confirmation, natural typed/spoken replies are primary. Small inline Confirm/Not now actions may remain as accessible alternatives, wired to the same resolution service. They must not be a separate persistent card or the only way to approve. Show no duplicate confirmation once the proposal resolves.

Avoid echoing the same success as a chat message, toast and saved card. Update the pending message's status or append one clear result. Keep finalized conversation history consistent if requests finish out of order; do not rewrite unrelated turns.

Use semantic text and unobtrusive status announcements. Do not move keyboard focus on an incoming message. If the user scrolled up, preserve position and show a small New message affordance rather than forcibly jumping. Keep typing and controls reachable on phones, short viewports, 200% zoom and with the keyboard open.

### 4. Restore one truthful consent switch

Reuse the existing preference and policy endpoint instead of introducing a duplicate state source. Use a stable label, **Ask before saving**, with an accessible native checkbox/switch representation and visible on/off state. Help text can explain that it covers supported assistant changes, including updates/cancellations.

The default is ON for a new user/session without a stored choice. Restore the choice according to the current persistence contract. Do not silently change a session preference into a global household preference or impose one adult's choice on others. Document its actual scope.

Do not render unchecked while policy is still loading. Show a disabled/loading control or retain the last confirmed state. On policy update failure, restore the server-confirmed setting and show an inline explanation. Preserve the separate policy/session revision.

| Situation | Required behavior |
| --- | --- |
| ON and a complete supported mutation is requested | Prepare one validated proposal, state its material effect, ask in the conversation and wait |
| ON and user explicitly confirms that pending proposal | Apply through the existing authorized, versioned, idempotent workflow |
| ON and required information is missing | Ask for that information first; a clarification answer is not automatically approval |
| OFF and a complete supported mutation is requested | Reuse the existing automatic-apply policy if supported, with all validation/permissions; respond after commit |
| OFF and information/target is ambiguous | Clarify; the setting does not authorize guessing |
| Either setting and a read-only query | Read only, no confirmation write or mutation |
| Preference changes while a proposal is pending | A switch change alone must not apply it; keep the proposal awaiting explicit resolution |
| A workflow/entity/policy revision conflicts | Preserve the request, refresh authoritative state and recover using its existing contract; no silent version substitution |

Turning OFF authorizes future clear requests within the existing supported operation policy; it is not permission to apply stale drafts, permanently delete records, bypass reauthentication or perform unsupported batch actions. Preserve any stricter existing rule for exceptional operations. Keep normal supported assistant creates/updates/cancellations usable according to the selected policy.

### 5. Extend conversational resolution, not the create payload

Do not add a free-form `save_task: true` flag to `create_activity` and treat that as authorization. Confirmation concerns the currently pending change, which may be an update or cancellation rather than a create. It belongs in the conversation/workflow contract.

First reuse existing support if present. Otherwise add a small, backward-compatible typed decision branch to the existing interpretation/turn contract. Recommended conceptual shape:

- `decision: resolve_pending`.
- `resolution: confirm | reject | unclear`.
- Evidence tied to the current finalized user turn and the active pending confirmation prompt.
- No new activity operation payload in an approval branch.

Adapt the names to the actual schema; do not add parallel vocabularies when an equivalent branch exists. Preserve current `propose`, `clarify`, `query`, `no_action` and every existing operation. A modification such as “yes, but at 8” goes through the normal update/reproposal path, rather than applying the old proposal.

The LLM interprets the user's response; the backend decides whether and what may execute. A model-generated sentence saying “saved” or a `confirm` classification is never sufficient by itself. The server must bind the finalized user turn to the current actor, household, conversation and unresolved proposal that was actually presented for approval.

Do not let the model invent the authoritative proposal ID, actor ID, permission, workflow revision or entity version. Resolve those from server-owned pending state. If model output includes a proposal reference, validate it against that state rather than trusting it. Keep the current apply/reject service as the only mutation path.

Update the Pydantic/discriminated types, provider JSON schema, normalization, model instructions, orchestration branch, API envelope and TypeScript types together where required. Prevent contradictory approval-plus-create payloads. Keep compatibility with existing clients and recorded proposals. Do not create a new public endpoint if the current turns endpoint can carry this decision cleanly.

Simple unambiguous short confirmations may use a context-gated deterministic fast path if compatible with the current architecture; use the existing interpreter for nuanced cases. Do not introduce a second full LLM request or a full chat-history replay merely to classify “yes.” Never use naive substring matching as the sole consent detector.

#### Interpretation by context

| Finalized user reply | Pending context | Correct handling |
| --- | --- | --- |
| “Yes”, “do it”, “go ahead”, “save it”, “confirm” | One clearly described pending approval | Confirm that proposal |
| “Done” | Direct answer to “Shall I save this?” | Treat as confirmation when context supports it |
| “Done” or “I finished Yoga” | No pending approval; conversation concerns activity progress | Use the existing completion/progress interpretation, not save consent |
| “Yes” | Clarification asking which day/time, not a yes/no question | Ask the unresolved question; do not apply |
| “8 AM” | Time clarification | Fill the time and follow the current consent policy |
| “No”, “don't save it”, “not now”, “never mind” | Pending approval | Reject/discard that draft; do not cancel a saved activity |
| “Yes, but make it 8 AM” | Pending 7 AM proposal | Revise the proposal, describe the new result and ask again while ON |
| “Don't do it yet” | Pending approval | Do not apply; retain/discard according to explicit intent |
| “Yes?” or an unclear affirmative | Pending approval | Clarify rather than executing on uncertainty |
| “Yes” | No pending proposal | Ask what the user is confirming; never invent a create |
| “Done” from TTS playback, interim STT or a replayed transcript | Any | Not a new user approval |
| Old reply from another household/session | Any | Ignore/reject as stale; never apply in the new context |

Do not globally map “done” to consent and do not globally map “cancel” to a saved activity cancellation. Distinguish withdrawing a draft, ending a session, cancelling a saved activity and reporting completion using active context.

#### Execution and concurrency requirements

At application time revalidate proposal status, actor/household access, expiry, pending workflow revision, affected entity version and semantic constraints. Approval applies the proposal the user was shown, not a newly invented interpretation of “yes.”

Reuse one stable operation/proposal idempotency key across button, typed and voice resolution and retries. Use the existing transaction/locking mechanism to prevent a double click plus a spoken “yes” from applying twice. Deduplicate replayed finalized turns using the current client turn identifier. Do not generate a second create key for each delivery attempt.

On a lost response, recover the operation/proposal outcome through the current idempotent contract. On a stale proposal, explain that it changed and obtain fresh confirmation for a materially different result while ON. On expiry, do not reinterpret a bare “yes” as a new task. Do not suppress a valid rejection just because an earlier interpretation is still in flight; serialize/handle turns according to the existing conversation controller.

After commit, return the authoritative applied outcome and render/speak the result. Keep one audio output and one microphone owner, and preserve echo protection. Only finalized user speech goes through proposal resolution. Stop or ignore obsolete playback/network results after navigation, logout, household change or session end.

### 6. Correct date interpretation and presentation without changing intent

Inspect the supplied “today at 6 PM” prediction that returns the next date. Establish whether the semantic validator corrected it or the wrong date reached persistence. Do not conclude the LM Studio prompt cache caused it; the supplied logs do not prove that.

Use the existing request-arrival timestamp and authoritative IANA scheduling timezone. Carry the same anchor through interpretation, clarification and approval; approval must not shift a proposal across midnight because it was spoken later. Preserve both the raw expression and the normalized values needed for validation.

A genuinely new temporal expression in a later user turn uses that turn's captured timestamp and updates the proposal explicitly. Keeping a proposal stable during bare approval does not mean interpreting every future “today” against the conversation's first day.

Resolve explicit relative dates against that anchor. When the model disagrees with an unambiguous expression such as “today,” correct through the existing deterministic normalization or return a focused clarification. Never silently move today to tomorrow because the requested hour passed. Preserve the established policy for past times rather than introducing a new rollover rule.

Handle bare local time and date-only fields through existing typed normalization. Do not let invalid or contradictory values reach application merely because provider JSON is schema-valid. On an update, preserve the existing day unless a date change was explicitly requested or resolved; do not fall back to today's date for “move Yoga to 8.”

Preserve `clear_fields` behavior when switching scheduling modes. The earlier fix clearing `scheduled_date` when moving from `date_only` to `exact_time` must continue to work. Do not send stale mutually exclusive date fields.

Use these truthful UI labels:

| Stored meaning | Agenda/message treatment |
| --- | --- |
| `exact_time` with validated start | Human-readable time on the correct household-local day |
| `date_only` | Assigned to that date, labelled “Time not set” |
| `unscheduled` | “No date yet”, outside the dated schedule |
| Explicit all-day semantics, if separately supported | “All day” only for that genuine meaning |

Do not infer all-day duration from missing time, invent an end time or show raw ISO values/seconds such as `01:30:00` as if users should interpret them. Inspect the source of that screenshot value before deciding how to format it. If a duration is displayed, label it as a duration, for example “30 min.”

### 7. Make signed-in Home the real daily agenda

Use the same site root with authentication-aware behavior. Visitors receive a short public introduction. An authenticated adult with an active household enters Home showing their actual daily schedule. An authenticated adult without a household follows the existing onboarding path. Wait for session/household resolution to avoid flashing private data or the wrong page.

The recommended route/label model is:

| User-facing destination | Route behavior |
| --- | --- |
| Public introduction | Signed-out `/`; retain a deliberate public About/Welcome route if one already exists |
| Home | Existing `/dashboard`, also the signed-in destination of `/` |
| Assistant | Existing `/assistant` |
| Schedule | Existing `/planner`, reusing the same agenda building blocks with broader date/range controls |
| Household | Existing management route, or one small frontend route if extraction is necessary |
| Journeys / Home Air | Existing routes and working functionality |
| Account / Settings | Existing authorized actions |

Inspect aliases before implementation. Preserve `/household/admin`, `/household/member`, invitation links, query parameters and existing return-to semantics; provide redirects/compatible sections rather than breaking incoming links. Do not give old dashboard routes an unrelated meaning without preserving their previous entry behavior. Keep role resolution and permission checks intact.

Rename confusing navigation labels consistently: **Home**, **Assistant**, **Schedule**, **Household**, **Journeys**, **Home Air**. Keep secondary account/profile actions grouped according to current permissions. Do not show Home, Overview, Workspace and Open app as competing names for the same destination.

Keep the recently repaired single sidebar; refine labels/order rather than rebuilding its mechanics. Home/Assistant/Schedule should be easiest to find. Household is management, not another duplicate daily dashboard. In the assistant, the Home link and Menu button use the same route model.

Signed-in visitors should not land on a marketing hero requiring another “Open workspace” click. A deliberate About link can open the public information. On the public page show one Open app action for an authenticated visitor who intentionally visits it, not both Workspace and Open app.

### 8. Design the simple daily schedule

Make the everyday default a compact chronological agenda, not a large hourly calendar with blank slots. Preserve the existing timeline only as an optional secondary view if it remains useful; do not delete supported record behavior to simplify the presentation.

#### Home composition

- Compact heading such as “Your day, together.” with the active household name as context.
- A human date label, Today by default, with previous/next day and a date picker.
- Two clear actions: Add activity and Ask assistant. Avoid several duplicated entry points below them.
- The actual selected-day agenda, using existing authorized data.
- A collapsed “No date yet” section only when genuinely unscheduled items exist, plus a compact link to the broader schedule.
- A subtle household-management entry, not a giant banner or member directory.

Do not place another “Today's plans” summary card above a full duplicate list. Home shows the agenda itself. Schedule can reuse that component for wider ranges; both share the same data/query layer and authoritative refresh behavior.

#### Agenda rows

Use one flat list surface or minimal separators. Typical row: time column, activity title, optional person/location line if useful and permitted, compact status, and a discreet action menu. Aim for approximately 56–76px rows at ordinary desktop density, expanding naturally for long names/zoom. Use normal title case instead of code-style uppercase section labels.

Show exact-time records in chronological order. Place date-only items in a small “Time not set” section for that day; keep unscheduled records separate. Completed items may be collapsed beneath active plans, with their actual status. Busy blocks show only server-authorized timing and “Busy.” Do not expose owner/title/location in their accessible names, tooltips or hidden markup.

An activity ID appears once in a given agenda projection, even if a view combines sources. Two different IDs with the same title remain separate legitimate records. Investigate the two Yoga rows in the screenshot before changing projection logic. Do not deduplicate on title/date or mutate the database to make the screen look cleaner.

Remove the always-visible “0 selected / Delete selected” toolbar and default bulk-selection checkboxes. Offer Select activities through a deliberate More action only if batch operations are currently supported. Show the selection toolbar only while selection mode is active. Preserve existing cancellation/permanent-delete distinction and any required confirmation; this UI change does not authorize removing those safeguards.

Replace the three large Selected day / All upcoming & future / Unscheduled pills with a clear daily default and one restrained view/filter control on Schedule. Home should not open with every scope/filter exposed. Users can still find Upcoming and No date yet intentionally.

Use the existing mutation handlers for edit, complete, cancel and any supported delete. Expose frequent actions clearly through the row/details view and a touch-accessible menu; do not make essential actions hover-only. Avoid surrounding every item with nested cards, thick yellow rails and several status badges.

#### Add/edit form

Default to a short form with Title, Date and optional Time, plus Save/Cancel. Respect the selected day and current established default subject/privacy. Show a concise summary of important defaults so users understand who can see the item. Use a More details disclosure for optional duration, notes/location, subject, visibility and existing advanced options.

Do not drop advanced values when that disclosure stays closed. Existing values must survive editing; omitted fields remain unchanged and explicit clearing uses the real contract. Apply real permission constraints to subject/visibility. Use backend defaults when optional values are absent; do not silently invent a 30-minute duration or all-day schedule.

Keep date-only and unscheduled input available without forcing a time. “Time not set” is not a validation error. Reuse current validation/errors, expected versions, idempotency and conflict recovery.

#### States and refresh

Keep a useful empty state: “Nothing planned for today.” with Add activity / Ask assistant, without an empty timetable. A failed request is an error with Retry, not the same empty state. Skeletons should match compact rows rather than a giant blank grid.

After manual or assistant changes, refresh/invalidate the affected household/day/range using the existing query layer. If tomorrow's task changes while Home displays today, update the appropriate cached day without falsely inserting it into today. Reconcile server-confirmed results by ID. Preserve unsaved form edits when background data refreshes.

Use household-local day boundaries, visible date navigation and valid date parameters. Preserve Back/Forward and direct `/planner?date=YYYY-MM-DD` links. Do not hardcode the date from screenshots.

### 9. Separate household management from Home

Rebuild the current administrative overview as a focused Household destination:

- Compact household heading, name, role and a clear authorized Invite adult action.
- Members with a clean compact list and existing role controls.
- Pending invitations shown when present; an empty invitation state need not dominate the page.
- Managed child profiles and guardian requests according to actual access.
- Household privacy/account entry points and existing safeguards.

Remove the large administrative photograph banner and long setup/legal explanations from the daily Home. Keep essential privacy explanations close to affected settings; optional explanatory prose can use Help/disclosure. Never hide a warning or required reauthentication that affects a sensitive action.

Show setup guidance only while required setup is incomplete. Once complete, collapse/dismiss it rather than reserving a large permanent card. A single-adult household is valid; do not present inviting another adult as required completion.

Preserve guardian attention items even when moving components: an actionable pending guardian invitation must remain discoverable. Do not lose any admin/member capability while extracting the new layout. Prefer shared presentational sections and existing services over duplicating a management page for each role.

### 10. Reduce the public landing page and remove examples

Remove the fictitious Sharma Residence preview, sample schedule, example activity cards and product-demo dialogue from the public page. Remove the user-rejected sentence about “Private per-household schedules with optional assistant drafts that you review before saving.” Do not move the same technical wording to another prominent card.

Use a lighter public introduction:

1. Existing brand/logo, a small number of useful navigation links, Sign in and one Get started action.
2. One strong supplied image/video and short copy. Recommended headline: **A little planning. A better everyday.** Supporting sentence: **Keep your household's plans, journeys, and home-air tasks together.**
3. Three brief capability summaries at most, with plain language and no invented screenshots/data.
4. A short closing action and real footer links.

Preserve natural media colour, readable contrast, reduced-motion posters and the current motion-pause control where video persists. Do not keep a tall hero solely to fill screen space. Do not replace the removed preview with another large generic illustration or statistics block.

Do not put actual private household schedules on the signed-out landing page or fetch them before authentication. The user gets real plans in the authenticated Home. If an already authenticated visitor intentionally opens the public About/Welcome page, its Open app link returns to Home.

Remove or condense redundant long sections from the earlier marketing redesign. Detailed approach/privacy/help content can remain on real existing destinations or disclosures. Do not create a dozen new informational pages for this refinement. Preserve the login's current visuals and behavior.

### 11. Implementation checkpoints and bounded validation

Proceed through these coherent checkpoints, preserving a working app after each:

1. Inspect the current revision/workflow and routing; map the latest fixes and protected files.
2. Remove assistant side-panel/layout switching and show proposals/results inline.
3. Wire the existing consent policy and implement/extend contextual proposal resolution end to end.
4. Make the shared compact agenda the signed-in Home and simplify Schedule/forms.
5. Extract/refine Household management, simplify navigation and reduce the public page.
6. Run focused checks, inspect representative layouts and write the handoff.

Do not add a large new test matrix or repeatedly run every suite. Reuse existing tests and add a small parameterized set covering meaningful consent/dispatch risks. Do not write tests that merely mirror CSS or restate the implementation.

The focused checks must cover:

- ON: a proposal causes no write until a contextual affirmative; yes/do it/done apply once.
- A negative reply rejects only the draft; no-pending “yes” and non-consent “done” never create a task.
- Clarification answers and “yes, but at 8” produce the correct next pending state, not premature application.
- OFF: an otherwise valid future request uses existing automatic policy, while a toggle change alone never applies an old draft.
- A repeated voice/button approval, expiry, stale workflow and separate policy revision cannot duplicate or misapply a mutation.
- Existing create/read/update/cancel and supported progress/completion still work; preserve prior `workflowRevision` and `clear_fields` regressions.
- Date-only display is Time not set; unscheduled is No date yet; explicit today resolves to that request's household-local date; updating time preserves the target's intended day.
- Root behavior for signed-out, signed-in household member, signed-in no-household and loading/error states; direct routes and invitation/login return paths remain intact.
- Assistant results stay in one column, no right panel appears, consent/Menu remain accessible and login/orb visual implementations remain preserved.

Run frontend lint/build after coherent changes. Run the relevant existing backend consent/orchestration/CRUD tests once after the narrow contract work. Include one live sequence with the available actual backend/LM Studio: propose, contextual confirm, readback, update and cancel on a disposable record. Use actual STT/Kokoro only if available; report offline audio stages as blocked instead of treating browser fallback as proof of Kokoro.

Check browser layout at a representative desktop and mobile size, one short window, an open keyboard/composer and a long query/proposal. Inspect for console/network failures and hidden duplicate navigation. If browser automation is unavailable, report that accurately and do a code-level check without claiming visual approval.

Use synthetic disposable records. Do not remove real duplicate-looking Yoga activities or erase user data. Capture only redacted/synthetic screenshots. Never print secrets or private transcripts in the handoff.

### 12. Deliverables and definition of completion

Save a focused handoff such as `docs/conversational-consent-and-daily-home-handoff.md` containing:

- Actual changed files, protected-file review and a clear separation of UI changes from authorized backend dialogue changes.
- Actual root/route behavior and canonical user-facing navigation names.
- Consent preference scope/default, resolution contract, revision ownership, idempotency and pending lifecycle.
- Examples showing spoken/typed confirmation, rejection, correction and no-pending behavior.
- The real date-only/unscheduled/exact-time mappings and outcome of investigating the supplied date mismatch.
- Agenda/Household extraction and how all existing management capabilities remain reachable.
- Checks run, pass/fail/blocked results and any precise remaining service limitation.

The final response must explain the implemented behavior and provide a compact verification summary. Do not claim success because a model emitted an operation or a toast appeared. Verify authoritative persistence for consented operations and verify no persistence while approval is pending. Complete the requested changes without introducing a separate assistant results panel, sample landing schedule or another competing dashboard.

## END IMPLEMENTATION PROMPT

## References behind the interaction choices

- [W3C switch pattern](https://www.w3.org/WAI/ARIA/apg/patterns/switch/): stable labels, keyboard operation and programmatically exposed on/off state.
- [W3C status messages](https://www.w3.org/WAI/WCAG22/Understanding/status-messages.html): announce meaningful results and waiting states without moving focus unnecessarily.
- [Nielsen Norman Group on progressive disclosure](https://www.nngroup.com/articles/progressive-disclosure/): keep frequent actions visible and reveal infrequent options deliberately. This informs the compact agenda, optional form details and separate management destination.

These references guide presentation and accessibility. The confirmation/application rules are application-specific requirements that must be enforced by the existing authorized workflow.
