import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, Float, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utc_now() -> datetime:
    return datetime.now(UTC)


class Household(Base):
    __tablename__ = "households"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    default_latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    default_longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    default_location_label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    default_location_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    memberships: Mapped[list[Membership]] = relationship(
        "Membership", back_populates="household", cascade="all, delete-orphan"
    )
    invitations: Mapped[list[HouseholdInvitation]] = relationship(
        "HouseholdInvitation", back_populates="household", cascade="all, delete-orphan"
    )
    children: Mapped[list[ChildProfile]] = relationship(
        "ChildProfile", back_populates="household", cascade="all, delete-orphan"
    )
    privacy_preferences: Mapped[list[PrivacyPreference]] = relationship(
        "PrivacyPreference", back_populates="household", cascade="all, delete-orphan"
    )


class Membership(Base):
    __tablename__ = "memberships"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    household_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("households.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    # Role: administrator or member
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="member")
    # Status: active or inactive
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    household: Mapped[Household] = relationship(
        "Household", back_populates="memberships"
    )
    user = relationship("User")

    __table_args__ = (
        UniqueConstraint("household_id", "user_id", name="uq_household_user"),
        Index("ix_memberships_user_status", "user_id", "status"),
        Index("ix_memberships_household_status", "household_id", "status"),
        Index("ix_memberships_household_role_status", "household_id", "role", "status"),
    )


class HouseholdCreationIdempotency(Base):
    __tablename__ = "household_creation_idempotency"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    household_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("households.id", ondelete="CASCADE"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_user_idempotency_key"),
    )


class HouseholdInvitation(Base):
    __tablename__ = "household_invitations"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    household_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("households.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    # SHA-256 of the 256-bit cryptographically secure token
    token_hash: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False
    )
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="member")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    accepted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    accepted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    household: Mapped[Household] = relationship(
        "Household", back_populates="invitations"
    )
    created_by_user = relationship("User", foreign_keys=[created_by_user_id])
    accepted_by_user = relationship("User", foreign_keys=[accepted_by_user_id])

    __table_args__ = (
        Index(
            "ix_invitations_household_revoked_accepted",
            "household_id",
            "revoked_at",
            "accepted_at",
        ),
    )


class ChildProfile(Base):
    __tablename__ = "child_profiles"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    household_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("households.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    # Optional broad age group (e.g., 'infant', 'toddler', 'child', 'teen')
    age_group: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # Status: 'active' or 'archived'
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    version: Mapped[int] = mapped_column(default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    household: Mapped[Household] = relationship("Household", back_populates="children")
    guardians: Mapped[list[GuardianRelationship]] = relationship(
        "GuardianRelationship", back_populates="child", cascade="all, delete-orphan"
    )
    guardian_invitations: Mapped[list[GuardianInvitation]] = relationship(
        "GuardianInvitation", back_populates="child", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_child_profiles_household_status", "household_id", "status"),
    )


class GuardianRelationship(Base):
    __tablename__ = "guardian_relationships"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    child_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("child_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    child: Mapped[ChildProfile] = relationship(
        "ChildProfile", back_populates="guardians"
    )
    user = relationship("User")

    __table_args__ = (
        UniqueConstraint("child_id", "user_id", name="uq_child_guardian_user"),
        Index("ix_guardians_child_status", "child_id", "status"),
        Index("ix_guardians_user_status", "user_id", "status"),
    )


class GuardianInvitation(Base):
    __tablename__ = "guardian_invitations"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    child_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("child_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    proposing_guardian_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    proposed_adult_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    # Status: 'pending', 'accepted', 'declined', 'cancelled', 'expired'
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    child: Mapped[ChildProfile] = relationship(
        "ChildProfile", back_populates="guardian_invitations"
    )
    proposing_guardian = relationship("User", foreign_keys=[proposing_guardian_user_id])
    proposed_adult = relationship("User", foreign_keys=[proposed_adult_user_id])

    __table_args__ = (
        Index(
            "ix_guardian_invitations_child_status",
            "child_id",
            "status",
        ),
        Index(
            "ix_guardian_invitations_proposed_adult_status",
            "proposed_adult_user_id",
            "status",
        ),
    )


class PrivacyPreference(Base):
    __tablename__ = "privacy_preferences"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    household_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("households.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    # Detail visibility default: 'private', 'selected_adults', or 'household'
    detail_visibility: Mapped[str] = mapped_column(
        String(32), nullable=False, default="private"
    )
    # Default matching permission: false by default
    allow_matching: Mapped[bool] = mapped_column(default=False, nullable=False)
    # Default busy-time calendar use permission: false by default
    allow_busy_time: Mapped[bool] = mapped_column(default=False, nullable=False)
    # JSON list of validated membership user UUIDs in the same household (when detail_visibility == 'selected_adults')
    # Stored as comma-separated or JSON list of UUID strings
    selected_adult_ids: Mapped[str] = mapped_column(
        String(2048), nullable=False, default="[]"
    )
    version: Mapped[int] = mapped_column(default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    household: Mapped[Household] = relationship(
        "Household", back_populates="privacy_preferences"
    )
    user = relationship("User")

    __table_args__ = (
        UniqueConstraint("household_id", "user_id", name="uq_household_user_privacy"),
        Index("ix_privacy_preferences_household_user", "household_id", "user_id"),
    )
