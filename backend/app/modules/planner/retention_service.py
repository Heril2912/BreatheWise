"""
Retention and Maintenance Cleanup Service (Phase 3D.1).

Responsibilities:
1. Identifies and safely purges completed activities whose purge_eligible_at has expired (now >= purge_eligible_at).
2. Cleans up all linked and derived domain and AI context:
   - Progress reports (active and corrected records).
   - Activity events (audit records containing activity title/details).
   - Idempotency records (activity_id foreign key or tombstoning).
   - Assistant activity focus records.
   - Assistant proposals (target_activity_id, before_state, proposed_changes, applied_activity_id).
   - Assistant clarifications (candidate_activity_ids snapshot containing purged activity ID).
   - Conversation turns mentioning the purged activity title/ID (conservative context exclusion).
3. Maintains bounded batches, deterministic ordering (oldest purge_eligible_at first).
4. Short transaction per coherent deletion unit (single activity + its derived data).
5. Safe dry-run mode (calculating counts without mutating data).
6. Idempotent and concurrency-safe (skips records locked or already deleted).
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.ai.models import (
    ActivityFocus,
    AssistantClarification,
    AssistantProposal,
    AssistantProposalState,
    AssistantWorkflow,
    ConversationTurn,
)
from app.ai.workflow_service import ensure_utc
from app.modules.planner.models import (
    Activity,
    ActivityEvent,
    ActivityIdempotency,
    ActivityProgressReport,
    ActivityStatus,
    utc_now,
)

logger = logging.getLogger(__name__)


class RetentionCleanupStats(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dry_run: bool
    purged_activities_count: int = 0
    purged_progress_reports_count: int = 0
    purged_activity_events_count: int = 0
    cleaned_proposals_count: int = 0
    cleaned_clarifications_count: int = 0
    deactivated_focuses_count: int = 0
    pruned_conversation_turns_count: int = 0
    cleaned_idempotency_keys_count: int = 0
    errors: list[str] = Field(default_factory=list)


class RetentionCleanupService:
    DEFAULT_BATCH_SIZE = 50
    MAX_PURGE_LIMIT = 500

    @classmethod
    def get_eligible_activities_query(
        cls,
        db: Session,
        as_of: datetime | None = None,
        household_id: uuid.UUID | None = None,
    ):
        cutoff = ensure_utc(as_of) or utc_now()
        stmt = (
            select(Activity.id)
            .where(
                Activity.status == ActivityStatus.COMPLETED.value,
                Activity.purge_eligible_at.is_not(None),
                Activity.purge_eligible_at <= cutoff,
            )
            .order_by(Activity.purge_eligible_at.asc(), Activity.created_at.asc())
        )
        if household_id:
            stmt = stmt.where(Activity.household_id == household_id)
        return stmt

    @classmethod
    def inspect_purge_eligibility(
        cls,
        db: Session,
        as_of: datetime | None = None,
        household_id: uuid.UUID | None = None,
        limit: int = DEFAULT_BATCH_SIZE,
    ) -> RetentionCleanupStats:
        """
        Dry-run inspection: computes counts of purge-eligible activities and linked data
        without executing any mutations or deletes.
        """
        cutoff = ensure_utc(as_of) or utc_now()
        stmt = cls.get_eligible_activities_query(db, as_of=cutoff, household_id=household_id).limit(limit)
        eligible_ids = list(db.execute(stmt).scalars().all())

        stats = RetentionCleanupStats(
            dry_run=True,
            purged_activities_count=len(eligible_ids),
        )

        if not eligible_ids:
            return stats

        # Count linked progress reports
        stats.purged_progress_reports_count = db.scalar(
            select(func.count(ActivityProgressReport.id)).where(
                ActivityProgressReport.activity_id.in_(eligible_ids)
            )
        ) or 0

        # Count linked activity events
        stats.purged_activity_events_count = db.scalar(
            select(func.count(ActivityEvent.id)).where(
                ActivityEvent.activity_id.in_(eligible_ids)
            )
        ) or 0

        # Count linked focuses
        stats.deactivated_focuses_count = db.scalar(
            select(func.count(ActivityFocus.id)).where(
                ActivityFocus.activity_id.in_(eligible_ids)
            )
        ) or 0

        # Count affected proposals
        stats.cleaned_proposals_count = db.scalar(
            select(func.count(AssistantProposal.id)).where(
                (AssistantProposal.target_activity_id.in_(eligible_ids))
                | (AssistantProposal.applied_activity_id.in_(eligible_ids))
            )
        ) or 0

        # Count linked idempotency records
        stats.cleaned_idempotency_keys_count = db.scalar(
            select(func.count(ActivityIdempotency.id)).where(
                ActivityIdempotency.activity_id.in_(eligible_ids)
            )
        ) or 0

        return stats

    @classmethod
    def purge_eligible_activities(
        cls,
        db: Session,
        as_of: datetime | None = None,
        household_id: uuid.UUID | None = None,
        batch_size: int = DEFAULT_BATCH_SIZE,
        max_total: int = MAX_PURGE_LIMIT,
    ) -> RetentionCleanupStats:
        """
        Executes bounded, transactional deletion of completed activities that have reached
        their purge_eligible_at deadline.
        Deletes in coherent units per activity with its linked & derived context.
        """
        cutoff = ensure_utc(as_of) or utc_now()
        effective_batch = min(batch_size, max_total)

        stmt = cls.get_eligible_activities_query(db, as_of=cutoff, household_id=household_id).limit(effective_batch)
        eligible_ids = list(db.execute(stmt).scalars().all())

        stats = RetentionCleanupStats(
            dry_run=False,
        )

        for act_id in eligible_ids:
            try:
                act_stats = cls._purge_single_activity(db, act_id=act_id, cutoff=cutoff)
                if act_stats:
                    stats.purged_activities_count += 1
                    stats.purged_progress_reports_count += act_stats["reports"]
                    stats.purged_activity_events_count += act_stats["events"]
                    stats.cleaned_proposals_count += act_stats["proposals"]
                    stats.cleaned_clarifications_count += act_stats["clarifications"]
                    stats.deactivated_focuses_count += act_stats["focuses"]
                    stats.pruned_conversation_turns_count += act_stats["turns"]
                    stats.cleaned_idempotency_keys_count += act_stats["idempotency"]
            except Exception as exc:
                db.rollback()
                logger.error("Error purging activity %s: %s", act_id, str(exc), exc_info=True)
                stats.errors.append(f"Activity {act_id}: {str(exc)}")

        return stats

    @classmethod
    def _purge_single_activity(
        cls,
        db: Session,
        act_id: uuid.UUID,
        cutoff: datetime,
    ) -> dict[str, int] | None:
        """
        Purges a single activity and its linked records inside a coherent transaction.
        Re-locks the activity with SELECT ... FOR UPDATE and checks eligibility.
        """
        # 1. Lock activity
        act = db.execute(
            select(Activity)
            .where(
                Activity.id == act_id,
            )
            .with_for_update(skip_locked=True)
        ).scalar_one_or_none()

        if not act:
            # Already deleted or locked by another worker
            return None

        # Re-verify eligibility under lock
        if act.status != ActivityStatus.COMPLETED.value:
            # Reopened concurrently
            return None
        pe = ensure_utc(act.purge_eligible_at)
        if not pe or pe > cutoff:
            # Eligibility deadline moved or not reached
            return None

        activity_title = act.title
        activity_title_lower = activity_title.lower()
        activity_id_str = str(act.id)
        hh_id = act.household_id

        # 2. Clean linked ActivityProgressReport records
        reports_count = db.scalar(
            select(func.count(ActivityProgressReport.id)).where(
                ActivityProgressReport.activity_id == act.id
            )
        ) or 0
        db.execute(
            delete(ActivityProgressReport).where(
                ActivityProgressReport.activity_id == act.id
            )
        )

        # 3. Clean linked ActivityEvent records (deletes payloads with private activity text)
        events_count = db.scalar(
            select(func.count(ActivityEvent.id)).where(
                ActivityEvent.activity_id == act.id
            )
        ) or 0
        db.execute(
            delete(ActivityEvent).where(
                ActivityEvent.activity_id == act.id
            )
        )

        # 4. Clean ActivityFocus records
        focuses_count = db.scalar(
            select(func.count(ActivityFocus.id)).where(
                ActivityFocus.activity_id == act.id
            )
        ) or 0
        db.execute(
            delete(ActivityFocus).where(
                ActivityFocus.activity_id == act.id
            )
        )

        # 5. Clean / Tombstone AssistantProposals:
        # For proposals targeting this activity:
        # If applied: null out applied_activity_id & sanitize title/snapshots to tombstone
        # If pending/superseded: remove or sanitize
        props_stmt = select(AssistantProposal).where(
            (AssistantProposal.target_activity_id == act.id)
            | (AssistantProposal.applied_activity_id == act.id)
        )
        proposals = list(db.execute(props_stmt).scalars().all())
        proposals_cleaned = len(proposals)
        for p in proposals:
            if p.applied_activity_id == act.id:
                p.applied_activity_id = None
                p.proposed_changes = {"purged": True, "note": "Purged under 30-day retention policy"}
                p.before_state = None
            if p.target_activity_id == act.id:
                p.target_activity_id = None
                p.proposed_changes = {"purged": True, "note": "Purged under 30-day retention policy"}
                p.before_state = None

        # 6. Clean AssistantClarifications candidate snapshot arrays
        # Check active or pending clarifications in the household
        clar_stmt = (
            select(AssistantClarification)
            .join(AssistantWorkflow, AssistantClarification.workflow_id == AssistantWorkflow.id)
            .where(AssistantWorkflow.household_id == hh_id)
        )
        clars = list(db.execute(clar_stmt).scalars().all())
        clars_cleaned = 0
        for clar in clars:
            if clar.candidate_activity_ids and isinstance(clar.candidate_activity_ids, list):
                if activity_id_str in clar.candidate_activity_ids:
                    clar.candidate_activity_ids = [
                        cid for cid in clar.candidate_activity_ids if cid != activity_id_str
                    ]
                    clars_cleaned += 1

        # 7. Prune ConversationTurns containing purged activity title or ID
        # Drop affected contextual turn rather than guessing at misleading rewrite
        turns_stmt = (
            select(ConversationTurn)
            .where(
                (ConversationTurn.content.ilike(f"%{activity_title_lower}%"))
                | (ConversationTurn.content.ilike(f"%{activity_id_str}%"))
            )
        )
        turns_to_prune = list(db.execute(turns_stmt).scalars().all())
        turns_pruned = len(turns_to_prune)
        for t in turns_to_prune:
            db.delete(t)

        # 8. Clean linked ActivityIdempotency keys (tombstone by setting activity_id to None)
        # Setting activity_id to None acts as an explicit tombstone so replays can report 410 Gone
        # without holding onto purged content or dangling foreign keys.
        idem_count = db.scalar(
            select(func.count(ActivityIdempotency.id)).where(
                ActivityIdempotency.activity_id == act.id
            )
        ) or 0
        db.execute(
            update(ActivityIdempotency)
            .where(ActivityIdempotency.activity_id == act.id)
            .values(activity_id=None)
        )

        # 9. Delete the Activity record itself
        db.delete(act)
        db.commit()

        return {
            "reports": reports_count,
            "events": events_count,
            "focuses": focuses_count,
            "proposals": proposals_cleaned,
            "clarifications": clars_cleaned,
            "turns": turns_pruned,
            "idempotency": idem_count,
        }
