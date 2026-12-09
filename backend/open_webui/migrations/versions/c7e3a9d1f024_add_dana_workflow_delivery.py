"""Record how each run of an agent workflow reached the person

Revision ID: c7e3a9d1f024
Revises: b4d2c6e8f913
"""

import sqlalchemy as sa
from alembic import op

revision = 'c7e3a9d1f024'
down_revision = 'b4d2c6e8f913'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'dana_workflow_delivery',
        sa.Column('id', sa.Text(), primary_key=True),
        sa.Column('run_id', sa.Text(), nullable=False),
        sa.Column('automation_id', sa.Text(), nullable=False),
        sa.Column('user_id', sa.Text(), nullable=False),
        sa.Column('card_chat_id', sa.Text(), nullable=True),
        sa.Column('card_message_id', sa.Text(), nullable=True),
        sa.Column('card_status', sa.Text(), nullable=True),
        sa.Column('push_status', sa.Text(), nullable=True),
        sa.Column('summary', sa.Text(), nullable=True),
        sa.Column('error', sa.Text(), nullable=True),
        sa.Column('created_at', sa.BigInteger(), nullable=False),
        sa.Column('updated_at', sa.BigInteger(), nullable=False),
    )
    op.create_index('ix_dana_workflow_delivery_run_id', 'dana_workflow_delivery', ['run_id'], unique=True)
    op.create_index('ix_dana_workflow_delivery_automation_id', 'dana_workflow_delivery', ['automation_id'])
    op.create_index('ix_dana_workflow_delivery_user_id', 'dana_workflow_delivery', ['user_id'])


def downgrade():
    op.drop_index('ix_dana_workflow_delivery_user_id', table_name='dana_workflow_delivery')
    op.drop_index('ix_dana_workflow_delivery_automation_id', table_name='dana_workflow_delivery')
    op.drop_index('ix_dana_workflow_delivery_run_id', table_name='dana_workflow_delivery')
    op.drop_table('dana_workflow_delivery')
