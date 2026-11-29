"""
Assistant Conversation & Activity Focus Service (Phase 3B.1).

Responsibilities:
- Manages explicit conversation and turn lifecycle scoped to authenticated actor and household.
- Maintains bounded persisted turns (enforcing max turn limits and input bounds).
- Manages backend-owned activity focus (hints aiding interpretation, never authorization/permission).
- Handles focus lifecycle: established only by defined events (applied activity, explicit selection, resolved target).
- Focus validation: refreshed at retrieval against live domain state, checking membership, privacy, soft-delete, and version.
- Safe context selection: bounded turns, active draft, pending question, and validated focus references.
- Conversation reset: clears focus and pending workflows without touching committed domain activities or application recovery records.
- Concurrency protection: optimistic conversation revisions guard against lost updates and race conditions.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.ai.models import (
    ActivityFocus,
    AssistantClarification,
    AssistantProposal,
    AssistantWorkflow,
    AssistantWorkflowState,
    Conversation,
    ConversationState,
    ConversationTurn,
    FocusSourceEnum,
    utc_now,
)
from app.ai.schemas import (
    ActivityFocusSummary,
    ConversationResetResponse,
    ConversationSessionOut,
    ConversationStateOut,
    ConversationTurnOut,
    FocusSourceType,
)
from app.ai.workflow_service import ensure_utc
from app.core.config import settings
from app.modules.planner.models import Activity
from app.modules.planner.schemas import ActivityStatusEnum, SubjectTypeEnum
from app.modules.planner.service import ActivityService

logger = logging.getLogger(__name__)


class ConversationService:
    @classmethod
    def get_or_create_active_conversation(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor_id: uuid.UUID,
        timezone: str = "UTC",
        now: datetime | None = None,
        ask_before_saving: bool | None = None,
    ) -> Conversation:
        """
        Retrieves the active conversation for (actor_id, household_id) or creates a fresh one.
        Enforces conversation inactivity expiry: if expired, marks it EXPIRED and spawns a fresh conversation.
        """
        current_time = ensure_utc(now) or utc_now()

        conv = db.execute(
            select(Conversation)
            .where(
                Conversation.household_id == household_id,
                Conversation.actor_user_id == actor_id,
                Conversation.status == ConversationState.ACTIVE.value,
            )
            .order_by(Conversation.created_at.desc())
        ).scalars().first()

        if conv:
            exp = ensure_utc(conv.expires_at)
            if exp and exp <= current_time:
                conv.status = ConversationState.EXPIRED.value
                conv.updated_at = current_time
                db.flush()
                conv = None
            else:
                return conv

        # Create fresh conversation
        expires_at = current_time + timedelta(seconds=settings.ASSISTANT_CONVERSATION_EXPIRY_SECONDS)
        new_conv = Conversation(
            household_id=household_id,
            actor_user_id=actor_id,
            status=ConversationState.ACTIVE.value,
            revision=1,
            ask_before_saving=bool(ask_before_saving) if ask_before_saving is not None else False,
            timezone=timezone,
            last_interaction_at=current_time,
            expires_at=expires_at,
            created_at=current_time,
            updated_at=current_time,
        )
        db.add(new_conv)
        db.flush()
        return new_conv

    @classmethod
    def get_conversation_by_id(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor_id: uuid.UUID,
        conversation_id: uuid.UUID,
        now: datetime | None = None,
    ) -> Conversation | None:
        """
        Retrieves a conversation verifying actor, household, and expiry boundaries.
        """
        current_time = ensure_utc(now) or utc_now()
        conv = db.get(Conversation, conversation_id)
        if not conv or conv.household_id != household_id or conv.actor_user_id != actor_id:
            return None

        exp = ensure_utc(conv.expires_at)
        if conv.status == ConversationState.ACTIVE.value and exp and exp <= current_time:
            conv.status = ConversationState.EXPIRED.value
            conv.updated_at = current_time
            db.flush()

        return conv

    @classmethod
    def record_turn(
        cls,
        db: Session,
        conversation: Conversation,
        role: str,
        content: str,
        workflow_id: uuid.UUID | None = None,
        structured_payload: dict | None = None,
        turn_metadata: dict | None = None,
        now: datetime | None = None,
    ) -> ConversationTurn:
        """
        Appends a sequential turn to the conversation and updates conversation activity time and expiry.
        """
        current_time = ensure_utc(now) or utc_now()

        # Determine next sequence number
        last_seq = db.scalar(
            select(func.coalesce(func.max(ConversationTurn.sequence_number), 0))
            .where(ConversationTurn.conversation_id == conversation.id)
        ) or 0
        seq = last_seq + 1

        max_chars = (
            settings.GEMINI_MAX_INPUT_CHARS
            if settings.LLM_PROVIDER == "gemini"
            else settings.LMSTUDIO_MAX_INPUT_CHARS
        )

        turn = ConversationTurn(
            conversation_id=conversation.id,
            workflow_id=workflow_id,
            sequence_number=seq,
            role=role,
            content=content[:max_chars],
            structured_payload=structured_payload,
            turn_metadata=turn_metadata,
            created_at=current_time,
        )
        db.add(turn)

        # Update conversation activity
        conversation.last_interaction_at = current_time
        conversation.expires_at = current_time + timedelta(
            seconds=settings.ASSISTANT_CONVERSATION_EXPIRY_SECONDS
        )
        conversation.updated_at = current_time
        db.flush()
        return turn

    @classmethod
    def get_validated_focus(
        cls,
        db: Session,
        conversation_id: uuid.UUID,
        actor_id: uuid.UUID,
        now: datetime | None = None,
    ) -> ActivityFocusSummary | None:
        """
        Retrieves the single active focus reference for the conversation.
        Validates the focus against live domain state:
        - Must not be expired.
        - Activity must exist in DB and not be deleted.
        - Actor must still hold viewing authorization under current privacy/membership rules.
        If validation fails or activity is deleted, deactivates the focus and returns None.
        """
        current_time = ensure_utc(now) or utc_now()

        focus = db.execute(
            select(ActivityFocus)
            .where(
                ActivityFocus.conversation_id == conversation_id,
                ActivityFocus.is_active.is_(True),
            )
            .order_by(ActivityFocus.created_at.desc())
        ).scalars().first()

        if not focus:
            return None

        # Check focus expiry
        exp = ensure_utc(focus.expires_at)
        if exp and exp <= current_time:
            focus.is_active = False
            focus.updated_at = current_time
            db.flush()
            return None

        # Re-fetch live activity to check domain state
        act = db.get(Activity, focus.activity_id)
        if not act or act.status == ActivityStatusEnum.CANCELLED.value:
            # Deactivate focus for cancelled/missing activity
            focus.is_active = False
            focus.updated_at = current_time
            db.flush()
            return None

        # Deactivate focus if activity has reached purge eligibility deadline
        pe = ensure_utc(act.purge_eligible_at)
        if pe and pe <= current_time:
            focus.is_active = False
            focus.updated_at = current_time
            db.flush()
            return None

        # Verify access permission under current privacy & child guardianship
        if not ActivityService.can_view_activity(db, act, actor_id):
            focus.is_active = False
            focus.updated_at = current_time
            db.flush()
            return None

        return ActivityFocusSummary(
            activity_id=act.id,
            title=act.title,
            focus_source=FocusSourceType(focus.focus_source),
            observed_version=act.version,  # refreshed live version
            scheduled_date=act.scheduled_date,
            scheduled_start=act.scheduled_start,
            subject_type=SubjectTypeEnum(act.subject_type),
            created_at=focus.created_at,
            expires_at=focus.expires_at,
        )

    @classmethod
    def set_activity_focus(
        cls,
        db: Session,
        conversation: Conversation,
        activity: Activity,
        focus_source: FocusSourceEnum,
        source_turn_id: uuid.UUID | None = None,
        source_workflow_id: uuid.UUID | None = None,
        now: datetime | None = None,
    ) -> ActivityFocus:
        """
        Establishes an active activity focus reference for the conversation.
        Deactivates any prior active focus references in the conversation.
        Focus is a hint, not permission.
        """
        current_time = ensure_utc(now) or utc_now()

        # Deactivate previous active focuses
        db.execute(
            update(ActivityFocus)
            .where(
                ActivityFocus.conversation_id == conversation.id,
                ActivityFocus.is_active.is_(True),
            )
            .values(is_active=False, updated_at=current_time)
        )

        expires_at = current_time + timedelta(seconds=settings.ASSISTANT_FOCUS_EXPIRY_SECONDS)
        new_focus = ActivityFocus(
            conversation_id=conversation.id,
            activity_id=activity.id,
            source_turn_id=source_turn_id,
            source_workflow_id=source_workflow_id,
            focus_source=focus_source.value,
            observed_version=activity.version,
            is_active=True,
            expires_at=expires_at,
            created_at=current_time,
            updated_at=current_time,
        )
        db.add(new_focus)
        db.flush()
        return new_focus

    @classmethod
    def reset_conversation(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor_id: uuid.UUID,
        conversation_id: uuid.UUID,
        expected_revision: int,
        reason: str | None = None,
        now: datetime | None = None,
    ) -> ConversationResetResponse:
        """
        Resets conversation context:
        - Validates actor, household, and expected revision.
        - Deactivates active activity focus.
        - Marks any active pending workflow as SUPERSEDED.
        - Clears active_workflow_id and increments revision.
        - Marks conversation RESET.
        - ZERO activity mutations; preserves all committed activities and applied proposal recovery records.
        """
        current_time = ensure_utc(now) or utc_now()

        conv = db.get(Conversation, conversation_id)
        if not conv or conv.household_id != household_id or conv.actor_user_id != actor_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation not found or access denied.",
            )

        if conv.revision != expected_revision:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Conversation revision conflict (expected {expected_revision}, current is {conv.revision}).",
            )

        # Deactivate focus
        db.execute(
            update(ActivityFocus)
            .where(
                ActivityFocus.conversation_id == conv.id,
                ActivityFocus.is_active.is_(True),
            )
            .values(is_active=False, updated_at=current_time)
        )

        # Supersede any active pending workflow
        if conv.active_workflow_id:
            wf = db.get(AssistantWorkflow, conv.active_workflow_id)
            if wf and wf.status in (
                AssistantWorkflowState.PENDING_PROPOSAL.value,
                AssistantWorkflowState.PENDING_CLARIFICATION.value,
            ):
                wf.status = AssistantWorkflowState.SUPERSEDED.value
                wf.updated_at = current_time
                # Also supersede child pending proposals and clarifications
                db.execute(
                    update(AssistantProposal)
                    .where(
                        AssistantProposal.workflow_id == wf.id,
                        AssistantProposal.status == "pending",
                    )
                    .values(status="superseded", updated_at=current_time)
                )
                db.execute(
                    update(AssistantClarification)
                    .where(
                        AssistantClarification.workflow_id == wf.id,
                        AssistantClarification.status == "pending",
                    )
                    .values(status="superseded")
                )

        conv.active_workflow_id = None
        conv.status = ConversationState.RESET.value
        conv.revision += 1
        conv.updated_at = current_time
        db.flush()

        return ConversationResetResponse(
            conversation_id=conv.id,
            revision=conv.revision,
            message="Conversation context reset. Focus and pending workflow cleared without deleting activities.",
        )

    @classmethod
    def get_conversation_state(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor_id: uuid.UUID,
        conversation_id: uuid.UUID,
        now: datetime | None = None,
    ) -> ConversationStateOut:
        """
        Assembles full bounded state for the conversation.
        """
        current_time = ensure_utc(now) or utc_now()
        conv = cls.get_conversation_by_id(
            db=db,
            household_id=household_id,
            actor_id=actor_id,
            conversation_id=conversation_id,
            now=current_time,
        )
        if not conv:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation not found or access denied.",
            )

        # Fetch focus
        focus_summary = cls.get_validated_focus(
            db=db,
            conversation_id=conv.id,
            actor_id=actor_id,
            now=current_time,
        )

        # Fetch recent turns (bounded by ASSISTANT_MAX_RECENT_TURNS)
        turns_q = db.execute(
            select(ConversationTurn)
            .where(ConversationTurn.conversation_id == conv.id)
            .order_by(ConversationTurn.sequence_number.desc())
            .limit(settings.ASSISTANT_MAX_RECENT_TURNS)
        ).scalars().all()

        turns_out = [
            ConversationTurnOut(
                turn_id=t.id,
                sequence_number=t.sequence_number,
                role=t.role,
                content=t.content,
                workflow_id=t.workflow_id,
                created_at=t.created_at,
            )
            for t in reversed(turns_q)
        ]

        return ConversationStateOut(
            conversation_id=conv.id,
            household_id=conv.household_id,
            actor_user_id=conv.actor_user_id,
            status=conv.status,
            revision=conv.revision,
            timezone=conv.timezone,
            ask_before_saving=conv.ask_before_saving,
            active_workflow_id=conv.active_workflow_id,
            current_focus=focus_summary,
            recent_turns=turns_out,
            expires_at=conv.expires_at,
            ended_at=conv.ended_at,
            created_at=conv.created_at,
            updated_at=conv.updated_at,
        )

    @staticmethod
    def to_session_out(conv: Conversation) -> ConversationSessionOut:
        return ConversationSessionOut(
            conversation_id=conv.id,
            household_id=conv.household_id,
            actor_user_id=conv.actor_user_id,
            status=conv.status,
            revision=conv.revision,
            ask_before_saving=conv.ask_before_saving,
            timezone=conv.timezone,
            active_workflow_id=conv.active_workflow_id,
            last_interaction_at=conv.last_interaction_at,
            expires_at=conv.expires_at,
            ended_at=conv.ended_at,
            created_at=conv.created_at,
            updated_at=conv.updated_at,
        )

    @classmethod
    def _get_scoped_conversation_or_404(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor_id: uuid.UUID,
        conversation_id: uuid.UUID,
    ) -> Conversation:
        conv = db.get(Conversation, conversation_id)
        if not conv or conv.household_id != household_id or conv.actor_user_id != actor_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation session not found or access denied.",
            )
        return conv

    @classmethod
    def start_or_resume_session(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor_id: uuid.UUID,
        timezone: str = "UTC",
        resume_existing: bool = True,
        ask_before_saving: bool | None = None,
        now: datetime | None = None,
    ) -> ConversationSessionOut:
        """
        Starts a new conversation session or deliberately resumes the active one
        for (actor_id, household_id).
        """
        current_time = ensure_utc(now) or utc_now()
        if not resume_existing:
            active_convs = db.execute(
                select(Conversation).where(
                    Conversation.household_id == household_id,
                    Conversation.actor_user_id == actor_id,
                    Conversation.status == ConversationState.ACTIVE.value,
                )
            ).scalars().all()
            for existing in active_convs:
                existing.status = ConversationState.ENDED.value
                existing.ended_at = current_time
                existing.revision += 1
                existing.updated_at = current_time
            if active_convs:
                db.flush()

        conv = cls.get_or_create_active_conversation(
            db=db,
            household_id=household_id,
            actor_id=actor_id,
            timezone=timezone,
            now=current_time,
            ask_before_saving=ask_before_saving,
        )
        return cls.to_session_out(conv)

    @classmethod
    def get_session(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor_id: uuid.UUID,
        conversation_id: uuid.UUID,
        now: datetime | None = None,
    ) -> ConversationSessionOut:
        """
        Reads the current lifecycle and confirmation preference for a scoped session.
        """
        current_time = ensure_utc(now) or utc_now()
        conv = cls._get_scoped_conversation_or_404(db, household_id, actor_id, conversation_id)
        if conv.status == ConversationState.ACTIVE.value:
            exp = ensure_utc(conv.expires_at)
            if exp and exp <= current_time:
                conv.status = ConversationState.EXPIRED.value
                conv.updated_at = current_time
                db.flush()
        return cls.to_session_out(conv)

    @classmethod
    def update_session_policy(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor_id: uuid.UUID,
        conversation_id: uuid.UUID,
        ask_before_saving: bool,
        expected_revision: int,
        now: datetime | None = None,
    ) -> ConversationSessionOut:
        """
        Updates ask_before_saving on an active, non-expired conversation session.
        Does NOT apply or discard any pending proposal.
        """
        current_time = ensure_utc(now) or utc_now()
        conv = cls._get_scoped_conversation_or_404(db, household_id, actor_id, conversation_id)

        if conv.status == ConversationState.ACTIVE.value:
            exp = ensure_utc(conv.expires_at)
            if exp and exp <= current_time:
                conv.status = ConversationState.EXPIRED.value
                conv.updated_at = current_time
                db.flush()

        if conv.status != ConversationState.ACTIVE.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot update policy on a {conv.status} conversation session.",
            )

        if conv.revision != expected_revision:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Conversation revision conflict (expected {expected_revision}, current is {conv.revision}).",
            )

        conv.ask_before_saving = ask_before_saving
        conv.revision += 1
        conv.updated_at = current_time
        db.flush()
        return cls.to_session_out(conv)

    @classmethod
    def end_session(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor_id: uuid.UUID,
        conversation_id: uuid.UUID,
        expected_revision: int | None = None,
        now: datetime | None = None,
    ) -> ConversationSessionOut:
        """
        Idempotently ends a conversation session without deleting saved activities
        or claiming to roll back committed changes.
        """
        current_time = ensure_utc(now) or utc_now()
        conv = cls._get_scoped_conversation_or_404(db, household_id, actor_id, conversation_id)

        if conv.status == ConversationState.ENDED.value:
            return cls.to_session_out(conv)

        if expected_revision is not None and conv.revision != expected_revision:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Conversation revision conflict (expected {expected_revision}, current is {conv.revision}).",
            )

        conv.status = ConversationState.ENDED.value
        conv.ended_at = current_time
        conv.revision += 1
        conv.updated_at = current_time
        db.flush()
        return cls.to_session_out(conv)
