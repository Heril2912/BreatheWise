"""create forecast_snapshots table

Revision ID: d4e5f6a7b8c9
Revises: c2d3e4f5a6b7
Create Date: 2026-11-29 00:32:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "d4e5f6a7b8c9"
down_revision = "c2d3e4f5a6b7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "forecast_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("cache_key", sa.String(length=128), nullable=False),
        sa.Column("contract_version", sa.String(length=32), nullable=False),
        sa.Column("provider_id", sa.String(length=64), nullable=False),
        sa.Column("aqi_convention", sa.String(length=32), nullable=False),
        sa.Column("requested_lat", sa.Float(), nullable=False),
        sa.Column("requested_lon", sa.Float(), nullable=False),
        sa.Column("returned_grid_lat", sa.Float(), nullable=True),
        sa.Column("returned_grid_lon", sa.Float(), nullable=True),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_forecast_snapshots_cache_key", "forecast_snapshots", ["cache_key"], unique=True)
    op.create_index("ix_forecast_snapshots_expires_at", "forecast_snapshots", ["expires_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_forecast_snapshots_expires_at", table_name="forecast_snapshots")
    op.drop_index("ix_forecast_snapshots_cache_key", table_name="forecast_snapshots")
    op.drop_table("forecast_snapshots")
