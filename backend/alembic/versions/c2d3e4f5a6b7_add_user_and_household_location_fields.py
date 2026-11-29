"""add user and household location fields

Revision ID: c2d3e4f5a6b7
Revises: a1b2c3d4e5f6
Create Date: 2026-11-29 00:20:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "c2d3e4f5a6b7"
down_revision = "a1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("device_latitude", sa.Float(), nullable=True))
    op.add_column("users", sa.Column("device_longitude", sa.Float(), nullable=True))
    op.add_column("users", sa.Column("device_accuracy_meters", sa.Float(), nullable=True))
    op.add_column("users", sa.Column("device_location_source", sa.String(length=32), nullable=True))
    op.add_column("users", sa.Column("device_location_label", sa.String(length=120), nullable=True))
    op.add_column(
        "users",
        sa.Column("device_location_acquired_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column("device_location_updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column(
            "device_location_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )

    op.add_column("households", sa.Column("default_latitude", sa.Float(), nullable=True))
    op.add_column("households", sa.Column("default_longitude", sa.Float(), nullable=True))
    op.add_column(
        "households", sa.Column("default_location_label", sa.String(length=120), nullable=True)
    )
    op.add_column(
        "households",
        sa.Column("default_location_updated_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("households", "default_location_updated_at")
    op.drop_column("households", "default_location_label")
    op.drop_column("households", "default_longitude")
    op.drop_column("households", "default_latitude")

    op.drop_column("users", "device_location_enabled")
    op.drop_column("users", "device_location_updated_at")
    op.drop_column("users", "device_location_acquired_at")
    op.drop_column("users", "device_location_label")
    op.drop_column("users", "device_location_source")
    op.drop_column("users", "device_accuracy_meters")
    op.drop_column("users", "device_longitude")
    op.drop_column("users", "device_latitude")
