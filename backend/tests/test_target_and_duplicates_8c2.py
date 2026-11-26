"""
Focused tests for Phase 8C.2: Target resolution & possible-duplicate detection.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

from app.ai.candidate_retrieval import CandidateRetrievalService
from app.ai.schemas import ActivityStatusEnum, CandidateActivitySummary, SubjectTypeEnum


def test_find_possible_duplicates_filters_completed_and_other_subjects():
    day = date(2026, 11, 27)
    active_same = CandidateActivitySummary(
        id=uuid.uuid4(),
        version=1,
        title="Morning Walk",
        status=ActivityStatusEnum.PLANNED,
        scheduled_date=day,
        subject_type=SubjectTypeEnum.ADULT,
    )
    completed_same = CandidateActivitySummary(
        id=uuid.uuid4(),
        version=2,
        title="Morning Walk",
        status=ActivityStatusEnum.COMPLETED,
        scheduled_date=day,
        subject_type=SubjectTypeEnum.ADULT,
    )
    other_subject = CandidateActivitySummary(
        id=uuid.uuid4(),
        version=1,
        title="Morning Walk",
        status=ActivityStatusEnum.PLANNED,
        scheduled_date=day,
        subject_type=SubjectTypeEnum.CHILD,
    )

    dups = CandidateRetrievalService.find_possible_duplicates(
        [active_same, completed_same, other_subject],
        title="morning walk",
        scheduled_date=day,
        subject_type=SubjectTypeEnum.ADULT,
    )
    assert [d.id for d in dups] == [active_same.id]
