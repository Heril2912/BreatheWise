# Voice Phase 6A.1 Handoff: Conversation-Session Contracts and Saving Policy

## 1. Files Changed
- `backend/app/ai/models.py`: Added `ConversationState.ENDED = "ended"` and `ask_before_saving` (`bool`, default `False`) + `ended_at` (`datetime | None`) on `Conversation`.
- `backend/alembic/versions/9e0f1a2b3c4d_add_conversation_session_policy_and_ended_at.py`: Additive Alembic migration adding `ask_before_saving` (server default `false`) and `ended_at` to `assistant_conversations`.
- `backend/app/ai/schemas.py`: Added `ask_before_saving` and `ended_at` to `ConversationStateOut`, plus `ConversationSessionStartPayload`, `ConversationSessionPolicyUpdatePayload`, `ConversationSessionEndPayload`, `ConversationSessionOut`, and `PendingConfirmationBinding`.
- `backend/app/ai/conversation_service.py`: Added `to_session_out`, `start_or_resume_session`, `get_session`, `update_session_policy`, and `end_session`.
- `backend/app/ai/action_policy.py`: Added `ConversationActionDecision`, `ActionPolicyResult`, and `evaluate_conversation_action_policy`.
- `backend/app/ai/router.py`: Added session lifecycle and policy routes under `/api/v1/households/{household_id}/assistant/conversations/sessions`.
- `backend/tests/test_phase6a1_conversation_sessions.py`: Focused tests for session lifecycle, isolation, pending-proposal invariance, and deterministic action policy.

## 2. Reused Infrastructure
- Reused `Conversation` (`assistant_conversations`), `ConversationTurn`, `ActivityFocus`, `AssistantWorkflow`, and `AssistantProposal` rather than creating a parallel session or proposal store.
- Reused `settings.ASSISTANT_CONVERSATION_EXPIRY_SECONDS`, `ActivityService.verify_active_membership`, `get_current_user_and_session`, `verify_csrf`, and optimistic `revision` concurrency.

## 3. Session Routes & Examples
All routes are scoped under `/api/v1/households/{household_id}/assistant`:

- `POST /conversations/sessions` (CSRF-protected)
  - Request: `{"timezone": "America/New_York", "resume_existing": true}`
  - Response (`ConversationSessionOut`):
    ```json
    {
      "conversation_id": "...",
      "household_id": "...",
      "actor_user_id": "...",
      "status": "active",
      "revision": 1,
      "ask_before_saving": false,
      "timezone": "America/New_York",
      "active_workflow_id": null,
      "last_interaction_at": "...",
      "expires_at": "...",
      "ended_at": null,
      "created_at": "...",
      "updated_at": "..."
    }
    ```
- `GET /conversations/sessions/{conversation_id}`: Returns `ConversationSessionOut` (marks `expired` if `expires_at <= now`).
- `PATCH /conversations/sessions/{conversation_id}/policy` (CSRF-protected)
  - Request: `{"ask_before_saving": true, "expected_revision": 1}`
  - Rejects `ended`, `reset`, or `expired` sessions with `409 Conflict`.
  - Rejects stale `expected_revision` with `409 Conflict`.
- `POST /conversations/sessions/{conversation_id}/end` (CSRF-protected)
  - Request (optional): `{"expected_revision": 2}`
  - Idempotently transitions to `status: "ended"` with `ended_at` set. Does not delete saved activities or roll back committed changes.

## 4. Default Preference & Lifecycle Behavior
- Newly started sessions default to `ask_before_saving = false`.
- Resuming an active session (`resume_existing = true`) returns the existing active session with its stored `ask_before_saving` value, avoiding duplicate active sessions on retries.
- Starting with `resume_existing = false` ends any prior active session for `(actor_user_id, household_id)` and creates a fresh active session with `ask_before_saving = false`.

## 5. Deterministic Action Policy Table
`evaluate_conversation_action_policy` maps `(outcome, conversation_status, ask_before_saving, policy_revision, expected_policy_revision)` to `ActionPolicyResult`:

| Condition / Outcome | `decision` | `requires_confirmation` | `auto_apply_eligible` |
|---|---|---|---|
| `conversation_status != "active"` | `rejected_or_conflict` | `false` | `false` |
| `expected_policy_revision != policy_revision` | `rejected_or_conflict` | `false` | `false` |
| `query_result` | `answer_without_mutation` | `false` | `false` |
| `clarify` | `ask_for_clarification` | `false` | `false` |
| `no_action` | `no_action` | `false` | `false` |
| `error` | `rejected_or_conflict` | `false` | `false` |
| `proposal_preview` + `ask_before_saving=true` | `await_confirmation` | `true` | `false` |
| `proposal_preview` + `ask_before_saving=false` | `eligible_for_auto_apply` | `false` | `true` |

> **Important:** `eligible_for_auto_apply` is a policy decision only. It does **not** apply the proposal or imply a successful save. Execution in 6A.2 must still invoke the existing apply service and revalidate permissions, expiry, record versions, and domain constraints at execution time.

## 6. Mode-Change & Pending-Proposal Semantics
- Changing `ask_before_saving` does **not** apply or discard any pending proposal.
- Turning `ask_before_saving` OFF while a proposal awaits confirmation does **not** silently save that proposal.
- Turning `ask_before_saving` ON is honored by later execution.
- A proposal awaiting confirmation is bound to its exact `proposal_id`, `workflow_id`, `workflow_revision`, and `policy_revision` (`PendingConfirmationBinding`).
- A conversational edit supersedes the previous proposal; old confirmation cannot approve the replacement.
- Committed activities remain committed regardless of later preference changes or session end.
- A policy revision mismatch (`expected_policy_revision != policy_revision`) returns `rejected_or_conflict` and requires reconciliation.

## 7. Verification
Command run:
```bash
cd backend && .venv/bin/pytest tests/test_phase6a1_conversation_sessions.py tests/test_phase3b1_conversation_focus.py -q
```
Observed result: `16 passed, 1 warning in 1.31s`.

## 8. Remaining Work for Phase 6A.2
- Implement the 6A.2 conversational turn orchestrator that executes finalized turns through interpretation, clarification, `evaluate_conversation_action_policy`, automatic proposal application (when `eligible_for_auto_apply`), conversational confirmation routing (`yes`/`no`/edit), and factual response generation.
