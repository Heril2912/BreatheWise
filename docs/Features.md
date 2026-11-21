# SmogWise — Agreed Project Direction

Version: 1.0  
Date: 21 November 2026  
Status: Agreed product direction; detailed implementation research pending

## 1. Purpose

SmogWise is a GenAI-powered assistant that helps families navigate severe winter smog and urban air pollution. It combines shared routines, practical travel coordination, and personalized home-air improvements, while explaining the likely impact and limitations of each choice.

The primary users are members of the same household. Community coordination may be explored later; it is not a separate first-release module.

## 2. The three agreed features

| Feature | Purpose | Main outcome |
|---|---|---|
| 1. Family Day Planner and Replanning | Coordinate routines and repair plans when circumstances change | A feasible family plan with accepted responsibilities |
| 2. Sustainable Journeys and Shared-Ride Impact | Prefer suitable eco-routes, identify voluntary shared journeys, and assess their benefit | An agreed journey with a transparent comparison |
| 6. Home Air Action Plan | Recommend practical indoor-air improvements suited to the household | A prioritized, evidence-backed action plan |

The label “Feature 6” is retained for continuity. The former cooking and recipe feature has been replaced. The previously rejected indoor activity conflict detector is also excluded.

## 3. Shared household foundation

Each member can add or update routines at any time. Activities record responsibility, time requirements, location where relevant, priority, flexibility, and sharing preferences. Priority and flexibility are separate: an essential task may still be movable within a time window.

The shared space supports task ownership, duplicate-request checks, voluntary reassignment, notifications, and completion tracking. For example, if two people request tomatoes, the assistant checks whether they mean the same purchase or additional quantities before proposing a merge. This is ordinary errand coordination, not a pantry or recipe system.

Members control the visibility of their activities and journeys. Private journeys are excluded from shared matching unless the owner explicitly allows matching. Scheduling still respects the owner's unavailability without disclosing the private commitment. Membership does not grant unrestricted access to another person's movements.

Suggestions, acceptance, and completion are different states. A responsibility is not reassigned merely because AI suggested someone.

## 4. Feature 1 — Family Day Planner and Replanning

### Agreed behavior

The assistant helps families organize their day around fixed commitments, flexible activities, and responsibilities. When someone becomes unavailable, a journey changes, or relevant pollution conditions change, it identifies affected activities and proposes practical adjustments.

The planner respects locked commitments, authorized substitutes, privacy choices, travel time, deadlines, and each person's willingness to accept more work. It should favor limited changes that resolve the problem. Any unresolved essential responsibility remains clearly visible.

Pollution information can inform flexible outdoor activities. Forecast improvement does not automatically mean safe air, and fixed obligations cannot simply be moved to a cleaner hour.

### Example

Mother can no longer collect her son from school. Father has a locked meeting and cannot take additional stops. An adult sibling has permitted matching and is travelling nearby. SmogWise checks timing and eligibility, proposes the sibling as a replacement, and requests the required agreement. Only after acceptance and revalidation does the confirmed plan change.

### Broad implementation approach

Store structured activities, dependencies, availability, permissions, and plan revisions. AI interprets requests and explains proposed repairs. Application logic checks feasibility and applies accepted changes. Replanning focuses on affected activities instead of rebuilding everyone's schedule after every edit.

## 5. Feature 2 — Sustainable Journeys and Shared-Ride Impact

### Agreed routing policy: eco-routing first, ordinary routing on conflict

For an initial eligible journey, SmogWise first uses Google's eco-routing to obtain a fuel- or energy-efficient route. It checks that option against arrival deadlines, user preferences, and other mandatory constraints.

If eco-routing is unsupported, unavailable, incompatible with the request, or conflicts with required timing or journey constraints, the system switches to ordinary Google routing. An added pickup or drop-off requiring intermediate stops is one such incompatibility under the currently documented eco-routing API.

Known unsupported requests should go directly to the ordinary-routing fallback rather than repeatedly sending an invalid eco-routing request. If ordinary routing also fails, show that the route could not be verified and preserve the user's existing plan.

The interface records and explains the selected routing mode and the fallback reason. A route calculated using ordinary routing must not be labelled as a Google eco-route.

Google currently documents regional and mode restrictions, no eco-routing support in Compute Route Matrix, and no intermediate waypoints for eco-route requests. These capabilities must be rechecked during implementation research. [R1]

### Shared journeys

Match only permitted journeys. Check departure windows, destinations, travel direction, seats, authorized participants, arrival deadlines, and maximum additional time or distance. Show invitations to the relevant members and update the plan after the required acceptance.

An important meeting can be marked “no additional stops.” The assistant must respect that restriction rather than treating environmental benefit as permission to override it.

### Example

Mother initially receives a suitable eco-route to work. A school drop-off opportunity is identified with her permission. Because the revised trip includes an intermediate stop, SmogWise switches to ordinary routing, checks the school and work arrival times, and presents the detour and household travel comparison. If the arrangement exceeds her limits, it is rejected or offered as an explicit alternative requiring changed preferences.

### Impact explanation

Compare the proposal with what each person would actually do otherwise. Include avoided journeys, detours, return trips where relevant, and vehicle differences. Sharing does not automatically reduce emissions: adding a detour for someone who would walk may increase fuel use.

Show vehicle-distance changes and supported fuel or emissions estimates with assumptions. Keep the comparison method consistent or disclose differences between estimation methods. Track planned benefit separately from completed actions, and count each household saving once. Fuel efficiency and lower CO2 do not establish that a route has cleaner air or lower personal exposure.

### Broad implementation approach

Use a routing-provider adapter for eco-routing and ordinary routing, deterministic matching and feasibility checks, and a separate impact calculation component. AI interprets preferences and explains validated results; it does not invent road distances, travel times, or savings.

## 6. Feature 6 — Home Air Action Plan

### Agreed behavior

Collect a short home profile: location, housing type, room sizes where useful, ventilation, cooking/heating fuels, reported pollution sources, existing equipment, budget, and restrictions such as rented accommodation.

Combine that profile with suitable outdoor information and reviewed guidance to suggest prioritized actions. Explain what to do, why it matters, effort or cost, expected benefit, and limitations. Allow the family to reject impractical actions and receive feasible alternatives.

The plan considers source control, appropriate ventilation, and supplemental filtration. These are established indoor-air improvement strategies. [R2]

### Example

A family reports a rented apartment, indoor incense use, LPG cooking, one purifier, and no renovation budget. SmogWise asks targeted follow-up questions, then proposes practical source reductions, appropriate use of existing exhaust equipment, and checking purifier capacity against the room. It distinguishes actions the family can complete from issues needing landlord support.

### Broad implementation approach

Store the home profile, reviewed guidance, proposed actions, accepted responsibilities, and completion records. AI personalizes and explains recommendations using approved evidence. Application checks prevent unsupported equipment claims and fabricated indoor measurements.

Show achievable alternatives such as using existing resources, making small improvements within a chosen budget, or seeking building support. Basic use does not require indoor sensors. Without measurements, report actions completed and likely benefits rather than a numerical reduction in indoor pollution.

## 7. How the features connect

The household plan connects responsibilities and travel. A new errand can prompt a permitted ride or task-sharing suggestion; a cancellation can trigger replanning. Home-air actions can become accepted household tasks with reminders. Each feature also remains useful independently.

A representative demonstration: a member becomes unavailable for an errand, the planner proposes an eligible substitute's existing journey, the journey feature selects the appropriate routing mode and compares impact, and a household member completes a personalized home-air action. The interface shows the actual approvals, saved changes, and completion states.

## 8. Broad architecture and AI boundaries

Proposed foundation, based on the uploaded universal blueprint:

| Layer | Direction |
|---|---|
| Interface | React, TypeScript, Vite, reusable CSS design tokens |
| API | FastAPI with validated request and response schemas |
| Shared records | PostgreSQL with structured ownership and revisions |
| AI | Server-side provider adapter; Gemini is the proposed default, subject to verification |
| External information | Google routing, suitable air/weather sources, reviewed indoor-air guidance |

AI receives only the relevant permitted context and returns structured proposals, explanations, evidence references, and questions. The server validates outputs before presenting actionable results. Secrets stay server-side. On provider failure, saved plans remain available and users retain manual controls.

Core records cover households, memberships, activities, trips, vehicles, permissions, proposals, approvals, home profiles, home-air actions, environmental facts, evidence sources, and impact records. Detailed schemas and API contracts will follow research.

## 9. Development procedure

Development will be performed through Antigravity AI. We will create a dedicated prompt folder in the next planning stage, with a small authoritative set of stable requirements and flexible implementation/status records. This document establishes the product direction; it does not finalize that folder's files.

Follow the blueprint's four phases: research and define; build the core product; refine intelligence and experience; verify and prepare submission. Use bounded checkpoints and focused verification of material behavior.

## 10. Decisions reserved for implementation research

- Routing coverage in the target region, fallback behavior, quotas, cost, licensing, and retention.
- Air-quality data sources, freshness, spatial resolution, AQI conventions, and forecast limitations.
- Matching and replanning methods, notification behavior, and handling simultaneous updates.
- Comparable impact baselines, emission factors, uncertainty, and completion evidence.
- Home-profile questions, source-backed recommendation rules, and practical evaluation cases.
- Authentication, permissions, deployment, final data schema, AI contracts, and prompt-folder structure.

No unsupported accuracy, health improvement, novelty, or emissions-saving claims are part of the agreed scope.

## References

- [P1] Uploaded PromptWars_Universal_Project_Blueprint.docx — working method and proposed engineering foundation.
- [R1] Google Maps Platform, Get an eco-friendly route. Checked 21 November 2026. https://developers.google.com/maps/documentation/routes/eco-routes
- [R2] US EPA, Guide to Air Cleaners in the Home. Reviewed during project research. https://www.epa.gov/indoor-air-quality-iaq/guide-air-cleaners-home

