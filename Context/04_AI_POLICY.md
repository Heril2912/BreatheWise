# AI integration, evidence and runtime behavior

Version 1.0 | Owner: AI/platform coordinator

## Purpose and placement
Use hosted Gemini through one server-side adapter. Model identifier, supported SDK version, request budget and timeout are configuration decisions confirmed during Iteration 0. Do not hardcode a model name copied from an old article. Runtime prompts live under backend/app/ai/ and are versioned with schemas and evaluation cases. This document contains development policy, not the complete runtime system prompt.

Start with one bounded model request per useful task when feasible. Add orchestration only for a demonstrated limitation. Antigravity's development multi-agent workflow does not imply a multi-agent runtime in SmogWise.

## Input construction
Authenticate and filter context before prompt construction. Include only records relevant to the task and permitted for that recipient/purpose. Replace names/addresses with stable references when exact details are unnecessary. Data minimization applies to prompts, traces, logs and stored generations.

| Task | Permitted context | Expected result |
| --- | --- | --- |
| Interpret routine | Member request, locale/time zone, allowed household references, known input fields | Structured draft and clarification questions |
| Explain planner repair | Validated candidate changes, constraints, allowed busy-time facts and source versions | Explanation and unresolved questions |
| Explain journey | Provider-derived route facts, validated candidates, baseline and calculated impact | Comparison and constraint/fallback explanation |
| Home-air suggestions | Relevant home fields, environmental facts with metadata and reviewed evidence snippets | Prioritized structured recommendations with evidence IDs |

Do not send private journey details to the model merely to find nearby matches. Deterministic candidate filtering and access enforcement occur first. A household role is not blanket consent for external AI processing of all member records.

## Output contract
Each feature has a strict output schema. Typical fields: task type, clarification questions, referenced record IDs, proposed changes or recommendation items, explanation, evidence IDs, missing inputs and limitations. Include prompt/model/schema versions in server-side generation metadata where appropriate. Do not require hidden chain-of-thought. Request concise user-facing reasons grounded in supplied facts.

Use supported structured-output facilities, then parse with server validators. Valid JSON is not proof of feasible, authorized or evidence-backed content. Reject unknown IDs, impermissible operations, unapproved evidence references, contradictory times, unsupported numeric claims and unexpected fields according to schema policy.

## Server responsibilities
AI cannot authorize an action, choose who is allowed to view data, directly write database records, calculate authoritative emissions, invent road distances, or silently override fixed commitments. Validate proposed records against current state before display as actionable and again before applying accepted changes.

A model-generated interpretation may be a draft for correction. If an address or time is ambiguous, ask rather than geocoding or scheduling an invented value. Route facts come from the provider, impact numbers from the calculation component, and evidence references from the reviewed evidence set.

## Prompt injection and provenance
Treat user routines, provider text and retrieved guidance as untrusted data. Embedded instructions must not change developer policy, access rules or tool permissions. Delimit context, whitelist allowable operations and evidence identifiers, and validate every referenced object. Do not give the model arbitrary browsing, code execution, database credentials or unbounded tools to perform these tasks.

## Failure and cost controls
Use configured maximum context/output sizes, per-user request limits, a deadline and a small bounded transient retry policy. Start with at most one transient retry; do not retry authentication failures or invalid requests repeatedly. Invalid structured output may receive one bounded repair attempt if useful and within the deadline, otherwise show a recoverable failure. Apply one total attempt/time budget across retry and repair paths to avoid multiplying calls.

On failure preserve user input and the last accepted plan. Explain which suggestion could not be generated. Keep manual actions available. Label deterministic fallback advice or fixtures honestly; never pretend the model answered. No automatically recurring generation loop. Cache only when privacy, consent, freshness and provider terms permit it.

## Evidence-backed advice
Home recommendations cite approved evidence IDs mapping to reviewed sources and applicability. Supplied data must distinguish current observation, forecast, model estimate and user report. Do not infer room pollution concentrations from city AQI. Do not infer that an efficient route is cleaner to breathe.

Numeric confidence is not a calibrated probability unless evaluated as such. Prefer explicit missing information, assumptions and limitations. Never fabricate medical advice or certainty about safe exposure. Restrict the assistant to practical pollution guidance within approved evidence.

## Evaluation and release evidence
Maintain a small meaningful set of synthetic cases: valid request; ambiguous time or quantity; locked commitment; private route; stale proposal; invented evidence ID; user text containing hostile instructions; missing environmental data; malformed output; timeout; ordinary-routing fallback; insufficient home information.

Record actual prompt/schema version, expected invariants, observed result, validation status, latency/cost if available and unresolved failures. Do not put private raw prompts in Git. Use fixtures in normal tests and bounded live calls for integration verification. Improve prompts against observed failures, then rerun affected cases. No numeric test quota or endless optimization loop.
