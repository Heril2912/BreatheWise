"""create_activity_and_events_tables

Revision ID: b71d4918e2c0
Revises: df0df20b011a
Create Date: 2026-11-24 14:15:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b71d4918e2c0"
down_revision: str | Sequence[str] | None = "df0df20b011a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. activities table
    op.create_table(
        "activities",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("household_id", sa.UUID(), nullable=False),
        sa.Column("creator_user_id", sa.UUID(), nullable=False),
        sa.Column("subject_type", sa.String(length=32), nullable=False),
        sa.Column("subject_user_id", sa.UUID(), nullable=True),
        sa.Column("subject_child_id", sa.UUID(), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("location", sa.String(length=200), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("scheduled_date", sa.Date(), nullable=True),
        sa.Column("scheduled_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("scheduled_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["creator_user_id"], ["users.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["household_id"], ["households.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["subject_child_id"], ["child_profiles.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["subject_user_id"], ["users.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_activities_creator_user_id"),
        "activities",
        ["creator_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_activities_household_id"),
        "activities",
        ["household_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_activities_subject_child_id"),
        "activities",
        ["subject_child_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_activities_subject_user_id"),
        "activities",
        ["subject_user_id"],
        unique=False,
    )
    op.create_index(
        "ix_activities_household_status",
        "activities",
        ["household_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_activities_household_subject_user",
        "activities",
        ["household_id", "subject_user_id"],
        unique=False,
    )
    op.create_index(
        "ix_activities_household_subject_child",
        "activities",
        ["household_id", "subject_child_id"],
        unique=False,
    )
    op.create_index(
        "ix_activities_household_scheduled_start",
        "activities",
        ["household_id", "scheduled_start"],
        unique=False,
    )
    op.create_index(
        "ix_activities_household_scheduled_date",
        "activities",
        ["household_id", "scheduled_date"],
        unique=False,
    )

    # 2. activity_events table
    op.create_table(
        "activity_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("activity_id", sa.UUID(), nullable=False),
        sa.Column("household_id", sa.UUID(), nullable=False),
        sa.Column("actor_user_id", sa.UUID(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["activity_id"], ["activities.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"], ["users.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["household_id"], ["households.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_activity_events_activity_id"),
        "activity_events",
        ["activity_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_activity_events_actor_user_id"),
        "activity_events",
        ["actor_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_activity_events_household_id"),
        "activity_events",
        ["household_id"],
        unique=False,
    )
    op.create_index(
        "ix_activity_events_activity_created",
        "activity_events",
        ["activity_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_activity_events_household_created",
        "activity_events",
        ["household_id", "created_at"],
        unique=False,
    )

    # 3. activity_idempotency table
    op.create_table(
        "activity_idempotency",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("household_id", sa.UUID(), nullable=False),
        sa.Column("actor_user_id", sa.UUID(), nullable=False),
        sa.Column("operation", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("activity_id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["activity_id"], ["activities.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"], ["users.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["household_id"], ["households.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "household_id",
            "actor_user_id",
            "operation",
            "idempotency_key",
            name="uq_activity_idempotency_scope",
        ),
    )
    op.create_index(
        op.f("ix_activity_idempotency_actor_user_id"),
        "activity_idempotency",
        ["actor_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_activity_idempotency_household_id"),
        "activity_idempotency",
        ["household_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_table("activity_idempotency")
    op.drop_table("activity_events")
    op.drop_table("activities")
