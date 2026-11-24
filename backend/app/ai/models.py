"""
SQLAlchemy models for Assistant Workflows, Proposals, and Clarifications (Phase 2C.1).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from enum import Enum

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.core.database import Base


def utc_now() -> datetime:
    return datetime.now(UTC)


# Use JSON which falls back to standard JSON on SQLite and JSONB on PostgreSQL
JSONType = JSON().with_variant(JSONB, "postgresql")


class AssistantWorkflowState(str, Enum):
    PENDING_CLARIFICATION = "pending_clarification"
    PENDING_PROPOSAL = "pending_proposal"
    SUPERSEDED = "superseded"
    EXPIRED = "expired"
    APPLIED = "applied"  # Handled in Phase 2C.2
    REJECTED = "rejected"  # Handled in Phase 2C.2


class AssistantProposalState(str, Enum):
    PENDING = "pending"
    SUPERSEDED = "superseded"
    EXPIRED = "expired"
    APPLIED = "applied"  # Handled in Phase 2C.2
    REJECTED = "rejected"  # Handled in Phase 2C.2


class AssistantClarificationState(str, Enum):
    PENDING = "pending"
    ANSWERED = "answered"
    SUPERSEDED = "superseded"
    EXPIRED = "expired"


class AssistantWorkflow(Base):
    __tablename__ = "assistant_workflows"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    household_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("households.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    actor_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(32), default=AssistantWorkflowState.PENDING_PROPOSAL.value, nullable=False
    )
    revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    initial_text: Mapped[str] = mapped_column(String(2000), nullable=False)
    timezone: Mapped[str] = mapped_column(String(100), nullable=False)
    reference_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    submission_key: Mapped[str | None] = mapped_column(
        String(128), nullable=True
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    proposals: Mapped[list[AssistantProposal]] = relationship(
        "AssistantProposal", back_populates="workflow", cascade="all, delete-orphan"
    )
    clarifications: Mapped[list[AssistantClarification]] = relationship(
        "AssistantClarification", back_populates="workflow", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_assistant_workflows_actor_hh_status", "actor_user_id", "household_id", "status"),
        Index("ix_assistant_workflows_submission_key", "household_id", "actor_user_id", "submission_key"),
    )


class AssistantProposal(Base):
    __tablename__ = "assistant_proposals"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    workflow_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("assistant_workflows.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    household_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("households.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    actor_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(32), default=AssistantProposalState.PENDING.value, nullable=False
    )
    operation: Mapped[str] = mapped_column(String(32), nullable=False)
    target_activity_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("activities.id", ondelete="SET NULL"),
        nullable=True,
    )
    target_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    before_state: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    proposed_changes: Mapped[dict] = mapped_column(JSONType, nullable=False)
    clear_fields: Mapped[list | None] = mapped_column(JSONType, nullable=True)
    evidence: Mapped[list | None] = mapped_column(JSONType, nullable=True)
    raw_time_expression: Mapped[str | None] = mapped_column(String(200), nullable=True)
    applied_activity_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("activities.id", ondelete="SET NULL"),
        nullable=True,
    )
    applied_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    workflow: Mapped[AssistantWorkflow] = relationship(
        "AssistantWorkflow", back_populates="proposals"
    )

    __table_args__ = (
        Index("ix_assistant_proposals_lookup", "household_id", "actor_user_id", "status"),
    )


class AssistantClarification(Base):
    __tablename__ = "assistant_clarifications"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    workflow_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("assistant_workflows.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    turn_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    question: Mapped[str] = mapped_column(String(500), nullable=False)
    candidate_activity_ids: Mapped[list | None] = mapped_column(JSONType, nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), default=AssistantClarificationState.PENDING.value, nullable=False
    )
    reply_text: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    replied_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    workflow: Mapped[AssistantWorkflow] = relationship(
        "AssistantWorkflow", back_populates="clarifications"
    )
