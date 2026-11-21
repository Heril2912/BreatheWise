# Product agreement and scope

Version 1.0 | Owner: product coordinator | Approved direction, implementation details pending

## Product promise
SmogWise helps families manage winter smog and urban air pollution through coordinated daily responsibilities, voluntary sustainable journeys, and practical home-air actions. It explains why a suggestion helps, which assumptions support it, and what is still uncertain.

Household members are the first-release users. Adult members coordinate responsibilities; child-related actions require an explicitly defined guardian and driver policy before implementation. The interface should support people who are busy, have limited budgets, or rent their accommodation. The project name is provisional; naming changes must not trigger unnecessary technical rewrites.

## Approved capabilities
| ID | Capability | Observable outcome |
| --- | --- | --- |
| F01 | Family Day Planner and Replanning | A feasible plan with accepted responsibilities and visible unresolved tasks |
| F02 | Sustainable Journeys and Shared-Ride Impact | A permitted, accepted journey with routing mode and an honest household comparison |
| F06 | Home Air Action Plan | A prioritized, evidence-backed plan the household can act on |

F06 retains its historical identifier for traceability. The former cooking and recipe functionality has been replaced. Community use is a future extension, not a separate first-release module.

## Shared user experience
A member joins a household, configures relevant preferences, and enters routines or a home profile. The application uses permitted context to suggest an action, explains constraints and evidence, allows review or correction, persists only authorized changes, and shows a confirmation tied to actual state.

Manual creation and viewing of saved plans remain usable during AI/provider outages. Showing a recommendation is not the same as assigning a responsibility. Accepting a task is not proof of completing it. A failed save must not display success.

Proposed essential views are authentication/onboarding, household overview, planner, journeys, and home-air plan. Combine secondary settings into these flows where practical. This is a page-map starting point, not a demand for five isolated dashboards.

## Demonstration narrative
1. A household saves fixed commitments, flexible routines and journey-sharing preferences.
2. Two members enter a tomato purchase. The planner asks whether the requests are duplicates or additional quantities.
3. A member becomes unavailable for school collection. The planner preserves a father's locked meeting and considers only eligible substitutes.
4. A permitted trip offers a feasible pickup. Routing follows F02's eco-first/fallback rule, checks deadlines, and requests the necessary approvals.
5. The application shows the full household travel comparison with assumptions, separately from any completed saving.
6. A renter receives home-air actions adapted to their existing equipment and budget. An accepted action can become a household task.

Use synthetic members and addresses for development. This narrative demonstrates connected capabilities; each feature must also remain useful independently.

## Scope boundaries
Included: shared routines, task proposals, privacy-aware availability, permitted ride opportunities, routing fallback, transparent impact estimates, home profiles, reviewed guidance, completion tracking and in-app notifications where required.
Excluded: food recipes, pantry inventory, purchases or equipment checkout, unrestricted location tracking, community-wide ride matching, social feeds, hardware sensor development, medical diagnosis, exact exposure prediction without suitable data, and a standalone indoor activity/calendar conflict detector. Basic home-air use must not require sensors.

No requirement exists to build microservices, queues, a vector database, a separate analytics application, or a multi-agent runtime inside SmogWise. Antigravity's development agents and the product's runtime AI are different systems.

## Product success and evidence
A working outcome requires correct persisted state, understandable explanations, and an achievable next action. Evaluate representative cases rather than inventing a global accuracy score. Collect evidence for: privacy respected; hard commitments preserved; consent enforced; routing mode truthfully identified; estimates tied to a real baseline; home advice grounded in approved evidence; graceful recovery after unavailable providers.

Do not equate reduced CO2 with reduced street-level pollution exposure. Do not claim measured indoor-air improvement from completing an action. Do not assert competition novelty or health outcomes without supporting research.

## Change procedure
A proposed addition must state the user problem, affected requirement, acceptance case, dependencies and capacity cost. Coordinator updates this file and the decision register before expanding work. Reversible details within an approved task may be chosen by its agent and recorded in the handoff.

## Requirement traceability
P-01 household permissions → shared platform and all features.
P-02 flexible routines with protected commitments → F01.
P-03 voluntary shared journeys with privacy and constraints → F02.
P-04 eco-routing-first with fallback → F02.
P-05 honest effect explanations → F02 impact and F06 guidance.
P-06 personalized practical indoor-air actions → F06.
P-07 validated AI contribution → all features plus 04_AI_POLICY.md.
P-08 separate frontend/backend and no local containers → 02_ARCHITECTURE.md.
