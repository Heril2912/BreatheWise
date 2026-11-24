import uuid
from datetime import UTC, date, datetime
from enum import Enum

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utc_now() -> datetime:
    return datetime.now(UTC)


class ActivityStatus(str, Enum):
    PLANNED = "planned"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class SubjectType(str, Enum):
    ADULT = "adult"
    CHILD = "child"


class Activity(Base):
    __tablename__ = "activities"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    household_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("households.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    # Creating actor (authenticated user)
    creator_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )

    # Subject / Owner of the activity
    subject_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default=SubjectType.ADULT.value
    )
    # When subject_type == 'adult', references users.id; when 'child', references child_profiles.id
    subject_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    subject_child_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("child_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    location: Mapped[str | None] = mapped_column(String(200), nullable=True)

    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ActivityStatus.PLANNED.value
    )

    # Schedule semantics:
    # 1. Unscheduled: scheduled_date is None and (scheduled_start, scheduled_end) are None
    # 2. Date-only: scheduled_date is set, (scheduled_start, scheduled_end) are None
    # 3. Exact instant: scheduled_start is set (timezone-aware UTC), optional scheduled_end, scheduled_date is None
    scheduled_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    scheduled_start: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    scheduled_end: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Optimistic concurrency version
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    # Relationships
    household = relationship("Household")
    creator_user = relationship("User", foreign_keys=[creator_user_id])
    subject_user = relationship("User", foreign_keys=[subject_user_id])
    subject_child = relationship("ChildProfile", foreign_keys=[subject_child_id])
    events: Mapped[list[ActivityEvent]] = relationship(
        "ActivityEvent", back_populates="activity", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_activities_household_status", "household_id", "status"),
        Index("ix_activities_household_subject_user", "household_id", "subject_user_id"),
        Index("ix_activities_household_subject_child", "household_id", "subject_child_id"),
        Index("ix_activities_household_scheduled_start", "household_id", "scheduled_start"),
        Index("ix_activities_household_scheduled_date", "household_id", "scheduled_date"),
    )


class ActivityEvent(Base):
    __tablename__ = "activity_events"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    activity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("activities.id", ondelete="CASCADE"),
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
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    # Changed fields, snapshot or metadata as JSON string (or JSONB in PG)
    # Using JSON string for portable testing with SQLite
    payload: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    activity: Mapped[Activity] = relationship("Activity", back_populates="events")
    actor = relationship("User", foreign_keys=[actor_user_id])
    household = relationship("Household", foreign_keys=[household_id])

    __table_args__ = (
        Index("ix_activity_events_activity_created", "activity_id", "created_at"),
        Index("ix_activity_events_household_created", "household_id", "created_at"),
    )


class ActivityIdempotency(Base):
    __tablename__ = "activity_idempotency"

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
    operation: Mapped[str] = mapped_column(String(64), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    activity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("activities.id", ondelete="CASCADE"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    __table_args__ = (
        UniqueConstraint(
            "household_id",
            "actor_user_id",
            "operation",
            "idempotency_key",
            name="uq_activity_idempotency_scope",
        ),
    )
