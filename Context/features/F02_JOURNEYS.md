# F02 — Sustainable Journeys and Shared-Ride Impact

Version 1.0 | Owner: journeys workstream | Read with shared contracts and AI policy

## Outcome
Suggest voluntary shared journeys that respect privacy, timing and eligibility, then explain the household travel effect against what people would otherwise do.

## Inputs
Trip owner, endpoints, travel mode, departure/arrival window, vehicle/engine type where needed, seats, eligible participants, allowed detour, no-extra-stop flag, priority/flexibility, visibility and explicit matching preference. Capture each affected person's real baseline mode/journey before claiming a saving. Unknown baseline means limited comparison, not an assumed private car journey.

## Routing policy: approved invariant
For an eligible initial request, request Google's eco-routing and evaluate its suitability against hard constraints. If unsupported, incompatible, unavailable or in conflict with required timing/preferences, use ordinary Google routing. Known ineligible requests go straight to ordinary routing with an explicit reason rather than repeatedly sending invalid requests.

Google's current documented eco-routing limitations include supported regions/modes and no intermediate waypoints; these must be rechecked during I0-03. Added pickup/drop-off stops therefore use the ordinary-routing path when that restriction applies. Do not substitute an ordinary route while retaining an eco-route label. Eco-routing and ordinary-routing are provider capabilities, not emissions calculations invented by the LLM.

Record requested policy, selected mode, provider/version or capability metadata as available, calculation time, distance/duration, relevant constraints, verification state and fallback reason. If both paths fail, mark the route unverified, preserve existing plans and offer retry/manual recovery. No invented map line or ETA presented as verified.

## Matching and invitation flow
1. Filter to journeys explicitly permitted for matching, authorized members, eligible drivers and available seats.
2. Use a low-cost geographic/time prefilter to identify candidates; do not make a route API call for every possible member pair.
3. Evaluate candidate pickup/drop-off routes through the routing adapter and check total timing, stop rules, detour limits and participant constraints.
4. Present only feasible invitations, or clearly separate alternatives requiring a preference change. A no-extra-stop trip cannot become a proposed ordinary invitation that violates the rule.
5. Show the minimum necessary route/location information. Broader route publication requires separate permission.
6. Obtain driver/passenger and guardian approvals as required. Revalidate current trip versions and seats before confirming.
7. Create confirmed state once; notify only authorized recipients. Changed/cancelled trips invalidate affected invitations and prompt limited replanning.

Matching consent allows the backend to evaluate relevant private details for that purpose; it does not automatically make those details visible to every household member or to the AI provider.

## Example
Mother requests a route to work and initially gets a suitable eco-route. Her permitted trip is considered for the son's school journey. The added school stop triggers ordinary routing under the documented restriction. The backend checks the school deadline, mother's work arrival and detour limit. A feasible proposal shows pickup timing, added minutes and impact assumptions. Until approvals finish, the plan remains proposed. If mother has selected no additional stops, skip the invitation. Father is not assumed available simply because sharing would save fuel.

## Transparent impact method
Define a comparison set containing every affected journey, including relevant return legs. Compare total baseline vehicle distance/fuel/emissions with proposed vehicle distance/fuel/emissions using a consistent method. Distance difference alone is not a measured emissions difference. Use provider fuel estimates or reviewed factors only where applicable; disclose method, vehicle assumptions, units and uncertainty.

A person who would walk contributes zero avoided car distance. A car detour may worsen the outcome. A passenger not boarding a scheduled bus does not automatically remove that bus's emissions. EV comparisons need supported energy/emissions factors; never invent a universal grams-per-kilometre rate.

Label results: route distance/duration from provider, fuel estimate if supported, derived emissions estimate if justified, assumptions and unavailable values. Show negative or uncertain benefits honestly. Planned comparisons are distinct from completed-trip records. Use a stable comparison identifier so the same household saving is counted once across planner, journey and dashboard views.

## AI boundary and interface
Backend computes matching, constraints and impact. AI receives a validated permitted summary and explains it. The screen shows selected route/mode, fallback reason, pickup/drop-off, timing, baseline/proposal comparison, permissions, invitation state and limitations. Fuel efficiency or CO2 reduction does not imply cleaner inhaled air along that road.

## Incremental delivery
J1: Native provider integration and a single route with explicit verification state.
J2: Eco eligibility, constraint check and ordinary fallback.
J3: Permitted candidate matching and validated intermediate stops.
J4: Required approvals, version/seat concurrency and cancellation.
J5: Baseline comparison and planned/completed impact without double counting.

## Acceptance scenarios
Eligible request prefers eco-routing; unsupported location/mode uses normal routing with reason; pickup requiring incompatible intermediate stops switches correctly; both route calls failing never produce a verified route; private non-matching trip is excluded; fixed meeting/no-stops preserved; stale invitation cannot confirm; last seat is not reserved twice; walking baseline never becomes a claimed avoided car trip; negative benefits are visible; duplicate acceptance does not double-count impact.

## Feasibility boundaries
Before implementation validate target-region coverage, account access, quotas, pricing, response fields, retry policy, map display/attribution, allowed caching/retention and geometry storage. A general Google Maps UI feature does not establish identical Routes API support. Prefer fewer candidates and bounded calls to a costly exhaustive route matrix. Street-level pollution exposure routing is outside scope without suitable data and research.
