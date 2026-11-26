"""
Focused tests for Phase 8C.1: Context snapshot structure, schedule distinctions, and coverage metadata.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

import pytest

from app.ai.prompt import build_interpretation_prompt
from app.ai.schemas import (
    ActivityStatusEnum,
    CandidateActivitySummary,
    InterpretationContextEnvelope,
    RetrievalScopeSummary,
    ScheduleTypeEnum,
)


@pytest.mark.parametrize(
    "schedule_type,sched_date,sched_start",
    [
        (ScheduleTypeEnum.EXACT_TIME, None, datetime(2026, 11, 27, 8, 0, tzinfo=UTC)),
        (ScheduleTypeEnum.DATE_ONLY, date(2026, 11, 27), None),
        (ScheduleTypeEnum.UNSCHEDULED, None, None),
    ],
)
def test_candidate_schedule_types_distinct(schedule_type, sched_date, sched_start):
    cand = CandidateActivitySummary(
        id=uuid.uuid4(),
        version=2,
        title="Morning walk",
        status=ActivityStatusEnum.PLANNED,
        schedule_type=schedule_type,
        scheduled_date=sched_date,
        scheduled_start=sched_start,
        duration_minutes=30,
        location="Park",
    )
    assert cand.schedule_type == schedule_type
    assert cand.version == 2


def test_retrieval_scope_and_prompt_integration():
    scope = RetrievalScopeSummary(
        subject_scope="authorized_household",
        date_window="2026-11-26..2026-12-03",
        result_limit=10,
        total_matched=14,
        truncated=True,
    )
    ctx = InterpretationContextEnvelope(
        user_text="Reschedule my walk",
        timezone="Asia/Kolkata",
        request_timestamp=datetime(2026, 11, 26, 10, 0, tzinfo=UTC),
        candidates=[
            CandidateActivitySummary(
                id=uuid.uuid4(),
                version=1,
                title="Morning walk",
                status=ActivityStatusEnum.PLANNED,
                schedule_type=ScheduleTypeEnum.DATE_ONLY,
                scheduled_date=date(2026, 11, 27),
            )
        ],
        retrieval_scope=scope,
    )
    assert ctx.retrieval_scope is not None
    assert ctx.retrieval_scope.truncated is True
    messages = build_interpretation_prompt(ctx)
    assert len(messages) == 2
    assert "Morning walk" in messages[1]["content"]
