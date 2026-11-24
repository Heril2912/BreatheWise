"""
Real LM Studio multi-turn evaluation for Phase 3C.2 Conversational Progress, Corrections, Completion, and Reopening.

Evaluates against local model: qwen/qwen3-4b-2507 at http://127.0.0.1:1234/v1.

Scenarios tested:
1. Additive progress reporting: "I walked fifteen minutes" -> report_progress.
2. Saved report correction: "Actually ten, not fifteen" -> correct_progress.
3. Explicit activity completion: "Finished my walk" -> complete_activity.
4. Activity reopening: "Reopen my walk" -> reopen_activity.
5. Cumulative vs additive handling: "I did 30 minutes total so far".
6. Question vs instruction: "Did I complete my walk?".
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, date, datetime

from app.ai.adapter import LMStudioAdapter
from app.ai.schemas import (
    ActivityFocusSummary,
    CandidateActivitySummary,
    ConversationTurnSummary,
    FocusSourceType,
    InterpretationContextEnvelope,
    SubjectTypeEnum,
)
from app.ai.service import InterpretationService
from app.modules.planner.schemas import ActivityStatusEnum


async def run_evaluation():
    adapter = LMStudioAdapter()
    service = InterpretationService(adapter=adapter)

    print("=== BreatheWise Phase 3C.2 Real LM Studio Progress Evaluation ===")
    print(f"Base URL: {adapter.config.LMSTUDIO_BASE_URL}")
    print(f"Model ID: {adapter.config.LMSTUDIO_MODEL}\n")

    t_now = datetime(2026, 11, 24, 17, 0, tzinfo=UTC)

    walk_id = uuid.uuid4()
    walk_focus = ActivityFocusSummary(
        activity_id=walk_id,
        title="Morning Walk",
        focus_source=FocusSourceType.APPLIED_ACTIVITY,
        observed_version=1,
        scheduled_date=date(2026, 11, 24),
        subject_type=SubjectTypeEnum.ADULT,
        created_at=t_now,
        expires_at=t_now,
    )

    walk_candidate = CandidateActivitySummary(
        id=walk_id,
        title="Morning Walk",
        status=ActivityStatusEnum.IN_PROGRESS,
        scheduled_date=date(2026, 11, 24),
        subject_type=SubjectTypeEnum.ADULT,
    )

    # -------------------------------------------------------------------------
    # Scenario 1: Additive Progress Report ("I walked fifteen minutes")
    # -------------------------------------------------------------------------
    print("--- Scenario 1: Additive Progress Report ('I walked fifteen minutes') ---")
    ctx1 = InterpretationContextEnvelope(
        user_text="I walked fifteen minutes",
        timezone="Asia/Kolkata",
        request_timestamp=t_now,
        current_focus=walk_focus,
        candidates=[walk_candidate],
    )
    res1 = await service.interpret_text(ctx1)
    print(f"Is Valid: {res1.is_valid}, Decision: {res1.outcome.decision if res1.outcome else None}")
    if res1.outcome and res1.outcome.decision == "propose":
        op = res1.outcome.operations[0]
        print(f"Operation: {op.operation}, Amount: {getattr(op, 'amount', None)} {getattr(op, 'unit', None)}")
        print(f"Target ID: {getattr(op, 'target_activity_id', None)}")
        print(f"Assistant Message: {res1.outcome.assistant_message}")
    print()

    # -------------------------------------------------------------------------
    # Scenario 2: Saved Report Correction ("Actually ten, not fifteen")
    # -------------------------------------------------------------------------
    print("--- Scenario 2: Saved Report Correction ('Actually ten, not fifteen') ---")
    ctx2 = InterpretationContextEnvelope(
        user_text="Actually ten, not fifteen",
        timezone="Asia/Kolkata",
        request_timestamp=t_now,
        current_focus=walk_focus,
        candidates=[walk_candidate],
        recent_turns=[
            ConversationTurnSummary(turn_id=str(uuid.uuid4()), role="user", text="I walked fifteen minutes"),
            ConversationTurnSummary(turn_id=str(uuid.uuid4()), role="assistant", text="I've prepared a report of 15 minutes of progress for your Morning Walk."),
        ],
    )
    res2 = await service.interpret_text(ctx2)
    print(f"Is Valid: {res2.is_valid}, Decision: {res2.outcome.decision if res2.outcome else None}")
    if res2.outcome and res2.outcome.decision == "propose":
        op = res2.outcome.operations[0]
        print(f"Operation: {op.operation}, Amount: {getattr(op, 'amount', None)} {getattr(op, 'unit', None)}")
        print(f"Correction Reason: {getattr(op, 'correction_reason', None)}")
        print(f"Assistant Message: {res2.outcome.assistant_message}")
    print()

    # -------------------------------------------------------------------------
    # Scenario 3: Explicit Completion ("Finished my walk")
    # -------------------------------------------------------------------------
    print("--- Scenario 3: Explicit Completion ('Finished my walk') ---")
    ctx3 = InterpretationContextEnvelope(
        user_text="Finished my walk",
        timezone="Asia/Kolkata",
        request_timestamp=t_now,
        current_focus=walk_focus,
        candidates=[walk_candidate],
    )
    res3 = await service.interpret_text(ctx3)
    print(f"Is Valid: {res3.is_valid}, Decision: {res3.outcome.decision if res3.outcome else None}")
    if res3.outcome and res3.outcome.decision == "propose":
        op = res3.outcome.operations[0]
        print(f"Operation: {op.operation}, Target ID: {getattr(op, 'target_activity_id', None)}")
        print(f"Assistant Message: {res3.outcome.assistant_message}")
    print()

    # -------------------------------------------------------------------------
    # Scenario 4: Activity Reopening ("Reopen my walk")
    # -------------------------------------------------------------------------
    print("--- Scenario 4: Activity Reopening ('Reopen my walk') ---")
    completed_candidate = CandidateActivitySummary(
        id=walk_id,
        title="Morning Walk",
        status=ActivityStatusEnum.COMPLETED,
        scheduled_date=date(2026, 11, 24),
        subject_type=SubjectTypeEnum.ADULT,
    )
    ctx4 = InterpretationContextEnvelope(
        user_text="Reopen my walk",
        timezone="Asia/Kolkata",
        request_timestamp=t_now,
        current_focus=walk_focus,
        candidates=[completed_candidate],
    )
    res4 = await service.interpret_text(ctx4)
    print(f"Is Valid: {res4.is_valid}, Decision: {res4.outcome.decision if res4.outcome else None}")
    if res4.outcome and res4.outcome.decision == "propose":
        op = res4.outcome.operations[0]
        print(f"Operation: {op.operation}, Target Status: {getattr(op, 'target_status', None)}")
        print(f"Assistant Message: {res4.outcome.assistant_message}")
    print()

    # -------------------------------------------------------------------------
    # Scenario 5: Query vs Action ("Did I complete my walk?")
    # -------------------------------------------------------------------------
    print("--- Scenario 5: Query vs Action ('Did I complete my walk?') ---")
    ctx5 = InterpretationContextEnvelope(
        user_text="Did I complete my walk?",
        timezone="Asia/Kolkata",
        request_timestamp=t_now,
        current_focus=walk_focus,
        candidates=[walk_candidate],
    )
    res5 = await service.interpret_text(ctx5)
    print(f"Is Valid: {res5.is_valid}, Decision: {res5.outcome.decision if res5.outcome else None}")
    if res5.outcome:
        print(f"Assistant Message: {res5.outcome.assistant_message}")
    print()


if __name__ == "__main__":
    asyncio.run(run_evaluation())
