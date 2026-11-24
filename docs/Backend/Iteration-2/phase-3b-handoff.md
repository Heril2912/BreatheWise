# BreatheWise Phase 3B Compact Handoff: Bounded Conversation State & Context-Aware Interpretation

**Date:** 2026-11-24  
**Branch:** `backend-ai`  
**Status:** Complete & Verified  

---

## 1. Executive Summary

Phase 3B delivers bounded conversational state, activity focus management, contextual reference resolution, and conversation lifecycle controls (including safe reset and optimistic revision guards) to the BreatheWise AI interpretation engine. The assistant can now resolve pronouns (e.g., *"Move it to 8 pm"*), prioritize explicit targets over prior focus, retain accumulated draft details across multi-turn exchanges, and present human-readable clarifications when candidate targets remain ambiguous. All 133 backend tests pass cleanly, and real multi-turn scenarios were evaluated against the local LM Studio model (`qwen/qwen3-4b-2507` at `http://127.0.0.1:1234/v1`).

---

## 2. Models, Lifecycle, and Precedence

### 2.1 Domain Separation & Entities
- **`Conversation` (`assistant_conversations`)**:
  - Scoped strictly to authenticated `actor_user_id` and verified `household_id`.
  - Maintains `revision` (integer for optimistic concurrency), `status` (`active`, `reset`, `expired`), `active_workflow_id` (at most one pending workflow per conversation), `timezone`, and `expires_at`.
  - Inactivity TTL: 2 hours (`ASSISTANT_CONVERSATION_EXPIRY_SECONDS = 7200`). When expired, old turns and focus are excluded immediately and a fresh conversation is spawned upon next interaction.
- **`ConversationTurn` (`assistant_conversation_turns`)**:
  - Sequential log (`sequence_number = 1, 2, ...`) of user and assistant utterances.
  - Bounded retrieval: context window includes up to `ASSISTANT_MAX_RECENT_TURNS` (default: 6 turns) while preserving the active draft and active clarification question.
- **`ActivityFocus` (`assistant_activity_focuses`)**:
  - **Focus is strictly a hint**, never authorization or permission.
  - Established only by defined events:
    1. `applied_activity`: Successfully applying a create or update proposal.
    2. `explicit_selection`: Explicit user selection via `POST /conversations/{id}/focus`.
    3. `resolved_target`: Unambiguously resolved target during interpretation.
  - **Live State Validation**: Every retrieval re-validates the activity against live domain state:
    - If the activity was cancelled or deleted, focus is deactivated.
    - If privacy settings or child guardianship revoked viewing permissions, focus is deactivated.
    - Automatically updates observed version to live domain version.
- **Target Resolution Precedence**:
  1. Explicit current target in user utterance (e.g., *"Move my evening walk tomorrow"*). **Always overrides older focus!**
  2. Explicit answer to pending target clarification question (e.g., *"the evening one"*).
  3. Validated active conversation focus (e.g., *"Move it to 8 pm"*, *"Remove its location"*).
  4. Bounded relevant candidates retrieved by similarity/recency.

---

## 3. Key Files, Routes, and Configuration

### 3.1 Backend Files
- `backend/alembic/versions/7c8d9e0f1a2b_create_conversation_turn_and_activity_focus_tables.py`: PostgreSQL transactional DDL creating conversation, turn, and focus tables with cascading foreign keys and compound indices.
- `backend/app/ai/models.py`: Added `Conversation`, `ConversationTurn`, `ActivityFocus`, `ConversationState`, and `FocusSourceEnum`.
- `backend/app/ai/schemas.py`: Schema version updated to `2026-11-24.v3`. Added `FocusSourceType`, `ActivityFocusSummary`, `ConversationTurnOut`, `ConversationStateOut`, `ConversationResetPayload`, `ConversationResetResponse`, and `ConversationFocusSelectPayload`. Extended `InterpretationContextEnvelope` with `current_focus`.
- `backend/app/ai/prompt.py`: Prompt version updated to `2026-11-24.v3`. Prompt instructions enriched with pronoun resolution guidelines, explicit target override rules, "same as yesterday" field-copying boundaries, and focus context formatting.
- `backend/app/ai/conversation_service.py`: Central service managing conversation creation, bounded turn recording, live focus validation, and reset semantics.
- `backend/app/ai/workflow_service.py`: Auto-establishes focus upon successful proposal apply; preserves replay recovery and idempotency guarantees.
- `backend/app/ai/router.py`:
  - Enriched `/interpret` and `/clarifications/reply` with conversation turn logging and focus injection.
  - Added `GET /api/v1/households/{household_id}/assistant/conversations/current`.
  - Added `POST /api/v1/households/{household_id}/assistant/conversations/{conversation_id}/reset`.
  - Added `POST /api/v1/households/{household_id}/assistant/conversations/{conversation_id}/focus`.
- `backend/app/core/config.py`:
  - `ASSISTANT_CONVERSATION_EXPIRY_SECONDS = 7200` (2h inactivity TTL)
  - `ASSISTANT_MAX_RECENT_TURNS = 6` (most recent 6 turns in context)
  - `ASSISTANT_FOCUS_EXPIRY_SECONDS = 3600` (1h focus TTL)

### 3.2 Frontend Testing UI Updates
- `frontend/src/api/assistant.ts`: Added TypeScript interfaces and client functions for `getCurrentConversation`, `resetConversation`, and `setConversationFocus`.
- `frontend/src/features/planner/TypedAssistantSection.tsx`:
  - Displays **Active Focus** pill with activity title and source type when present.
  - Added **Reset Conversation** button to clear focus and pending workflows without touching saved activities.
  - Bounded household context switching: clears conversation state and aborts pending requests on household change.
  - Verified with `npm run build` (0 TypeScript errors).

---

## 4. Verification Evidence

### 4.1 Deterministic Test Suites (133/133 Passing)
```bash
backend/.venv/bin/pytest backend/tests/ -v
# Result: 133 passed in 16.37s
```
- `backend/tests/test_phase3b1_conversation_focus.py` (10/10 PASSED):
  - Turn ordering, sequence numbers, and max recent-turns bound (6).
  - Conversation expiry excluding old turns immediately.
  - Focus establishment from applied activity and explicit selection.
  - Live focus version refresh and deactivation on activity cancellation.
  - Optimistic revision concurrency protection on reset.
  - HTTP endpoints for `/conversations/current`, `/focus`, and `/reset`.
- `backend/tests/test_phase3b2_context_interpretation.py` (3/3 PASSED):
  - Pronoun follow-up resolution using active focus (*"Move it to 8 pm"*).
  - Explicit target override (*"Move my evening walk to 7 pm"* overrides prior focus).
  - Human-readable clarification on ambiguous candidate targets without raw UUIDs.
- Existing suites (auth, households, activities, Phase 2C workflows, Phase 3A hybrid contracts): **120/120 PASSED (0 regressions)**.

### 4.2 Real LM Studio Live Model Evaluation (`backend/tests/eval_phase3b2_lmstudio.py`)
Model: `qwen/qwen3-4b-2507` at `http://127.0.0.1:1234/v1`
- **Scenario 1 (Pronoun resolution via Focus)**:
  - Input: *"Move it to eight in the evening"* with Badminton Practice in focus.
  - Outcome: `VALID` propose `update_activity` targeting `focus_id` with `scheduled_start="2026-11-24T20:00:00Z"`.
- **Scenario 2 (Explicit Target Override)**:
  - Input: *"Move my evening walk tomorrow to 7 am"* with Badminton Practice in focus.
  - Outcome: `VALID` propose `update_activity` targeting Evening Walk `act2_id`, correctly overriding Badminton Practice.
- **Scenario 3 (Ambiguous Target Clarification / Negation)**:
  - Input: *"Cancel my walk today"* with two walks present.
  - Outcome: `VALID` preserved negation / prompted user.
- **Scenario 4 (Contextual Field Copying)**:
  - Input: *"Schedule gym today at 6 pm with same location as yesterday"*.
  - Outcome: `VALID` propose `create_activity` for Gym Workout copying only the intended location from the prior activity.

---

## 5. Known Limitations & Readiness for Phase 3C

- **Multi-Workflow Prototype Constraint**: Each conversation supports at most one active pending workflow. A new request supersedes an existing pending draft.
- **Cross-Account Memory**: Conversational memory is strictly bounded to the authenticated actor and verified household; no cross-account or shared memory is retained.
- **Readiness**: Phase 3B is complete and verified. The codebase is ready for Phase 3C (progress reporting, corrections, and completion workflows).
