# F06 — Home Air Action Plan

Version 1.0 | Owner: home-air workstream | Replaces the former recipe feature

## Outcome
Give a household a practical prioritized set of indoor-air actions suited to its location, dwelling, sources, equipment, budget and control over the property. Explain the supporting evidence and uncertainty. Basic use requires no sensors.

## Home profile
Collect only information needed for useful advice: approximate location; dwelling/rental constraints; rooms and approximate size where relevant; ventilation and exhaust arrangements; cooking/heating fuels; user-reported sources such as smoke/incense; existing purification equipment; household budget; and feasibility preferences. Sensitive health details are optional and require an explicit purpose and appropriate handling; the first version does not need a medical history.

Permit unknown answers. Ask targeted follow-up questions when a recommendation depends on missing information. Mark profile facts as reported or measured. Optional sensor values require source, units, room and time before being interpreted.

## Evidence and recommendation flow
1. Validate and save the profile with household access checks.
2. Load suitable environmental facts with pollutant, source, geography, timestamps, AQI convention and freshness.
3. Select reviewed guidance relevant to the reported sources and dwelling constraints.
4. Generate structured recommendations using only approved evidence and allowed profile context.
5. Validate evidence references, applicability and claims. Rank by practical relevance and feasibility, with explicit reasons.
6. Present achievable options: use existing resources, small improvements within budget, or building/landlord support.
7. Member accepts, dismisses or marks a suggestion impractical. Generate a feasible alternative when possible.
8. Accepted actions may be assigned and linked to planner tasks with idempotent creation. Completion records what was done, not proven pollutant reduction.

## Evidence model and guardrails
Begin with reviewed authoritative source-control, ventilation and filtration guidance. Each evidence item needs publisher, URL, reviewed statement, applicability, limitations, review date and source ID. Advice that depends on a product specification must reference the actual specification or ask for it. Do not infer purifier capacity merely from price or brand.

Source control, suitable ventilation and supplemental filtration are distinct measures. Do not universally instruct opening all windows during severe outdoor pollution. Do not universally advise sealing a dwelling without considering indoor sources, combustion, moisture and necessary ventilation. Particle filtration does not imply removal of all gases or prevention of carbon-monoxide hazards. Do not suggest ozone-generating devices as an air-cleaning hack.

These constraints guide evidence retrieval; they are not a substitute for reviewing current guidance for each recommendation. The application is a practical assistant and must not diagnose illness or certify that a room is safe.

## Environmental-data limitations
City or grid-level outdoor data cannot establish indoor concentrations or street-specific exposure. Distinguish official observations, model estimates and forecasts. AQI is an index with a specific convention and averaging period, not a universal interchangeable number. Never relabel US AQI as Indian AQI. If no relevant fresh outdoor information is available, show that limitation and provide only advice justified without it.

Indoor measurements, if later supported, are not mandatory and are not assumed accurate without context. Do not promise percentage reductions, health benefits, or a before/after improvement from a checklist completion alone.

## Example
A family rents a flat, reports indoor incense, LPG cooking, one purifier and no renovation budget. The assistant asks about exhaust setup and purifier model/room size only where necessary. It proposes evidence-backed source reduction and suitable use/maintenance of existing equipment, then identifies any issue requiring landlord support. It explains why advice is conditional when specifications or outdoor data are missing. The family accepts a filter-maintenance task and links it once to the planner. On completion the interface reports the completed action; it does not claim a measured fall in PM2.5.

## AI input/output and presentation
Input: permitted profile fields, reviewed guidance snippets/IDs, relevant environmental facts and practical constraints. Output: action title, applicable condition, reason, evidence IDs, priority rationale, effort/cost category, missing inputs, limitations and alternatives. Backend verifies these fields and owns state transitions.

Show prioritized action cards with what to do, why it matters, evidence link, effort/cost assumptions and accept/dismiss controls. Distinguish suggested actions, accepted responsibilities and completed actions. Present follow-up questions separately from confident instructions. Avoid a generic chat transcript as the only usable interface.

## Incremental delivery
H1: Short profile with persistence, permissions and unknown answers.
H2: Reviewed evidence set and validated initial action cards.
H3: Feasible alternatives based on equipment/budget/rental constraints.
H4: Accepted actions, completion tracking and planner links.
H5: Profile updates mark affected recommendations outdated and produce reviewed replacements.

## Acceptance scenarios
| Case | Expected behavior |
| --- | --- |
| Unknown purifier specifications | Ask or qualify advice; no invented capacity |
| Severe outdoor pollution | No unconditional windows-open rule |
| Missing/stale outdoor information | Explain limit; retain justified basic guidance |
| Renter with no budget | Prioritize feasible existing-resource actions |
| Model cites unknown source | Reject or repair within bounded policy |
| Repeated planner-link request | One linked task, not duplicates |
| Action completed without sensors | Show completed action, no numerical air-improvement claim |
| Another household requests profile | Deny unauthorized access |
| Profile changes | Mark dependent old advice stale/superseded |

## Further research
Review source-control, ventilation, combustion and filtration advice; evaluate regional building relevance and equipment sizing inputs. Define freshness and applicability rules, a small recommendation rubric and representative cases before claiming useful personalization. Do not expand into recipes, unrelated wellness or an equipment shopping platform.
