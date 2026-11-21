# F01 — Family Day Planner and Replanning

Version 1.0 | Owner: planner workstream | Read with shared contracts and AI policy

## Outcome
A family can enter routines at any time, understand who is responsible, and accept limited feasible repairs when circumstances change. Essential unresolved responsibilities remain visible.

## Inputs and records
Activities need owner/household, description, responsibility, time requirement, fixed time or allowed window, duration, priority, flexibility, relevant location, visibility/matching permissions and version. Distinguish desired responsibility from an accepted assignment. Keep priority separate from flexibility: a high-priority errand may still move within a window.

Start with one-off activities. Recurrence, travel dependencies and guardian roles must have explicit contracts before being added. Use current authorized availability and route evaluations when travel feasibility matters. The planner must remain useful without a successful AI call.

## Main behaviors
1. Member enters a structured activity or a natural-language draft. Ambiguous times, quantities or locations prompt clarification.
2. Save a validated activity and return a real persisted result. Family views show only authorized details.
3. Compare authorized requests for possible duplicates. Two tomato requests might mean the same purchase, different quantities or different households; ask before proposing consolidation.
4. When an activity or availability changes, identify the affected tasks and dependencies. Do not regenerate the entire household schedule unnecessarily.
5. Consider only eligible and willing substitutes; preserve locked commitments and privacy. Ask journeys for route feasibility when necessary.
6. Present the proposed changes, reasons, affected people, unanswered questions and unchanged hard constraints.
7. Obtain required agreement; revalidate versions/permissions/feasibility; apply changes atomically or keep the prior state with a clear conflict.

## Constraints
Fixed appointments, no-extra-stop instructions, deadlines, eligible drivers/guardians and explicit refusals are hard constraints. Do not override them to improve an environmental estimate. A preference can be relaxed only through a clearly presented choice accepted by the relevant person.

Busy periods can block assignment without exposing private event details. Private location/purpose must not leak through the assistant's explanation. Relevant pollution forecasts may guide flexible outdoor routines, but improved forecasts do not establish safety and do not authorize moving obligations.

## Example
Mother cannot collect her son at 15:00. Father has a locked meeting and allows no additional responsibilities in that interval. An adult sibling has allowed matching and has a potentially compatible trip. Planner requests a journey evaluation, receives validated times, and proposes the sibling subject to the agreed guardian and substitute approvals. The family sees that approval is pending. If the sibling changes their trip before acceptance, the old proposal expires or is rejected as stale. The original responsibility remains unresolved until an authorized repair is applied.

## AI boundary and presentation
AI can interpret the draft, identify a possible duplicate for review, and explain validated repairs. Backend checks authorized candidates, constraints and state. Show activity cards or a clear day view, responsible person, time/flexibility, private-safe availability, proposal diff, approval status and unresolved essential tasks. Provide edit/decline controls and preserve input after failure.

AI context includes relevant permitted activities and candidate facts, not the entire household history. Output contains references to existing records, draft edits, questions and reasons according to the schema. Never directly execute a generated assignment.

## Incremental delivery
P1: Manual create/edit/view with persistence and access checks.
P2: Shared visibility and clear ownership/acceptance semantics.
P3: Duplicate-request clarification and user-reviewed consolidation.
P4: Bounded repairs for cancellation/unavailability with stale-state handling.
P5: Integration with validated journey opportunities and home-air task links.

## Acceptance scenarios
| Given / action | Expected behavior |
| --- | --- |
| Same item entered twice | Ask whether duplicate/additional; no silent deletion or merge |
| Important fixed meeting | No assignment that violates the meeting |
| Private appointment | Busy conflict may be used as authorized; details remain hidden |
| Substitute not accepted | Original assignment is not silently transferred |
| No feasible substitute | Essential task is visibly unresolved |
| Concurrent edit before acceptance | Revalidate and reject/supersede stale proposal |
| AI unavailable | Existing routines and manual edits remain usable |
| Time-zone boundary | Local intention is preserved using agreed time semantics |

## Further research
Choose a simple candidate-ranking/repair method and compare it with manual rules on representative cases. Establish minimum-change preference and tie-breaking. Define duplicate quantity semantics, recurrence, approvals and notification behavior before dependent tasks. No optimization optimality claim is required for the first useful planner.
