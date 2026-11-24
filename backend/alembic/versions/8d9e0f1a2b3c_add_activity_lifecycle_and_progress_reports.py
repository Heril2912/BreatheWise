"""add activity lifecycle timestamps and progress reports table

Revision ID: 8d9e0f1a2b3c
Revises: 7c8d9e0f1a2b
Create Date: 2026-11-24 17:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '8d9e0f1a2b3c'
down_revision: Union[str, Sequence[str], None] = '7c8d9e0f1a2b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Add completed_at and purge_eligible_at to activities
    op.add_column('activities', sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('activities', sa.Column('purge_eligible_at', sa.DateTime(timezone=True), nullable=True))

    # 2. Create activity_progress_reports table
    op.create_table(
        'activity_progress_reports',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('activity_id', sa.UUID(), nullable=False),
        sa.Column('household_id', sa.UUID(), nullable=False),
        sa.Column('actor_user_id', sa.UUID(), nullable=False),
        sa.Column('progress_kind', sa.String(length=32), nullable=False),
        sa.Column('amount', sa.Float(), nullable=False),
        sa.Column('unit', sa.String(length=32), nullable=False),
        sa.Column('occurrence_time', sa.DateTime(timezone=True), nullable=False),
        sa.Column('note', sa.String(length=500), nullable=True),
        sa.Column('status', sa.String(length=32), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('correction_of_id', sa.UUID(), nullable=True),
        sa.Column('corrected_by_id', sa.UUID(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['activity_id'], ['activities.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['actor_user_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['household_id'], ['households.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['correction_of_id'], ['activity_progress_reports.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['corrected_by_id'], ['activity_progress_reports.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_progress_reports_activity_status', 'activity_progress_reports', ['activity_id', 'status'], unique=False)
    op.create_index('ix_progress_reports_household_actor', 'activity_progress_reports', ['household_id', 'actor_user_id'], unique=False)


def downgrade() -> None:
    op.drop_table('activity_progress_reports')
    op.drop_column('activities', 'purge_eligible_at')
    op.drop_column('activities', 'completed_at')
