"""
Focused tests for Phase 6A.1: Conversation-session contracts and saving policy.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai.action_policy import (
    ConversationActionDecision,
    evaluate_conversation_action_policy,
)
from app.ai.models import (
    AssistantProposal,
    AssistantProposalState,
    AssistantWorkflow,
    AssistantWorkflowState,
    ConversationState,
)
from app.ai.schemas import (
    AssistantClarifyResponse,
    AssistantErrorResponse,
    AssistantNoActionResponse,
    AssistantProposeResponse,
    AssistantQueryResponse,
    CreateActivityPreview,
)
from app.modules.planner.schemas import SubjectTypeEnum, SupportedOperationEnum


def _register_and_create_household(
    client: TestClient, email: str, household_name: str = "Test Home"
) -> tuple[dict[str, str], str]:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "display_name": "Tester"},
    )
    assert res.status_code in (200, 201)
    csrf = client.cookies.get("bw_csrf")
    headers = {"X-CSRF-Token": csrf} if csrf else {}

    hh_res = client.post(
        "/api/v1/households",
        json={"name": household_name, "timezone": "UTC"},
        headers=headers,
    )
    assert hh_res.status_code in (200, 201)
    hh_data = hh_res.json()
    hh_id = hh_data.get("id") or hh_data["household"]["id"]
    return headers, hh_id


def test_session_lifecycle_defaults_policy_update_and_idempotent_end(
    client: TestClient,
) -> None:
    headers, hh_id = _register_and_create_household(client, "session_owner@example.com")

    # 1. Start session -> defaults to ask_before_saving=False, status=active, revision=1
    start_res = client.post(
        f"/api/v1/households/{hh_id}/assistant/conversations/sessions",
        json={"timezone": "America/New_York", "resume_existing": True},
        headers=headers,
    )
    assert start_res.status_code == 200
    data = start_res.json()
    conv_id = data["conversation_id"]
    assert data["status"] == ConversationState.ACTIVE.value
    assert data["ask_before_saving"] is False
    assert data["revision"] == 1
    assert data["ended_at"] is None

    # 2. Retry / resume returns the same active session without creating duplicates
    resume_res = client.post(
        f"/api/v1/households/{hh_id}/assistant/conversations/sessions",
        json={"timezone": "America/New_York", "resume_existing": True},
        headers=headers,
    )
    assert resume_res.status_code == 200
    assert resume_res.json()["conversation_id"] == conv_id

    # 3. Update policy to ON with matching revision
    patch_res = client.patch(
        f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/policy",
        json={"ask_before_saving": True, "expected_revision": 1},
        headers=headers,
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["ask_before_saving"] is True
    assert patch_res.json()["revision"] == 2

    # 4. Stale revision is rejected with 409
    stale_res = client.patch(
        f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/policy",
        json={"ask_before_saving": False, "expected_revision": 1},
        headers=headers,
    )
    assert stale_res.status_code == 409

    # 5. GET reflects stored preference
    get_res = client.get(
        f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}"
    )
    assert get_res.status_code == 200
    assert get_res.json()["ask_before_saving"] is True
    assert get_res.json()["revision"] == 2

    # 6. End session idempotently
    end_res = client.post(
        f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/end",
        json={"expected_revision": 2},
        headers=headers,
    )
    assert end_res.status_code == 200
    assert end_res.json()["status"] == ConversationState.ENDED.value
    assert end_res.json()["ended_at"] is not None
    ended_rev = end_res.json()["revision"]

    end_again = client.post(
        f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/end",
        headers=headers,
    )
    assert end_again.status_code == 200
    assert end_again.json()["status"] == ConversationState.ENDED.value
    assert end_again.json()["revision"] == ended_rev

    # 7. Policy update on ended session is rejected
    ended_patch = client.patch(
        f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/policy",
        json={"ask_before_saving": False, "expected_revision": ended_rev},
        headers=headers,
    )
    assert ended_patch.status_code == 409


def test_session_foreign_actor_and_household_isolation(client: TestClient) -> None:
    headers_a, hh_a = _register_and_create_household(client, "actor_a@example.com", "Home A")
    start_res = client.post(
        f"/api/v1/households/{hh_a}/assistant/conversations/sessions",
        json={},
        headers=headers_a,
    )
    assert start_res.status_code == 200
    conv_a = start_res.json()["conversation_id"]

    # Foreign actor B in their own household B cannot read or mutate conv_a
    headers_b, hh_b = _register_and_create_household(client, "actor_b@example.com", "Home B")
    assert (
        client.get(
            f"/api/v1/households/{hh_b}/assistant/conversations/sessions/{conv_a}"
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/households/{hh_a}/assistant/conversations/sessions/{conv_a}"
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/v1/households/{hh_b}/assistant/conversations/sessions/{conv_a}/policy",
            json={"ask_before_saving": True, "expected_revision": 1},
            headers=headers_b,
        ).status_code
        == 404
    )


def test_toggle_change_does_not_apply_or_discard_pending_proposal(
    client: TestClient, db_session: Session
) -> None:
    headers, hh_id = _register_and_create_household(client, "toggle_prop@example.com")
    start_res = client.post(
        f"/api/v1/households/{hh_id}/assistant/conversations/sessions",
        json={},
        headers=headers,
    )
    conv_id = start_res.json()["conversation_id"]
    actor_id = uuid.UUID(start_res.json()["actor_user_id"])
    hh_uuid = uuid.UUID(hh_id)

    # Create a pending workflow + proposal directly in DB
    now = datetime.now(UTC)
    wf = AssistantWorkflow(
        household_id=hh_uuid,
        actor_user_id=actor_id,
        status=AssistantWorkflowState.PENDING_PROPOSAL.value,
        revision=1,
        initial_text="Add dentist tomorrow",
        timezone="UTC",
        reference_timestamp=now,
        expires_at=now + timedelta(minutes=10),
    )
    db_session.add(wf)
    db_session.flush()
    prop = AssistantProposal(
        workflow_id=wf.id,
        household_id=hh_uuid,
        actor_user_id=actor_id,
        status=AssistantProposalState.PENDING.value,
        operation=SupportedOperationEnum.CREATE_ACTIVITY.value,
        proposed_changes={"title": "Dentist"},
        expires_at=now + timedelta(minutes=10),
    )
    db_session.add(prop)
    db_session.commit()

    # Turn ask_before_saving ON then OFF
    r1 = client.patch(
        f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/policy",
        json={"ask_before_saving": True, "expected_revision": 1},
        headers=headers,
    )
    assert r1.status_code == 200
    r2 = client.patch(
        f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/policy",
        json={"ask_before_saving": False, "expected_revision": 2},
        headers=headers,
    )
    assert r2.status_code == 200

    # Proposal must still be pending and unapplied
    db_session.expire_all()
    refreshed_prop = db_session.get(AssistantProposal, prop.id)
    assert refreshed_prop is not None
    assert refreshed_prop.status == AssistantProposalState.PENDING.value
    assert refreshed_prop.applied_activity_id is None


@pytest.mark.parametrize(
    ("ask_before_saving", "expected_decision", "expected_confirm", "expected_auto"),
    [
        (False, ConversationActionDecision.ELIGIBLE_FOR_AUTO_APPLY, False, True),
        (True, ConversationActionDecision.AWAIT_CONFIRMATION, True, False),
    ],
)
def test_action_policy_proposal_distinction(
    ask_before_saving: bool,
    expected_decision: ConversationActionDecision,
    expected_confirm: bool,
    expected_auto: bool,
) -> None:
    now = datetime.now(UTC)
    outcome = AssistantProposeResponse(
        workflow_id=uuid.uuid4(),
        workflow_revision=1,
        proposal_id=uuid.uuid4(),
        household_id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
        operation=CreateActivityPreview(
            title="Dentist",
            subject_type=SubjectTypeEnum.ADULT,
        ),
        expires_at=now + timedelta(minutes=10),
    )
    res = evaluate_conversation_action_policy(
        outcome=outcome,
        conversation_status=ConversationState.ACTIVE.value,
        ask_before_saving=ask_before_saving,
        policy_revision=2,
    )
    assert res.decision == expected_decision
    assert res.requires_confirmation is expected_confirm
    assert res.auto_apply_eligible is expected_auto
    assert res.proposal_id == outcome.proposal_id


def test_action_policy_non_mutation_and_conflict_outcomes() -> None:
    query_out = AssistantQueryResponse(
        matching_activities=[], total_matches=0, is_truncated=False
    )
    assert (
        evaluate_conversation_action_policy(
            outcome=query_out,
            conversation_status=ConversationState.ACTIVE.value,
            ask_before_saving=False,
            policy_revision=1,
        ).decision
        == ConversationActionDecision.ANSWER_WITHOUT_MUTATION
    )

    clarify_out = AssistantClarifyResponse(question="Which day?")
    assert (
        evaluate_conversation_action_policy(
            outcome=clarify_out,
            conversation_status=ConversationState.ACTIVE.value,
            ask_before_saving=False,
            policy_revision=1,
        ).decision
        == ConversationActionDecision.ASK_FOR_CLARIFICATION
    )

    no_action_out = AssistantNoActionResponse(reason="User negated the request.")
    assert (
        evaluate_conversation_action_policy(
            outcome=no_action_out,
            conversation_status=ConversationState.ACTIVE.value,
            ask_before_saving=False,
            policy_revision=1,
        ).decision
        == ConversationActionDecision.NO_ACTION
    )

    error_out = AssistantErrorResponse(error_code="unsupported", message="Unsupported")
    assert (
        evaluate_conversation_action_policy(
            outcome=error_out,
            conversation_status=ConversationState.ACTIVE.value,
            ask_before_saving=False,
            policy_revision=1,
        ).decision
        == ConversationActionDecision.REJECTED_OR_CONFLICT
    )

    # Policy revision mismatch must reject/require reconciliation
    assert (
        evaluate_conversation_action_policy(
            outcome=query_out,
            conversation_status=ConversationState.ACTIVE.value,
            ask_before_saving=False,
            policy_revision=2,
            expected_policy_revision=1,
        ).decision
        == ConversationActionDecision.REJECTED_OR_CONFLICT
    )
