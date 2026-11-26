"""Add activity_travel_consents table for Phase 8E.1

Revision ID: a1b2c3d4e5f6
Revises: 9e0f1a2b3c4d
Create Date: 2026-11-26 16:09:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a1b2c3d4e5f6"
down_revision = "9e0f1a2b3c4d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "activity_travel_consents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "activity_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("activities.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "household_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("households.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("travel_requirement", sa.String(32), nullable=False, server_default="unknown"),
        sa.Column("transport_mode", sa.String(32), nullable=False, server_default="unknown"),
        sa.Column("origin", sa.String(200), nullable=True),
        sa.Column("destination", sa.String(200), nullable=True),
        sa.Column("consent_status", sa.String(32), nullable=False, server_default="not_asked"),
        sa.Column(
            "consent_actor_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("consent_purpose", sa.String(64), nullable=True),
        sa.Column("granted_material_hash", sa.String(64), nullable=True),
        sa.Column("consent_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("audit_note", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_activity_travel_consents_activity_id", "activity_travel_consents", ["activity_id"])
    op.create_index("ix_activity_travel_consents_household_id", "activity_travel_consents", ["household_id"])


def downgrade() -> None:
    op.drop_index("ix_activity_travel_consents_household_id", table_name="activity_travel_consents")
    op.drop_index("ix_activity_travel_consents_activity_id", table_name="activity_travel_consents")
    op.drop_table("activity_travel_consents")
