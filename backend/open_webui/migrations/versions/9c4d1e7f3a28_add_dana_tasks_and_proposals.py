"""Add Dana tasks and proposals

Revision ID: 9c4d1e7f3a28
Revises: 8b3f0c6d2e17
"""

import sqlalchemy as sa
from alembic import op

revision = '9c4d1e7f3a28'
down_revision = '8b3f0c6d2e17'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'dana_task',
        sa.Column('id', sa.Text(), primary_key=True),
        sa.Column('user_id', sa.Text(), nullable=False),
        sa.Column('title', sa.Text(), nullable=False),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('status', sa.Text(), nullable=False),
        sa.Column('due_at', sa.BigInteger(), nullable=True),
        sa.Column('source_chat_id', sa.Text(), nullable=True),
        sa.Column('proposal_id', sa.Text(), nullable=True),
        sa.Column('origin_key', sa.Text(), nullable=True),
        sa.Column('completed_at', sa.BigInteger(), nullable=True),
        sa.Column('created_at', sa.BigInteger(), nullable=False),
        sa.Column('updated_at', sa.BigInteger(), nullable=False),
        # A retried approval must not create the same task twice.
        sa.UniqueConstraint('user_id', 'origin_key', name='uq_dana_task_origin'),
    )
    op.create_index('ix_dana_task_user_id', 'dana_task', ['user_id'])

    op.create_table(
        'dana_proposal',
        sa.Column('id', sa.Text(), primary_key=True),
        sa.Column('user_id', sa.Text(), nullable=False),
        sa.Column('chat_id', sa.Text(), nullable=True),
        sa.Column('message_id', sa.Text(), nullable=True),
        sa.Column('title', sa.Text(), nullable=False),
        sa.Column('time_zone', sa.Text(), nullable=True),
        sa.Column('items', sa.JSON(), nullable=False),
        sa.Column('status', sa.Text(), nullable=False),
        sa.Column('created_at', sa.BigInteger(), nullable=False),
        sa.Column('updated_at', sa.BigInteger(), nullable=False),
    )
    op.create_index('ix_dana_proposal_user_id', 'dana_proposal', ['user_id'])
    op.create_index('ix_dana_proposal_chat_id', 'dana_proposal', ['chat_id'])


def downgrade():
    op.drop_index('ix_dana_proposal_chat_id', table_name='dana_proposal')
    op.drop_index('ix_dana_proposal_user_id', table_name='dana_proposal')
    op.drop_table('dana_proposal')
    op.drop_index('ix_dana_task_user_id', table_name='dana_task')
    op.drop_table('dana_task')
