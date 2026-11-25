# Voice Phase 6A.2 Handoff: Finalized Conversational Turns, Automatic Saving, and Factual Responses

## 1. Routes & Request/Response Examples
- `POST /api/v1/households/{household_id}/assistant/conversations/sessions/{conversation_id}/turns` (CSRF-protected)
  - Request (`ConversationTurnRequestPayload`):
    ```json
    {
      "text": "Add morning walk tomorrow at 7 AM",
      "turn_id": "turn-001",
      "expected_revision": 1,
      "timezone": "America/New_York"
    }
    ```
  - Response (`ConversationTurnResponse`, `result_kind: "applied"` when `ask_before_saving=false`):
    ```json
    {
      "result_kind": "applied",
      "conversation_id": "...",
      "turn_id": "turn-001",
      "revision": 1,
      "ask_before_saving": false,
      "display_text": "Activity 'Morning walk' created.",
      "speakable_text": "Activity Morning walk created.",
      "workflow_id": "...",
      "workflow_revision": 1,
      "proposal_id": "...",
      "applied_activity_id": "...",
      "apply_result": { "...": "..." }
    }
    ```

## 2. Reused Services & Changed Files
- Reused `interpret_user_request`, `reply_to_clarification`, `WorkflowService.apply_proposal`, `WorkflowService.reject_proposal`, `ConversationService`, `evaluate_conversation_action_policy`, and `SpeechFormatter`.
- Files changed/added:
  - `backend/app/ai/schemas.py`: Added `ConversationTurnRequestPayload` and `ConversationTurnResponse`.
  - `backend/app/ai/turn_orchestrator.py`: Added `execute_finalized_turn`.
  - `backend/app/ai/router.py`: Added `POST /conversations/sessions/{conversation_id}/turns`.
  - `backend/tests/test_phase6a2_finalized_turns.py`: Focused tests for auto-apply, idempotent retry, confirmation mode, queries/no-action, and ended-session conflicts.

## 3. Automatic vs Confirmation Behavior
- `ask_before_saving = false` (default): Validated proposals (`ELIGIBLE_FOR_AUTO_APPLY`) immediately invoke `WorkflowService.apply_proposal` after re-reading session state and return `result_kind = "applied"`.
- `ask_before_saving = true`: Validated proposals (`AWAIT_CONFIRMATION`) return `result_kind = "awaiting_confirmation"` with `proposal_id` and `workflow_revision`; no mutation occurs until explicit confirmation.

## 4. Clarification, Correction, Rejection, and Topic-Change Routing
- Active `PENDING_PROPOSAL`:
  - Confirmation phrases (`"Yes, save that."`, `"confirm"`, etc.) call `WorkflowService.apply_proposal` on the exact pending proposal.
  - Rejection phrases (`"No, discard that."`, `"cancel that"`, etc.) call `WorkflowService.reject_proposal`.
  - Other utterances (corrections like `"Actually, make it eight."` or topic changes) route to `interpret_user_request`, which supersedes the old workflow when a new proposal/clarification is produced.
- Active `PENDING_CLARIFICATION`: Routes to `reply_to_clarification` against the active `workflow_id` and `workflow.revision`.
- Queries, tentative remarks, and negations route to `query_result` or `no_action` without mutating activities.

## 5. Turn Idempotency & Concurrency
- `turn_id` is stored on the user `ConversationTurn.turn_metadata["client_turn_id"]` along with `completed_response`.
- Retrying with the same `turn_id` and `text` returns the recorded `ConversationTurnResponse` without calling the model or applying a second mutation.
- Reusing `turn_id` with different `text` returns `409 Conflict`.
- `expected_revision` is checked before inference and re-checked via `evaluate_conversation_action_policy` after inference before any mutation.

## 6. Response Grounding & Commit Boundaries
- `display_text` and `speakable_text` are generated from `SpeechFormatter.format_apply_outcome`, `SpeechFormatter.format_reject_outcome`, or sanitized `SpeechMetadata.text`—never claiming `"saved"` before a database commit.

## 7. Verification
Command run:
```bash
cd backend && .venv/bin/pytest tests/test_phase6a2_finalized_turns.py tests/test_phase6a1_conversation_sessions.py -q
```
Observed result: `9 passed, 1 warning in 1.76s` (with mocked `interpret_user_request` / `InterpretationService`). Live LM Studio smoke verification was not run in this sandboxed pass.

## 8. Manual Text-Only Walkthrough (API)
1. **Start session (default `ask_before_saving=false`)**: `POST /api/v1/households/{hh}/assistant/conversations/sessions` with `{"timezone": "UTC"}`.
2. **Create task automatically**: `POST .../sessions/{conv}/turns` with `{"text": "Add a walk tomorrow at 7 AM", "turn_id": "t1", "expected_revision": 1}` → `result_kind: "applied"`.
3. **Correct its time**: `POST .../sessions/{conv}/turns` with `{"text": "Actually, make it 8 AM", "turn_id": "t2", "expected_revision": 1}` → updates/applies.
4. **Query it**: `POST .../sessions/{conv}/turns` with `{"text": "Which tasks do I have tomorrow?", "turn_id": "t3", "expected_revision": 1}` → `result_kind: "query_result"`.
5. **Enable confirmation**: `PATCH .../sessions/{conv}/policy` with `{"ask_before_saving": true, "expected_revision": 1}` → `revision: 2`.
6. **Propose, revise, then confirm**:
   - `POST .../turns` (`expected_revision: 2`) → `result_kind: "awaiting_confirmation"`.
   - `POST .../turns` with `"Make it 9 AM"` → `result_kind: "awaiting_confirmation"` (new proposal).
   - `POST .../turns` with `"Yes, save that."` → `result_kind: "applied"`.
7. **Retry completed turn**: Repeat `turn_id: "t1"` with same text → returns recorded `"applied"` response without creating a duplicate activity.

## 9. Readiness for Phase 6B
- Backend finalized-turn execution, automatic saving, confirmation routing, and grounded text/speech responses are ready for Phase 6B (frontend voice-loop integration).
