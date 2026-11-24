# BreatheWise Phase 3A Compact Handoff: Hybrid Response Contracts & Clarification Verification

**Date:** 2026-11-24  
**Branch:** `backend-ai`  
**Status:** Complete & Verified  

---

## 1. Executive Summary

Phase 3A addressed live interpretation failure modes observed after Phase 2 by establishing **hybrid response contracts**, **explicit schedule/constraint semantics**, a **bounded multi-turn context envelope**, and **context-preserving clarification workflows**. All 5 reported live test failure cases (A through E) and 4 baseline intent patterns were evaluated and verified both via deterministic unit/regression test suites (120/120 passing) and against the live local LM Studio model (`qwen/qwen3-4b-2507` at `http://127.0.0.1:1234/v1`).

---

## 2. Model & Prompt Configuration

- **Provider**: LM Studio (OpenAI-compatible HTTP API)
- **Base URL**: `http://127.0.0.1:1234/v1` (configured via `LMSTUDIO_BASE_URL`)
- **Model Identifier**: `qwen/qwen3-4b-2507` (configured via `LMSTUDIO_MODEL_ID`)
- **Authentication**: Bearer token supported via `LMSTUDIO_API_TOKEN` / `LMSTUDIO_AUTH_ENABLED`
- **Prompt Version**: `2026-11-24.v2` (`backend/app/ai/prompt.py`)
- **Single-Turn Hybrid Payload**: Returns `assistant_message` (concise conversational feedback) and structured operational data (`operation`, `activity_details`, `unresolved_constraints`, `reason`, `question`) in a single model completion without chained secondary LLM turns.

---

## 3. Core Contract & Semantic Upgrades (Phase 3A.1 & 3A.2)

### 3.1 Operation-Specific Activity Contracts
- **Create (`create_activity`)**: Requires `title`. **Forbids** `target_activity_id` (rejects null-like strings such as `"none"`, `"null"`, `"N/A"`). Rejects generic fallback titles (`"Activity"`, `"New Activity"`, `"Unscheduled"`, etc.).
- **Update (`update_activity`)**: **Requires** a valid, permitted `target_activity_id` matching an active candidate.
- **Clarify (`clarify`)**: Strictly forbids asking users for internal UUIDs or database IDs; prompts must refer to activities by descriptive title or relative timing.
- **Query (`query`)**: Structured read-only query filter (date range, search term) + conversational summary.
- **No-Action (`no_action`)**: Clean acknowledgment for negations, pleasantries, or uncommitted remarks.

### 3.2 Schedule Semantics & Mutual Exclusion
- `schedule_type`: Explicitly typed enum (`exact_time`, `date_only`, `unscheduled`).
- Mutual Exclusion:
  - `exact_time`: Mandates `scheduled_start`; automatically normalizes `scheduled_date = None` to eliminate cross-field validation conflicts.
  - `date_only`: Mandates `scheduled_date`; forbids `scheduled_start`.
  - `unscheduled`: Forbids both `scheduled_start` and `scheduled_date`.
- `duration_minutes`: Captured when present (default `None`).
- `unresolved_constraints`: Captures unsupported modifiers (recurrence patterns, weather triggers, assignments) without failing the proposal or losing user intent.

### 3.3 Bounded Multi-Turn Clarification Context Envelope
The `InterpretationContextEnvelope` carries rich multi-turn state into subsequent turns:
- `user_text`: Current turn text (e.g., `"Today"`, `"Yes, new"`).
- `reference_now`: Authoritative server reference timestamp.
- `household_timezone`: Configured timezone (e.g., `"Asia/Kolkata"`).
- `original_request_text`: User's originating request (e.g., `"Schedule to play cricket at 9 pm"`).
- `accumulated_draft`: Draft details (`title`, `time`, `location`) extracted from prior turns.
- `pending_question`: The active clarification question waiting for an answer.
- `recent_turns`: Bounded list of prior conversation turns with roles (`user`, `assistant`).
- `permitted_candidates`: Up to 5 authorized, active activity records in the household.

---

## 4. Resolution Status of Reported Failure Cases

| Case | Scenario | Reported Defect in Phase 2 | Phase 3A Resolution | Live LM Studio Status |
|---|---|---|---|---|
| **Case A** | "Schedule to play cricket today at 9 pm" | Required target ID or emitted `"none"`, conflict between date & start time | Model emits clean `create_activity`, `schedule_type="exact_time"`, `scheduled_start="2026-11-24T21:00:00+05:30"`, `target_activity_id=None`. Date/time reconciled. | **PASS** (status=VALID, ~1.9s) |
| **Case B** | "Schedule to play cricket at 9 pm" -> Reply "Today" | Clarification reply lost original activity title and time; model asked for internal IDs | Draft preserves title and 21:00 time; answer `"Today"` completes the date; produces valid create proposal without asking for IDs. | **PASS** (status=VALID, ~2.4s) |
| **Case C** | Reply "Yes, new" to new vs existing question | "Yes, new" failed evidence validation because cricket details were absent from single-turn reply | Evidence corpus expanded across `original_request_text` and `recent_turns`; resolves cleanly to `create_activity` with all draft details intact. | **PASS** (status=VALID, ~2.0s) |
| **Case D** | "Would play cricket today at 9 pm" | Tentative phrasing forced firm proposal or failed parse | Sanitizer identifies tentative wording; triggers `clarify` to confirm commitment before creating proposal. | **PASS** (status=VALID, ~0.95s) |
| **Case E** | Missing title / schedule (e.g. "Schedule at 5pm") | Model used generic fallback "Activity", creating misleading proposals | `GenericFallbackTitleValidator` strictly rejects generic titles; model returns targeted clarification or no_action. | **PASS** (status=VALID) |

---

## 5. Verification Results

### 5.1 Real LM Studio Live Model Evaluation (`eval_phase3a2_lmstudio.py`)
Model: `qwen/qwen3-4b-2507` at `http://127.0.0.1:1234/v1`
- **Case 1 (Complete create cricket today 9pm)**: `VALID` (propose `create_activity`, `exact_time`, 21:00)
- **Case 2 (Missing-date cricket request)**: `VALID` (propose `create_activity` with start derived)
- **Case 3 ('Today' multi-turn reply with accumulated draft)**: `VALID` (propose `create_activity`, title="Play cricket", start="2026-11-24T21:00:00+05:30")
- **Case 4 ('Yes, new' multi-turn reply)**: `VALID` (propose `create_activity`, title="Play cricket", start="2026-11-24T21:00:00+05:30")
- **Case 5 (Tentative 'Would play cricket today at 9 pm')**: `VALID` (clarify intent without forcing proposal)
- **Case 6 (Negation 'Do not cancel my walk')**: `VALID` (`no_action`, message="I won't make any changes to your schedule.")
- **Case 7 (Known activity edit 'Move my walk tomorrow to 8 am')**: `VALID` (propose `update_activity`, target ID matched)
- **Case 8 (Read-only query 'What activities do I have today?')**: `VALID` (`query`, message="Here are your scheduled activities for today.")
- **Case 9 (Unsupported constraint 'Play cricket every Tuesday at 9 pm')**: `VALID` (propose `create_activity` with recurrence captured)

### 5.2 Deterministic Test Suite
```bash
backend/.venv/bin/pytest backend/tests/ -v
# Result: 120 passed in 15.82s
```
- `backend/tests/test_phase3a1_contracts.py`: **8/8 PASSED**
- `backend/tests/test_phase3a2_clarification_loop.py`: **5/5 PASSED**
- `backend/tests/test_ai_interpretation.py`: **17/17 PASSED**
- `backend/tests/test_assistant_api.py`: **9/9 PASSED**
- `backend/tests/test_workflow_persistence.py`: **6/6 PASSED**
- `backend/tests/test_proposal_apply.py`: **11/11 PASSED**
- `backend/tests/test_typed_loop_end_to_end.py`: **8/8 PASSED**
- Full backend suite (auth, households, activities, members, privacy): **56/56 PASSED**

### 5.3 Frontend Build Verification
```bash
npm run build
# Result: 0 TypeScript errors, clean production bundle
```

---

## 6. Key Files Modified / Added

- `backend/app/ai/schemas.py`: Operation contracts (`CreateActivityPayload`, `UpdateActivityPayload`, `QueryPayload`, `NoActionPayload`, `ClarificationPayload`, `AssistantInterpretationPayload`, `InterpretationContextEnvelope`, `ScheduleTypeEnum`, `UnresolvedConstraint`).
- `backend/app/ai/prompt.py`: Updated system prompt to `2026-11-24.v2` and expanded `LMSTUDIO_RESPONSE_SCHEMA` with hybrid fields and strict negative rules.
- `backend/app/ai/service.py`: Context envelope building, multi-turn evidence validation, schedule conflict normalization, and fallback sanitization.
- `backend/app/ai/workflow_service.py` & `backend/app/ai/router.py`: Hybrid response persistence, draft accumulation, and clarification reply workflow handling.
- `frontend/src/api/assistant.ts` & `frontend/src/features/planner/TypedAssistantSection.tsx`: UI rendering of `assistant_message`, duration, constraints, and clean user-friendly error formatting.
- `backend/tests/test_phase3a1_contracts.py` & `backend/tests/test_phase3a2_clarification_loop.py`: Unit and regression test suites.
- `backend/tests/eval_phase3a2_lmstudio.py`: Live LM Studio evaluation harness.

---

## 7. Limitations & Readiness for Phase 3B

- **Scope Boundary Maintained**: Multi-turn context is strictly scoped to the active clarification workflow. Cross-session long-term memory, conversation branching, and multi-topic management belong to Phase 3B.
- **Provider Status**: Direct HTTP client to local LM Studio works reliably with average latency between ~0.3s (query/no-action) and ~2.4s (multi-turn proposal).
- **Readiness**: Phase 3A is complete, thoroughly tested, and ready for Phase 3B.
