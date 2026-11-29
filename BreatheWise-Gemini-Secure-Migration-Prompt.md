# BreatheWise — Secure migration from LM Studio to Gemini

Prepared 29 November 2026 · Asia/Kolkata.

## Recommended approach and your setup

Use **Gemini Developer API**, authenticated with a key created in Google AI Studio, from the existing **FastAPI backend**. Start with **`gemini-3.8-flash`**, which Google's current model catalog identifies as stable and supports structured output. This is a starting recommendation for BreatheWise's interpretation workload, not a claim that its CRUD accuracy has already been tested. Keep the model configurable and verify availability with your actual project.

Keep the current local speech-to-text service and Kokoro text-to-speech service. Replacing the text interpreter does not replace audio input/output. LM Studio should no longer be required for ordinary assistant use after successful migration; do not uninstall models or remove local caches.

Your necessary steps:

1. Open [Google AI Studio API keys](https://aistudio.google.com/apikey). Create/select a dedicated BreatheWise project and create a key through the current UI. Google's documentation now describes new AI Studio keys as authorization keys, restricted to the Gemini API by default. Verify the project's actual key permissions and restrictions; do not broaden them to fix an error.
2. For synthetic development, an available free tier can establish integration. For real private household use, prefer a billing-enabled project: unpaid-service terms allow product-improvement use and warn against submitting personal/confidential data. Paid-service terms differ, but do not mean zero retention. Check [current pricing](https://ai.google.dev/gemini-api/docs/pricing) and your project's actual limits before enabling billing. Charges require your explicit account-side action.
3. After Antigravity prepares configuration, privately enter the key in the existing ignored `backend/.env`, or the hosting platform's backend secret settings. Do not paste it into a chat, prompt, terminal command, frontend file, screenshot or Git commit. Use the actual configuration names implemented by Antigravity, intended to follow the example below.
4. Restart the backend after configuration. Start frontend and existing STT/TTS services as usual. After the live checks pass, LM Studio can stay closed. Antigravity must provide commands based on the actual repository rather than requiring you to implement integration code yourself.
5. In AI Studio/Cloud, review usage and quotas; configure alerts and any available project spending controls. Alerts are notifications, not a guaranteed hard spending cap. The backend must also enforce its own bounded usage. If a key leaks, revoke/rotate it and inspect usage.

Intended configuration, with a placeholder only:

```dotenv
LLM_PROVIDER=gemini
GEMINI_MODEL=gemini-3.8-flash
GEMINI_API_KEY=replace_privately_in_backend_only
```

Antigravity must adapt these names to an existing equivalent configuration rather than adding conflicting settings. The tracked `.env.example` contains only an empty/obvious placeholder; the actual secret stays ignored. No `VITE_` variable contains this key.

**Product constraint to resolve before wider release:** Google's current API terms restrict API clients directed toward or likely to be accessed by under-18s. BreatheWise includes managed-child profiles. An adult scheduling an activity for a managed profile is different from letting a child directly operate the AI assistant; an adult login alone does not establish release eligibility for a child-facing product. Implement and test this migration as adult-operated, keep existing guardian rules, and review actual intended audience/access against the current terms before releasing it to families. Do not treat paid billing or parental consent as automatically removing that restriction.

The remaining work belongs to Antigravity. Neither a key nor a provider swap can guarantee no outages, quota limits or future maintenance. The goal is a complete integration where your routine work is configuration and starting the existing app.

---

## BEGIN ANTIGRAVITY IMPLEMENTATION PROMPT

Implement the secure migration of BreatheWise's text interpretation from the current local LM Studio provider to the Gemini Developer API. Use the existing repository, including the most recent code-quality changes. Complete application wiring, configuration, dependency updates, focused verification and one handoff. Do not return a standalone Gemini demo and ask the user to integrate it.

### 1. Inspect the accepted runtime before editing

Read repository instructions, working-tree status and current handoffs. The conversation has historical paths, not the current full source tree. Locate current owners of settings, provider interface/factory, prompt/schema, provider response adaptation, turn/proposal workflow, safety/authorization validation, speech formatting and tests.

Prior reports mention `backend/app/ai/prompt.py`, `speech_formatter.py`, `forecast_cache.py`, planner services and frontend `AssistantPage.tsx`. The preceding refactor may have moved them. Follow actual imports; do not recreate historical files or introduce duplicate owners.

Trace one complete path: authenticated finalized text → interpretation → validation → clarification/proposal/query → explicit acceptance → authorized commit → response/speech. Identify every local-model-specific assumption: OpenAI-compatible endpoint, model alias, response envelope, timeout, readiness probe and prompt wording.

Preserve unrelated edits. Do not reset the repository, expose `.env`, reinstall working environments or expand this into a new UI, voice stack or database migration project.

### 2. Model and SDK choices

- Default model: `gemini-3.8-flash`, currently listed by Google as stable with structured output. Verify the configured model is accessible to this key/project and supports the actual JSON schema before claiming live readiness.
- Use official Python **`google-genai`**, imported through `google.genai`, in the main backend environment. Resolve a compatible version through the existing dependency manager and lockfile. Do not use the legacy `google-generativeai` package, install Gemini in the Kokoro environment or add a browser SDK.
- Verify the current official SDK reference for the selected model/API. Use a supported stateless text-generation path with schema-constrained output. Do not copy obsolete SDK arguments or switch to a stateful conversation service just because a new quickstart uses it.
- Keep provider-owned chat history, files, explicit caches, background jobs and optional tools disabled/uncreated. If the selected API has storage defaults/options, verify and minimize storage explicitly; do not assert zero provider retention.
- For this model, the current docs list thinking levels `low`, `medium`, `high`, and say `minimal` is unsupported. Start with the supported low-latency setting and a measured output budget that still permits the complete JSON response. Do not force old-model thinking/temperature controls onto a newer model. Keep parameters explicit and documented only where supported.
- No dynamic `latest` alias, automatic upgrade, hidden switch to a more expensive model or silent fallback to another provider. Invalid/unavailable configuration produces a controlled error and a clear diagnostic.

### 3. Put Gemini behind the current interpreter interface

Keep this application path:

`Browser → authenticated BreatheWise API → Gemini adapter → existing validation/workflow`

The Gemini adapter owns credentials, SDK calls, provider schema translation, completion-status handling, output extraction, provider error mapping and usage metadata. Application services retain all authority over activities and proposals.

Return the existing internal interpretation envelope. Do not let Gemini-specific objects escape into planner services, database models, frontend contracts or speech formatting. Reuse a small existing provider factory rather than a new plugin framework.

Use a reusable client with the correct FastAPI lifespan and async resource cleanup. Avoid model/network initialization at import time. Use supported async I/O or an appropriate existing offload boundary; do not block the event loop or start an event loop per request. Ensure timeout/cancellation results cannot update a superseded conversation or household.

Explicitly supply the validated backend key to prevent ambiguous environment-variable precedence. Use fixed trusted Google HTTPS endpoints with certificate verification. No frontend-provided model name, endpoint, API key or generation settings. Do not forward browser cookies, authorization headers or CSRF tokens to Google.

### 4. Keep the contracts that made CRUD reliable

Preserve the existing prompt's authoritative constraints, schema version and tested provider adaptation where applicable. Gemini's richer schema support is not a reason to redesign all four CRUD contracts.

- Preserve create, query, update and dedicated cancellation semantics; backend derives/enforces CRUD family and the supported operation count.
- Preserve allowed decision values, clarification, negation, target selection, ambiguity and missing-field handling. Unknown information stays unknown.
- Preserve omitted-versus-null fields, partial update behavior and cancellation's status-only semantics. An unresolved update cannot fall back to create.
- Preserve actor/subject separation, household/guardian permissions, proposal IDs/revisions, activity version checks, idempotency and transaction ownership.
- Relative dates use the captured request-local clock/timezone. Moving dates keeps the same activity ID and unchanged unrelated fields.
- Success text follows commit; no model-generated claim can authorize or prove a save.
- Keep the existing compact chat plus structured interpretation approach, bounded contextual memory and exact required entity references.

Use native structured output with JSON MIME type and a supported schema derived from the existing authoritative contract. Adapt unsupported JSON Schema features at the provider boundary without dropping business constraints. Keep strict server-side Pydantic and semantic validation after parsing. Valid JSON is not proof that an activity target, permission or date is correct.

Handle empty output, provider safety blocking/refusal, missing candidates, truncation/token-limit stops, invalid JSON, wrong enums, schema mismatch and valid-but-invalid commands. None may produce a mutation or fabricated success. Do not attempt to salvage executable commands from partial JSON using regex. Keep raw output private and bounded; do not log personal prompts to diagnose parsing.

Do not enable function/tool auto-execution, search grounding, code execution, computer use, URL context or model-driven database/API calls. Gemini interprets the permitted text; the existing backend executes only validated authorized operations.

### 5. Preserve the single-call environmental architecture

Continue using one routine interpretation call to identify command and indoor/outdoor context. The backend then retrieves/reuses forecast facts only when relevant, evaluates the approved severity rules and appends deterministic environmental text/speech.

No second routine Gemini call for outdoor classification, AQI severity, a nicer reply or TTS wording. No routine schema-repair call loop. Existing deterministic approval/rejection dispatch should bypass fresh interpretation where already supported. Replay, details expansion and audio retry must not trigger another model call or mutation.

Preserve forecast cache scope/freshness/coverage, AQI convention, compact disclosure, deterministic warning templates and local Kokoro playback. Gemini must never invent AQI or environmental permission to save.

### 6. Credentials and endpoint security

Implement the following as application behavior rather than advice left to the user:

- Load the key only through backend settings, with secret-aware types and safe representations. Validate presence/obvious placeholder values when Gemini is selected, without logging a prefix, suffix or full key.
- Ensure `.env` and secret variants are ignored. Commit only sanitized examples. Never serialize secret settings through health/config/error endpoints.
- No `VITE_GEMINI_API_KEY`, client-side Google SDK, browser storage, HTML injection, source-map exposure or direct browser-to-Google request.
- Preserve authenticated turn endpoints, CSRF protections for cookie authentication, household scoping and permission checks. CORS is not authentication. Do not create an unauthenticated generic Gemini proxy or endpoint that accepts arbitrary prompts/tool definitions.
- Protect provider diagnostics/readiness checks from becoming public quota-consuming endpoints. Routine health probes must not call Gemini.
- Sanitize SDK/network errors before logs or HTTP responses. HTTP tracing/APM/debug output must not record request headers, keys, query-string credentials, full bodies or private transcripts. Do not print the environment to verify configuration.
- Keep the destination fixed/allowlisted. Ignore or explicitly reject conflicting proxy/base-URL settings that would send the key to an unexpected destination; do not weaken TLS verification.
- Document key rotation through secret replacement and backend restart/deploy. If an existing secret is discovered tracked, report its location without printing it and require revocation; removing a line from Git is not revocation.

Use AI Studio's current restricted key creation flow. Document any account-side step that code cannot perform. Do not automatically provision projects, enable billing, change IAM, weaken restrictions or rotate the user's key.

### 7. Minimize data crossing the new cloud boundary

This migration changes the data flow from local inference to a third-party service. Identify exactly which fields are sent and make that concise information available in current product/privacy documentation.

Send only the finalized turn and bounded, authorized context necessary for interpretation. Do not upload the whole database, full chat history, raw audio, API credentials, cookies, recovery codes, precise addresses, health records or entire managed-child profiles. STT and Kokoro stay local; only the necessary interpreted text context goes to Gemini.

Where feasible, represent authorized candidates with request-scoped opaque references and resolve them locally. Preserve task meaning and target selection; indiscriminate string replacement is not safe redaction. Do not send another household's context or trust model-supplied actor/household identifiers.

No provider-side persistent chat/cache/file resources for convenience. Keep existing local retention rules and privacy-aware logs. Review the actual age/audience terms: migrate as adult-operated and preserve guardianship; do not enable direct child assistant access or claim that a guardian checkbox settles provider eligibility. Do not remove managed profiles or unrelated data as part of this migration.

Document that paid API handling differs from unpaid handling and that paid service is not a zero-retention guarantee. Use synthetic data for live migration checks unless the user has already knowingly configured the appropriate real-data setup.

### 8. Bound latency, failures and spend

Implement finite input/context/output limits, a provider timeout inside an overall turn deadline and bounded concurrent inference. Reconcile the frontend's existing deadline with the backend operation budget; do not globally remove request timeouts.

Use authenticated per-user/household limits and an overall application request/token budget with conservative documented defaults. Enforce admission before inference, including duplicate/in-flight turn handling. Reuse existing storage/limiting infrastructure; PostgreSQL is available if shared atomic accounting is needed. Do not introduce Redis solely for this change.

If enforcement is process-local, state that limitation and restrict the claimed protection to the actual single-process deployment. Multiple workers/instances need shared admission accounting before claiming a global cap. Do not hold database locks/transactions open while waiting for Gemini. Application counters are not a perfect bill guarantee; provider limits and concurrent/in-flight work still matter.

Inspect SDK automatic retries as well as application retries. Default to at most one additional provider attempt for transient throttling/5xx/transport failures within the same total deadline, with jitter/backoff and bounded `Retry-After`. A timeout can leave a billed provider request even if the response is lost; do not promise exactly-once provider billing. Retries never reapply a mutation. Do not retry invalid key/permission/config/schema requests, refusals or exhausted daily/project budget in a loop.

Distinguish authentication/configuration error, model unavailable, quota/throttling, timeout, provider unavailable and invalid interpretation using existing safe error conventions. Preserve input and allow normal manual planner use when AI is unavailable. Missing credentials should make Gemini readiness unavailable with a clear operator message, without disabling unrelated authenticated manual flows.

Record safe metadata: configured provider/model, schema version, request correlation, elapsed time, attempt count, outcome and available token-usage totals including thinking where reported. Do not log chain of thought or private content. Show useful human-facing errors without exposing provider internals.

Keep paid add-ons, search/tools, batch jobs and explicit caches off. Do not claim that budget alerts stop billing. Provide a simple operator setting to disable inference quickly without damaging saved activities.

### 9. Complete the operational migration

Make Gemini the intended active provider once configured and verified. Remove mandatory LM Studio probes, startup prerequisites and local model assumptions from the normal Gemini startup path.

Retain a small existing local adapter as an explicit rollback option only if useful and already cleanly separated; never silently fall back or race two providers. Do not keep unnecessary duplicate abstraction layers. Do not delete installed models, local environments, caches or active STT/TTS launchers.

Update the authoritative README/setup and existing sanitized environment example. Include exact commands based on current manifests, environments and launchers. The user should only need to obtain the key, select billing/settings where appropriate, enter backend configuration and start/restart existing services.

When deployed later, place the key in the host's backend secret facility; do not copy local `.env` into frontend assets or bake it into an image. No deployment or account-side charge is authorized by this implementation prompt.

Short comments are welcome only for a non-obvious contract/security invariant. Reuse current directories and post-refactor module ownership. No unrelated navigation changes or new document set.

### 10. Focused verification and acceptance

Run configured build/type/lint checks and existing affected interpreter/CRUD/environment regressions. Add a few meaningful adapter tests, preferably parameterized, using mocked SDK boundaries:

1. Valid schema output maps into the unchanged internal envelope and existing semantic checks.
2. Refusal/truncation/invalid JSON/wrong command fails closed, with zero mutations.
3. Invalid key, quota and timeout have safe bounded error/retry behavior; no secret appears in captured logs/responses.
4. Late responses/context switches and duplicate approval cannot apply the wrong proposal or save twice.
5. Outdoor context still yields backend AQI evaluation and deterministic speech with no extra routine model call.

Check the built frontend/configuration paths for key exposure without printing any actual secret. Confirm unauthorized calls cannot consume Gemini quota. Check that normal health probes and AQI disclosure/audio replay do not call Gemini.

After the user privately configures a key, run a small bounded synthetic live check through the real adapter, including schema parsing and semantic validation, then one application flow: create at an explicit time → approve once → read back → move the same activity to another date → read back → cancel. Keep a repeated approval check and an ambiguity/clarification example. Use existing deterministic query/approval paths where applicable. No long live-model benchmark or repetitive inference loops.

Verify actual provider/model identity, actual project access, response latency/usage and the intended absence of LM Studio dependency. Record mocked/live/manual evidence separately. Live checks that need unavailable credentials/services must be marked pending with one exact command/procedure; finish independent implementation first. Do not ask the user to paste the key into the conversation.

Return one handoff with actual changed owners/files, SDK/version/API choice, model/configuration, outbound data fields, secret/usage protections, commands/results, remaining limits and a short user setup list. Include explicit rollback instructions if the local adapter is retained. No fake “all secure” claim based solely on passing mocks.

## END ANTIGRAVITY IMPLEMENTATION PROMPT

## Official references checked

- [Model catalog](https://ai.google.dev/gemini-api/docs/models) and [Gemini 3.8 Flash](https://aistudio.google.com/docs/models/gemini-3.8-flash)
- [Official SDKs](https://ai.google.dev/gemini-api/docs/libraries) and [Python SDK reference](https://googleapis.github.io/python-genai/)
- [Structured output](https://ai.google.dev/gemini-api/docs/structured-output)
- [Keys and security](https://ai.google.dev/gemini-api/docs/api-key)
- [Rate limits](https://ai.google.dev/gemini-api/docs/rate-limits) and [pricing](https://ai.google.dev/gemini-api/docs/pricing)
- [Current API terms, including age and data handling](https://ai.google.dev/gemini-api/docs/terms)
