# BreatheWise Voice Phase 2B Handoff
## Structured Language Interpretation & Proposal Previews

**Date**: 2026-11-24 (Asia/Kolkata)  
**Status**: Completed and Verified (Phase 2B Complete; ready for Phase 2C)  
**Milestone**: Voice Phase 2B (2B.1 Baseline, 2B.2 Adapter/Interpretation, 2B.3 Candidate Retrieval & Previews)  
**Branch**: `backend-ai`  

---

### 1. Checkpoint Scope and Delivered Capabilities

Phase 2B implements the server-side AI interpretation layer connecting typed text to validated activity proposal previews without performing any domain mutations:

1. **Authenticated Provider Adapter (`app/ai/adapter.py`)**:
   - Pinned to configured model `qwen/qwen3-4b-2507`.
   - Sends the server-side API token (`LMSTUDIO_API_KEY`) via Bearer authentication to LM Studio's OpenAI-compatible endpoint (`http://127.0.0.1:1234/v1/chat/completions`).
   - Uses strict JSON Schema structured output mode (`LMSTUDIO_RESPONSE_SCHEMA`).
   - Enforces `follow_redirects=False` to prevent token leakage.
   - Strictly bounded timeouts: connect 3.0s, read 12.0s, total 14.0s (fitting within the frontend client's 15.0s timeout).
   - Rejects truncated generations (`finish_reason == "length"`), non-JSON responses, or malformed choice arrays.

2. **Versioned Prompts & Schemas (`app/ai/prompt.py`, `app/ai/schemas.py`)**:
   - Prompt & Schema Version: `2026-11-24.v1`.
   - Discriminated outcome branches: `propose`, `clarify`, `query`, and `no_action`.
   - Supported operations initially limited to: `create_activity`, `update_activity`, `query_activities`.
   - Strictly forbids extra fields (`extra="forbid"`), enforces bounded arrays/strings, and requires verbatim evidence substrings.
   - Treats user inputs and activity titles as untrusted text; preserves negation, conditions, and relative time expressions.

3. **Authorized Candidate Activity Retrieval (`app/ai/candidate_retrieval.py`)**:
   - Queries activities scoped to `household_id` and bounded to relative dates or keyword tokens.
   - Enforces actor visibility rules via `ActivityService.can_view_activity`:
     - Adult self-only or persisted privacy preferences (`household`, `selected_adults`, `private`).
     - Managed-child activities restricted strictly to active guardians.
   - Excludes unauthorized records from prompt context.
   - Caps candidates to a strict maximum (default 10) and tracks whether the set was truncated.

4. **Domain State Validation & Proposal Previews (`app/ai/proposal_validator.py`)**:
   - Re-verifies model-proposed candidate targets against fresh database records.
   - Detects mid-inference stale version conflicts (`STALE_CONTEXT`) if an activity is updated concurrently.
   - Validates proposed edits against `ManualCreateActivityRequest` and `ManualUpdateActivityRequest`.
   - Constructs unpersisted proposal previews with authoritative before-states, diff changes, and non-executable preview identifiers.
   - **Zero Domain Mutations**: Never creates records in `activities`, `activity_events`, or `activity_idempotency`.

5. **Authenticated Interpretation Endpoint (`app/ai/router.py`)**:
   - `POST /api/v1/households/{household_id}/assistant/interpret`.
   - Protected by session authentication, CSRF cookie verification, and household membership validation.
   - Returns discriminated response variants: `proposal_preview`, `clarify`, `query_result`, `no_action`, or `error`.

---

### 2. Changed & Added Files

- `backend/app/core/config.py`: Added LM Studio settings and timeout configuration.
- `backend/.env.example`: Added example configuration keys for LM Studio.
- `backend/app/main.py`: Registered assistant interpretation router.
- `backend/app/ai/adapter.py`: HTTP client adapter for LM Studio.
- `backend/app/ai/candidate_retrieval.py`: Authorized candidate activity retrieval service.
- `backend/app/ai/exceptions.py`: Normalized exception definitions.
- `backend/app/ai/prompt.py`: Versioned prompt templates and JSON schemas.
- `backend/app/ai/proposal_validator.py`: Domain validation and unpersisted preview construction.
- `backend/app/ai/router.py`: API route for `/assistant/interpret`.
- `backend/app/ai/schemas.py`: Pydantic validation contracts and discriminated unions.
- `backend/tests/test_ai_interpretation.py`: 17 deterministic tests for adapter and service.
- `backend/tests/test_assistant_api.py`: 10 deterministic tests for HTTP endpoints and previews.
- `backend/tests/smoke_lmstudio.py`: Diagnostic script for live smoke evaluation.

---

### 3. Verification & Checks Executed

1. **AI Interpretation Unit Tests (`backend/tests/test_ai_interpretation.py`)**:
   - 17/17 tests passing (auth headers, timeouts, connection refused, truncation, malformed JSON, discriminated outcomes, quote verification, input bounds).
2. **Assistant API Integration Tests (`backend/tests/test_assistant_api.py`)**:
   - 10/10 tests passing (auth/CSRF/origin guards, cross-household isolation, create preview zero writes, update preview with diff, stale version conflict, clarify, query, no action, and candidate privacy filtering).
3. **Full Regression Suite**:
   - 82/82 total backend tests passing in ~14.8s across auth, households, child profiles, invitations, activities, and AI interpretation.
4. **Offline / Degraded Mode**:
   - Manual activity CRUD endpoints continue functioning normally without LM Studio running.

---

### 4. Configuration & Setup Requirements

To connect to LM Studio locally:
1. Ensure LM Studio server is running on `http://127.0.0.1:1234/v1` with model `qwen/qwen3-4b-2507` loaded.
2. In `backend/.env`, set:
   ```bash
   LMSTUDIO_ENABLED=true
   LMSTUDIO_BASE_URL=http://127.0.0.1:1234/v1
   LMSTUDIO_MODEL=qwen/qwen3-4b-2507
   LMSTUDIO_API_KEY=<your_lm_studio_server_api_token>
   ```
3. Run the live smoke check script:
   ```bash
   cd backend && source .venv/bin/activate && PYTHONPATH=. python3 tests/smoke_lmstudio.py
   ```

*(Note: Live smoke evaluation in automated sandbox is blocked until `LMSTUDIO_API_KEY` is configured in `backend/.env`)*.

---

### 5. Prerequisites & Scope for Phase 2C (Next Milestone)

Phase 2C will implement the mutation and review persistence loop:
- **Pending Proposal Storage**: Persisting user-reviewed proposals with configurable TTL and expiry enforcement.
- **Review / Apply / Reject Endpoints**:
  - `POST /api/v1/households/{household_id}/assistant/proposals/{proposal_id}/apply`
  - `POST /api/v1/households/{household_id}/assistant/proposals/{proposal_id}/reject`
- **Apply-Time Re-validation**: Re-verifying optimistic concurrency version and permissions immediately before atomic commit.
- **Idempotent Mutation**: Idempotent proposal application emitting standard domain events (`activity_created`, `activity_updated`).
- **Complete Reviewed-Save Verification**: End-to-end integration proving typed input → proposal preview → user review → atomic commit.
