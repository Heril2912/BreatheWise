"""
Authorized candidate activity retrieval for AI interpretation (Phase 2B.3).

Retrieves a bounded set of permitted activity records for an actor within a household.
Applies strict authorization before supplying records to the model:
- Household isolation.
- Adult self-only or visibility privacy rules (household, selected_adults, private).
- Managed-child guardianship permissions.
- Bounded date window and search relevance.
- Preserves whether results were capped or truncated.
"""

from __future__ import annotations

import re
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.ai.schemas import CandidateActivitySummary
from app.modules.planner.models import Activity, ActivityStatus, SubjectType
from app.modules.planner.schemas import ActivityStatusEnum, SubjectTypeEnum
from app.modules.planner.service import ActivityService


class CandidateRetrievalResult:
    def __init__(
        self,
        candidates: list[CandidateActivitySummary],
        candidate_versions: dict[uuid.UUID, int],
        is_capped: bool,
        total_matching: int,
    ):
        self.candidates = candidates
        self.candidate_versions = candidate_versions
        self.is_capped = is_capped
        self.total_matching = total_matching


class CandidateRetrievalService:
    @classmethod
    def extract_search_tokens(cls, user_text: str) -> list[str]:
        """Extract clean alphanumeric search tokens from user text, excluding common stopwords."""
        stopwords = {
            "a", "an", "the", "in", "on", "at", "to", "for", "of", "and", "or",
            "is", "it", "my", "me", "do", "not", "what", "have", "i", "we",
            "you", "he", "she", "they", "this", "that", "there", "tomorrow",
            "today", "yesterday", "morning", "afternoon", "evening", "night",
            "schedule", "add", "create", "update", "change", "edit", "move",
            "cancel", "delete", "remove", "activities", "activity", "please",
        }
        words = re.findall(r"[a-zA-Z0-9]+", user_text.lower())
        tokens = [w for w in words if len(w) >= 3 and w not in stopwords]
        return tokens[:5]

    @classmethod
    def retrieve_permitted_candidates(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor_id: uuid.UUID,
        user_text: str,
        request_date: date,
        limit: int = 10,
    ) -> CandidateRetrievalResult:
        """
        Retrieves candidate activities visible to the actor within the household.
        Enforces membership and visibility rules (ActivityService.can_view_activity).
        """
        # Verify active membership
        ActivityService.verify_active_membership(db, household_id, actor_id)

        # Base query scoped to household
        stmt = select(Activity).where(Activity.household_id == household_id)

        # Exclude purge-eligible activities immediately from candidate retrieval
        now_utc = datetime.now(UTC)
        stmt = stmt.where(
            (Activity.purge_eligible_at.is_(None)) | (Activity.purge_eligible_at > now_utc)
        )

        # Check if the user text specifically mentions reopening, past, history, or completed activities
        lower_text = user_text.lower()
        specifically_queries_completed = any(
            w in lower_text
            for w in ("reopen", "uncomplete", "completed", "history", "finished", "done", "progress")
        )
        if not specifically_queries_completed:
            # Exclude completed and cancelled records from ordinary active scheduling candidates
            stmt = stmt.where(
                Activity.status.notin_([ActivityStatus.COMPLETED.value, ActivityStatus.CANCELLED.value])
            )
        else:
            # Exclude cancelled records
            stmt = stmt.where(Activity.status != ActivityStatus.CANCELLED.value)

        # Check for search tokens
        tokens = cls.extract_search_tokens(user_text)

        # Look for activities around the request_date (-7 days to +14 days) or matching title tokens
        window_start = request_date - timedelta(days=7)
        window_end = request_date + timedelta(days=14)

        date_condition = (
            (Activity.scheduled_date.between(window_start, window_end))
            | (func.date(Activity.scheduled_start).between(window_start, window_end))
            | (Activity.scheduled_date.is_(None) & Activity.scheduled_start.is_(None))
        )

        if tokens:
            token_conditions = [Activity.title.ilike(f"%{tok}%") for tok in tokens]
            stmt = stmt.where(or_(date_condition, *token_conditions))
        else:
            stmt = stmt.where(date_condition)

        # Order by proximity to request date, then creation desc
        stmt = stmt.order_by(
            Activity.scheduled_date.asc().nulls_last(),
            Activity.scheduled_start.asc().nulls_last(),
            Activity.created_at.desc(),
        )

        all_matching = db.execute(stmt).scalars().all()

        # Strict authorization filter per record
        permitted: list[Activity] = []
        for act in all_matching:
            if ActivityService.can_view_activity(db, act, actor_id):
                permitted.append(act)

        total_matching = len(permitted)
        is_capped = total_matching > limit
        sliced = permitted[:limit]

        candidate_summaries: list[CandidateActivitySummary] = []
        candidate_versions: dict[uuid.UUID, int] = {}

        for act in sliced:
            candidate_versions[act.id] = act.version
            candidate_summaries.append(
                CandidateActivitySummary(
                    id=act.id,
                    version=act.version,
                    title=act.title,
                    status=ActivityStatusEnum(act.status),
                    scheduled_date=act.scheduled_date,
                    scheduled_start=act.scheduled_start,
                    subject_type=SubjectTypeEnum(act.subject_type),
                )
            )

        return CandidateRetrievalResult(
            candidates=candidate_summaries,
            candidate_versions=candidate_versions,
            is_capped=is_capped,
            total_matching=total_matching,
        )

    @staticmethod
    def find_possible_duplicates(
        candidates: list[CandidateActivitySummary],
        *,
        title: str,
        scheduled_date: date | None = None,
        scheduled_start: datetime | None = None,
        subject_type: SubjectTypeEnum = SubjectTypeEnum.ADULT,
    ) -> list[CandidateActivitySummary]:
        """
        Identify plausible existing active duplicates among permitted candidates
        without merging or mutating records. Completed/cancelled records and
        different subjects are excluded.
        """
        norm_title = " ".join(title.lower().split())
        target_day = scheduled_start.date() if scheduled_start else scheduled_date
        matches: list[CandidateActivitySummary] = []
        for cand in candidates:
            if cand.status in (ActivityStatusEnum.COMPLETED, ActivityStatusEnum.CANCELLED):
                continue
            if cand.subject_type != subject_type:
                continue
            if " ".join(cand.title.lower().split()) != norm_title:
                continue
            cand_day = cand.scheduled_start.date() if cand.scheduled_start else cand.scheduled_date
            if target_day is not None and cand_day is not None and cand_day != target_day:
                continue
            matches.append(cand)
        return matches
