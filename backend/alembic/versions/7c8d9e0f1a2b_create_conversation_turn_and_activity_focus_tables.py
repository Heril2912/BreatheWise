"""create conversation, turn, and activity focus tables

Revision ID: 7c8d9e0f1a2b
Revises: 089c41542cdf
Create Date: 2026-11-24 16:35:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '7c8d9e0f1a2b'
down_revision: Union[str, Sequence[str], None] = '089c41542cdf'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. assistant_conversations
    op.create_table(
        'assistant_conversations',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('household_id', sa.UUID(), nullable=False),
        sa.Column('actor_user_id', sa.UUID(), nullable=False),
        sa.Column('status', sa.String(length=32), nullable=False),
        sa.Column('revision', sa.Integer(), nullable=False),
        sa.Column('active_workflow_id', sa.UUID(), nullable=True),
        sa.Column('timezone', sa.String(length=100), nullable=False),
        sa.Column('last_interaction_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['actor_user_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['household_id'], ['households.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['active_workflow_id'], ['assistant_workflows.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_assistant_conversations_actor_hh_status', 'assistant_conversations', ['actor_user_id', 'household_id', 'status'], unique=False)
    op.create_index(op.f('ix_assistant_conversations_expires_at'), 'assistant_conversations', ['expires_at'], unique=False)
    op.create_index(op.f('ix_assistant_conversations_household_id'), 'assistant_conversations', ['household_id'], unique=False)
    op.create_index(op.f('ix_assistant_conversations_actor_user_id'), 'assistant_conversations', ['actor_user_id'], unique=False)

    # 2. assistant_conversation_turns
    op.create_table(
        'assistant_conversation_turns',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('conversation_id', sa.UUID(), nullable=False),
        sa.Column('workflow_id', sa.UUID(), nullable=True),
        sa.Column('sequence_number', sa.Integer(), nullable=False),
        sa.Column('role', sa.String(length=32), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('structured_payload', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
        sa.Column('turn_metadata', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['conversation_id'], ['assistant_conversations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workflow_id'], ['assistant_workflows.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_conversation_turns_conv_seq', 'assistant_conversation_turns', ['conversation_id', 'sequence_number'], unique=False)
    op.create_index(op.f('ix_assistant_conversation_turns_conversation_id'), 'assistant_conversation_turns', ['conversation_id'], unique=False)
    op.create_index(op.f('ix_assistant_conversation_turns_workflow_id'), 'assistant_conversation_turns', ['workflow_id'], unique=False)

    # 3. assistant_activity_focuses
    op.create_table(
        'assistant_activity_focuses',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('conversation_id', sa.UUID(), nullable=False),
        sa.Column('activity_id', sa.UUID(), nullable=False),
        sa.Column('source_turn_id', sa.UUID(), nullable=True),
        sa.Column('source_workflow_id', sa.UUID(), nullable=True),
        sa.Column('focus_source', sa.String(length=64), nullable=False),
        sa.Column('observed_version', sa.Integer(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['activity_id'], ['activities.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['conversation_id'], ['assistant_conversations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['source_turn_id'], ['assistant_conversation_turns.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['source_workflow_id'], ['assistant_workflows.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_activity_focus_conv_active', 'assistant_activity_focuses', ['conversation_id', 'is_active'], unique=False)
    op.create_index(op.f('ix_assistant_activity_focuses_activity_id'), 'assistant_activity_focuses', ['activity_id'], unique=False)
    op.create_index(op.f('ix_assistant_activity_focuses_conversation_id'), 'assistant_activity_focuses', ['conversation_id'], unique=False)
    op.create_index(op.f('ix_assistant_activity_focuses_expires_at'), 'assistant_activity_focuses', ['expires_at'], unique=False)


def downgrade() -> None:
    op.drop_table('assistant_activity_focuses')
    op.drop_table('assistant_conversation_turns')
    op.drop_table('assistant_conversations')
