# Shared contracts and data semantics

Version 1.0 | Owner: platform coordinator | Conceptual model, not final SQL or endpoint definitions

## Authority
The following concepts and invariants are agreed. Exact fields, URLs and SQL schema are finalized incrementally before dependent implementation. Backend Pydantic models become the authoritative executable API definitions; export OpenAPI and generate frontend types/client from them. Do not manually edit generated files or maintain contradictory schemas in three places.

For each operation define: authenticated caller, input/output, record access, validation errors, provider dependencies, state change, concurrency checks and retry/idempotency behavior. Agree representative success and failure fixtures before parallel frontend/backend work.

## Conceptual records
| Record | Important information | Owning module |
| --- | --- | --- |
| User | Identity reference, display preferences, time zone | Identity |
| Household / Membership | Household reference, user reference, role and status | Households |
| Activity | Owner, household, time window, duration, location if needed, flexibility, priority, visibility and version | Planner |
| Proposal | Type, permitted participants, proposed change, source versions, explanation, expiry and status | Relevant feature |
| Approval | Proposal reference, required party, decision, time and source version | Relevant feature |
| Trip / Vehicle | Owner, windows, endpoints, mode, constraints, seats, sharing and version | Journeys |
| Route evaluation | Routing mode, geometry/reference allowed by provider terms, duration, distance, provenance and fallback reason | Journeys |
| Ride invitation | Participants, candidate trip version, constraints, decisions and status | Journeys |
| Impact comparison | Baseline, proposed journeys, method, units, assumptions and planned/completed state | Journeys |
| Home profile | Household, dwelling, rooms, sources, equipment, budget and constraints | Home air |
| Home recommendation/action | Evidence, personalization, status, ownership and planner link | Home air |
| Environmental fact | Source, pollutant, value, unit, geography, timestamp, forecast horizon and AQI convention | Provider/data layer |
| Evidence source | Publisher, URL, reviewed guidance, date checked, applicability and review status | Home air/evidence layer |
| Notification | Recipient, permitted summary, linked object and read state | Shared infrastructure |

Use relational columns for identity, references, access, statuses and query-critical fields. JSONB may hold validated variable metadata or permitted structured provider payloads. Do not keep unrestricted raw provider responses by default. Provider licensing and retention decisions govern storage of routes and environmental data.

## Universal data conventions
Use stable opaque identifiers, foreign keys, explicit statuses and created/updated timestamps. Store instants in UTC and retain the relevant IANA time zone for local schedules. Distinguish a local date/time intention from a resolved instant. Recurrence and daylight-saving behavior require explicit semantics before implementation; begin with one-off activities.

Use explicit units and nullable unknowns: missing is not zero. Store calculations with sufficient numeric precision and define display rounding separately. Preserve provenance, calculation-method version and source versions where outputs depend on them.

Household-owned records include household identity, but access must also evaluate membership status and record-specific visibility. Do not accept a client-supplied household ID as proof of access. A member leaving a household must lose unauthorized access to its records and pending invitations.

## Privacy and availability
Visibility and matching consent are separate concepts. Support private, selected-member or household-visible detail, alongside an explicit matching preference. Default to minimum disclosure. Private journey details are excluded from matching unless owner permission allows their use for that purpose. Permission to match does not imply permission to publish the complete route or its purpose.

The scheduler may use authorized busy-time constraints without exposing their reason. Avoid leaking private commitments through conflict messages, map pins, notifications, AI context, logs or generated explanations. Exact visibility controls and guardian roles must be agreed in the relevant contract.

## Proposed state semantics
Activity lifecycle: active → completed or cancelled. Ownership is a separate assignment field. Reassignment is a proposal, not an activity status.
Proposal lifecycle: proposed → accepted, declined, expired, superseded or cancelled. Acceptance is possible only after all required approvals and revalidation. Keep partial approval separate from final acceptance. Store application success independently if applying the change can fail; do not show accepted-and-applied until the transaction succeeds.
Home recommendations can be suggested, accepted, dismissed or superseded. Completion belongs to an accepted action and does not establish measured air improvement. Ride invitations retain their own response state and reference the evaluated trip version.
These are starting semantics. Final enums and actor permissions must be reviewed in each operation contract.

## Concurrency and idempotency
Version mutable records. A proposal includes the versions used to evaluate it. On acceptance, verify current access, constraints, approvals and source versions inside the commit boundary. If stale, reject with an actionable conflict or produce a new proposal requiring renewed agreement. Never overwrite the newer plan silently.

Use transactions for related state changes and uniqueness constraints/idempotency handling for retryable creation or acceptance operations. Two simultaneous accept requests must not reserve the last seat twice, duplicate a planner task, or count an impact twice. A proposal that is accepted twice returns its existing result or a defined conflict, rather than applying twice.

## API conventions
Use a consistent API prefix such as /api/v1 once selected, clear resource names, paginated lists and explicit filtering. Return only permitted fields, including within nested objects. Separate create/update schemas from response schemas. Use stable machine-readable error codes, safe messages and request IDs; avoid stack traces in responses.

Expected error categories include unauthenticated, forbidden/not-found according to enumeration policy, invalid input, stale version, provider unavailable, expired proposal and rate limit. Set HTTP semantics consistently and include field-level validation feedback. Never expose provider secrets through error messages.

## Feature boundaries
Planner can request a journey feasibility evaluation but cannot manufacture route facts. Journeys can request a task assignment change but cannot bypass planner approvals. Home air can create an accepted action and request a linked planner activity, using a stable source reference to avoid duplicates. Environmental facts are shared with source and freshness metadata; coarse data never becomes street-level truth.

## Contract verification
Check household isolation, visibility filtering, stale-version rejection, repeated submission, invalid references, time zones and missing provider facts. CI should detect an unexpected generated-contract change. Frontend fixtures must conform to the approved contract. Mock success alone is insufficient for integrated completion.
