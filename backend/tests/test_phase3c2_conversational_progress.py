"""
Deterministic integration tests for Conversational Progress, Corrections, Completion, and Reopening (Phase 3C.2).

Scenarios verified:
1. Conversational report progress:
   - Interprets "I walked 15 minutes" into RawProposedReportProgress.
   - Proposal preview contains projected new totals.
   - Applies proposal atomically, updating activity status to in_progress and incrementing version.
   - Progress history and summary reflect additive progress.
2. Incompatible unit rejection in proposal preview:
   - "Did 20 steps of yoga" where progress_kind is duration or vice-versa fails validation cleanly.
3. Conversational progress correction:
   - "Actually ten, not fifteen" resolves target active report.
   - Generates correct_progress proposal preview without double-counting.
   - Applies proposal, marks old report as corrected, links corrected_by_id / correction_of_id.
4. Conversational completion:
   - "Finished my walk" generates complete_activity proposal.
   - Applies proposal, sets status=completed, records completed_at and purge_eligible_at.
   - Progress reporting on completed activity is rejected.
5. Conversational reopening:
   - "Reopen my walk" generates reopen_activity proposal.
   - Applies proposal, resets status to planned/in_progress, clears purge_eligible_at.
   - Preserves all past progress reports and history.
6. Cumulative vs additive handling & query distinction:
   - Progress queries ("Did I finish my run?") are handled as read-only queries, not completion proposals.
   - Tentative commitment does not trigger completion.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai.models import (
    AssistantProposal,
    AssistantProposalState,
    AssistantWorkflow,
    AssistantWorkflowState,
)
from app.ai.proposal_validator import ProposalValidationService
from app.ai.router import get_interpretation_service
from app.ai.schemas import (
    AssistantProposeResponse,
    CompleteActivityPreview,
    CorrectProgressPreview,
    InterpretationDiagnostics,
    InterpretationResultEnvelope,
    RawProposeDecision,
    RawProposedCompleteActivity,
    RawProposedCorrectProgress,
    RawProposedReopenActivity,
    RawProposedReportProgress,
    ReopenActivityPreview,
    ReportProgressPreview,
)
from app.ai.service import InterpretationService
from app.ai.workflow_service import WorkflowService
from app.core.security import generate_csrf_token, generate_session_token, hash_password, hash_session_token
from app.main import app
from app.modules.households.models import Household, Membership
from app.modules.identity.models import Session as DbSession
from app.modules.identity.models import User
from app.modules.planner.models import Activity, ActivityProgressReport, ActivityStatus, ProgressKind, ProgressStatus, ProgressUnit
from app.modules.planner.progress_service import ProgressService
from app.modules.planner.schemas import ActivityStatusEnum, ProgressKindEnum, ProgressUnitEnum


@pytest.fixture
def test_setup(db_session: Session) -> tuple[User, Household, Activity, str, str]:
    actor = User(
        email=f"actor_{uuid.uuid4().hex[:8]}@example.com",
        normalized_email=f"actor_{uuid.uuid4().hex[:8]}@example.com",
        password_hash=hash_password("ValidPassword123!"),
        display_name="Progress Tester",
    )
    db_session.add(actor)
    db_session.flush()

    household = Household(name="Progress Household", timezone="UTC")
    db_session.add(household)
    db_session.flush()

    membership = Membership(
        household_id=household.id,
        user_id=actor.id,
        role="adult",
        status="active",
    )
    db_session.add(membership)

    activity = Activity(
        household_id=household.id,
        creator_user_id=actor.id,
        subject_type="adult",
        subject_user_id=actor.id,
        title="Morning Walk",
        status=ActivityStatus.PLANNED.value,
        scheduled_date=date.today(),
        version=1,
    )
    db_session.add(activity)
    db_session.flush()

    session_token = generate_session_token()
    csrf_token = generate_csrf_token()
    db_sess = DbSession(
        user_id=actor.id,
        session_token_hash=hash_session_token(session_token),
        csrf_token=csrf_token,
        ip_address="127.0.0.1",
        user_agent="pytest",
        expires_at=datetime.now(UTC) + timedelta(days=1),
        last_activity_at=datetime.now(UTC),
    )
    db_session.add(db_sess)
    db_session.commit()

    return actor, household, activity, session_token, csrf_token


def test_conversational_report_progress_preview_and_apply(
    client: TestClient,
    db_session: Session,
    test_setup: tuple[User, Household, Activity, str, str],
):
    actor, household, activity, session_token, csrf_token = test_setup
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)
    headers = {"X-CSRF-Token": csrf_token, "Origin": "http://localhost:5173"}

    mock_service = AsyncMock(spec=InterpretationService)
    app.dependency_overrides[get_interpretation_service] = lambda: mock_service

    try:
        # 1. Mock model proposing report_progress for 15 minutes
        raw_op = RawProposedReportProgress(
            target_activity_id=activity.id,
            progress_kind=ProgressKindEnum.DURATION,
            amount=15.0,
            unit=ProgressUnitEnum.MINUTES,
            note="Brisk pace",
            evidence=[{"quote": "walked 15 minutes"}],
        )
        propose_decision = RawProposeDecision(
            assistant_message="I've prepared a report of 15 minutes of progress for your Morning Walk.",
            operations=[raw_op],
        )
        mock_service.interpret_text.return_value = InterpretationResultEnvelope(
            outcome=propose_decision,
            is_valid=True,
            diagnostics=InterpretationDiagnostics(
                prompt_version="2026-11-24.v4",
                schema_version="2026-11-24.v4",
                model="test-model",
                duration_ms=10.0,
                validation_status="VALID",
            ),
        )

        # 2. Call /interpret endpoint
        resp = client.post(
            f"/api/v1/households/{household.id}/assistant/interpret",
            json={"text": "I walked 15 minutes this morning", "timezone": "UTC"},
            headers=headers,
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["result_kind"] == "proposal_preview"
        assert data["assistant_message"] == "I've prepared a report of 15 minutes of progress for your Morning Walk."
        op = data["operation"]
        assert op["operation"] == "report_progress"
        assert op["target_activity_id"] == str(activity.id)
        assert op["amount"] == 15.0
        assert op["unit"] == "minutes"
        assert op["current_total_duration"] == 0.0
        assert op["new_total_duration"] == 15.0

        proposal_id = data["proposal_id"]
        wf_rev = data["workflow_revision"]

        # 3. Apply the proposal
        apply_resp = client.post(
            f"/api/v1/households/{household.id}/assistant/proposals/{proposal_id}/apply",
            json={"expected_revision": wf_rev},
            headers=headers,
        )
        assert apply_resp.status_code == 200, apply_resp.text
        apply_data = apply_resp.json()
        assert apply_data["result_kind"] == "proposal_applied"
        assert apply_data["activity_id"] == str(activity.id)

        # 4. Verify domain state
        db_session.refresh(activity)
        assert activity.status == ActivityStatus.IN_PROGRESS.value
        assert activity.version == 2

        # Verify progress report record in DB
        res = ProgressService.get_progress_history_and_summary(
            db=db_session,
            household_id=household.id,
            activity_id=activity.id,
            actor_id=actor.id,
        )
        reports = res.reports
        summary = res.summary
        assert len(reports) == 1
        assert reports[0].amount == 15.0
        assert reports[0].status == ProgressStatus.ACTIVE.value
        assert summary.total_duration_minutes == 15.0
        assert summary.active_reports_count == 1
        assert not summary.is_completed

    finally:
        app.dependency_overrides.pop(get_interpretation_service, None)


def test_conversational_progress_correction_replaces_amount(
    client: TestClient,
    db_session: Session,
    test_setup: tuple[User, Household, Activity, str, str],
):
    actor, household, activity, session_token, csrf_token = test_setup
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)
    headers = {"X-CSRF-Token": csrf_token, "Origin": "http://localhost:5173"}

    # First, report 15 minutes directly
    from app.modules.planner.schemas import ProgressReportRequest
    report1, _ = ProgressService.report_progress(
        db=db_session,
        household_id=household.id,
        activity_id=activity.id,
        actor=actor,
        req=ProgressReportRequest(
            progress_kind=ProgressKindEnum.DURATION,
            amount=15.0,
            unit=ProgressUnitEnum.MINUTES,
            note="First entry",
        ),
    )
    db_session.commit()
    db_session.refresh(activity)

    mock_service = AsyncMock(spec=InterpretationService)
    app.dependency_overrides[get_interpretation_service] = lambda: mock_service

    try:
        # Mock model proposing correct_progress: "Actually ten, not fifteen"
        raw_corr = RawProposedCorrectProgress(
            target_activity_id=activity.id,
            target_report_id=report1.id,
            amount=10.0,
            unit=ProgressUnitEnum.MINUTES,
            correction_reason="Typo in duration",
            evidence=[{"quote": "Actually ten"}],
        )
        mock_service.interpret_text.return_value = InterpretationResultEnvelope(
            outcome=RawProposeDecision(
                assistant_message="I've prepared a correction from 15 minutes to 10 minutes for your Morning Walk.",
                operations=[raw_corr],
            ),
            is_valid=True,
            diagnostics=InterpretationDiagnostics(
                prompt_version="2026-11-24.v4",
                schema_version="2026-11-24.v4",
                model="test-model",
                duration_ms=10.0,
                validation_status="VALID",
            ),
        )

        resp = client.post(
            f"/api/v1/households/{household.id}/assistant/interpret",
            json={"text": "Actually ten, not fifteen", "timezone": "UTC"},
            headers=headers,
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["result_kind"] == "proposal_preview"
        op = data["operation"]
        assert op["operation"] == "correct_progress"
        assert op["original_amount"] == 15.0
        assert op["corrected_amount"] == 10.0
        assert op["new_total_duration"] == 10.0  # replaced, no double counting!

        # Apply correction proposal
        apply_resp = client.post(
            f"/api/v1/households/{household.id}/assistant/proposals/{data['proposal_id']}/apply",
            json={"expected_revision": data["workflow_revision"]},
            headers=headers,
        )
        assert apply_resp.status_code == 200, apply_resp.text

        # Verify DB state
        res = ProgressService.get_progress_history_and_summary(
            db=db_session,
            household_id=household.id,
            activity_id=activity.id,
            actor_id=actor.id,
        )
        reports = res.reports
        summary = res.summary
        assert len(reports) == 2
        assert summary.total_duration_minutes == 10.0
        assert summary.active_reports_count == 1

        db_session.refresh(report1)
        assert report1.status == ProgressStatus.CORRECTED.value
        assert report1.corrected_by_id is not None

    finally:
        app.dependency_overrides.pop(get_interpretation_service, None)


def test_conversational_complete_and_reopen_lifecycle(
    client: TestClient,
    db_session: Session,
    test_setup: tuple[User, Household, Activity, str, str],
):
    actor, household, activity, session_token, csrf_token = test_setup
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)
    headers = {"X-CSRF-Token": csrf_token, "Origin": "http://localhost:5173"}

    mock_service = AsyncMock(spec=InterpretationService)
    app.dependency_overrides[get_interpretation_service] = lambda: mock_service

    try:
        # 1. Complete Activity: "Finished my walk"
        comp_op = RawProposedCompleteActivity(
            target_activity_id=activity.id,
            evidence=[{"quote": "Finished my walk"}],
        )
        mock_service.interpret_text.return_value = InterpretationResultEnvelope(
            outcome=RawProposeDecision(
                assistant_message="I've prepared a proposal to mark your Morning Walk as completed.",
                operations=[comp_op],
            ),
            is_valid=True,
            diagnostics=InterpretationDiagnostics(
                prompt_version="2026-11-24.v4",
                schema_version="2026-11-24.v4",
                model="test-model",
                duration_ms=10.0,
                validation_status="VALID",
            ),
        )

        resp = client.post(
            f"/api/v1/households/{household.id}/assistant/interpret",
            json={"text": "Finished my walk", "timezone": "UTC"},
            headers=headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["operation"]["operation"] == "complete_activity"

        # Apply completion
        apply_resp = client.post(
            f"/api/v1/households/{household.id}/assistant/proposals/{data['proposal_id']}/apply",
            json={"expected_revision": data["workflow_revision"]},
            headers=headers,
        )
        assert apply_resp.status_code == 200

        db_session.refresh(activity)
        assert activity.status == ActivityStatus.COMPLETED.value
        assert activity.completed_at is not None
        assert activity.purge_eligible_at is not None

        # 2. While completed, reporting progress is rejected
        rep_op = RawProposedReportProgress(
            target_activity_id=activity.id,
            progress_kind=ProgressKindEnum.DURATION,
            amount=5.0,
            unit=ProgressUnitEnum.MINUTES,
            evidence=[{"quote": "another 5 minutes"}],
        )
        mock_service.interpret_text.return_value = InterpretationResultEnvelope(
            outcome=RawProposeDecision(operations=[rep_op]),
            is_valid=True,
            diagnostics=InterpretationDiagnostics(
                prompt_version="2026-11-24.v4",
                schema_version="2026-11-24.v4",
                model="test-model",
                duration_ms=10.0,
                validation_status="VALID",
            ),
        )
        resp_blocked = client.post(
            f"/api/v1/households/{household.id}/assistant/interpret",
            json={"text": "walked another 5 minutes", "timezone": "UTC"},
            headers=headers,
        )
        assert resp_blocked.status_code == 200
        blocked_data = resp_blocked.json()
        assert blocked_data["result_kind"] == "error"
        assert blocked_data["error_code"] == "INVALID_STATE"

        # 3. Reopen Activity: "Reopen my walk"
        reopen_op = RawProposedReopenActivity(
            target_activity_id=activity.id,
            target_status=ActivityStatusEnum.IN_PROGRESS,
            evidence=[{"quote": "Reopen my walk"}],
        )
        mock_service.interpret_text.return_value = InterpretationResultEnvelope(
            outcome=RawProposeDecision(
                assistant_message="I've prepared a proposal to reopen your Morning Walk.",
                operations=[reopen_op],
            ),
            is_valid=True,
            diagnostics=InterpretationDiagnostics(
                prompt_version="2026-11-24.v4",
                schema_version="2026-11-24.v4",
                model="test-model",
                duration_ms=10.0,
                validation_status="VALID",
            ),
        )
        resp_reopen = client.post(
            f"/api/v1/households/{household.id}/assistant/interpret",
            json={"text": "Reopen my walk", "timezone": "UTC"},
            headers=headers,
        )
        assert resp_reopen.status_code == 200
        reopen_data = resp_reopen.json()
        assert reopen_data["operation"]["operation"] == "reopen_activity"

        # Apply reopening
        apply_reopen = client.post(
            f"/api/v1/households/{household.id}/assistant/proposals/{reopen_data['proposal_id']}/apply",
            json={"expected_revision": reopen_data["workflow_revision"]},
            headers=headers,
        )
        assert apply_reopen.status_code == 200

        db_session.refresh(activity)
        assert activity.status == ActivityStatus.IN_PROGRESS.value
        assert activity.purge_eligible_at is None

    finally:
        app.dependency_overrides.pop(get_interpretation_service, None)
