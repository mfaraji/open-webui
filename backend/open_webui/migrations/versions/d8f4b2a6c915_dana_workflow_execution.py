"""Claim each run of an agent workflow, and make its delivery restart-safe

Revision ID: d8f4b2a6c915
Revises: c7e3a9d1f024
"""

import sqlalchemy as sa
from alembic import op

revision = 'd8f4b2a6c915'
down_revision = 'c7e3a9d1f024'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'dana_workflow_execution',
        sa.Column('id', sa.Text(), primary_key=True),
        sa.Column('automation_id', sa.Text(), nullable=False),
        sa.Column('user_id', sa.Text(), nullable=False),
        sa.Column('trigger', sa.Text(), nullable=False),
        sa.Column('key', sa.Text(), nullable=False),
        sa.Column('status', sa.Text(), nullable=False),
        sa.Column('chat_id', sa.Text(), nullable=True),
        sa.Column('run_id', sa.Text(), nullable=True),
        sa.Column('detail', sa.Text(), nullable=True),
        sa.Column('started_at', sa.BigInteger(), nullable=False),
        sa.Column('heartbeat_at', sa.BigInteger(), nullable=False),
        sa.Column('finished_at', sa.BigInteger(), nullable=True),
        sa.UniqueConstraint('key', name='uq_dana_workflow_execution_key'),
    )
    op.create_index('ix_dana_workflow_execution_automation_id', 'dana_workflow_execution', ['automation_id'])
    op.create_index('ix_dana_workflow_execution_user_id', 'dana_workflow_execution', ['user_id'])
    # At most one running execution per workflow: the atomic claim.
    op.create_index(
        'uq_dana_workflow_execution_running',
        'dana_workflow_execution',
        ['automation_id'],
        unique=True,
        postgresql_where=sa.text("status = 'running'"),
        sqlite_where=sa.text("status = 'running'"),
    )

    with op.batch_alter_table('dana_workflow_delivery') as batch:
        batch.add_column(sa.Column('destination', sa.Text(), nullable=True))
        batch.add_column(sa.Column('attempts', sa.BigInteger(), nullable=False, server_default='0'))
        batch.add_column(sa.Column('lease_until', sa.BigInteger(), nullable=True))


def downgrade():
    with op.batch_alter_table('dana_workflow_delivery') as batch:
        batch.drop_column('lease_until')
        batch.drop_column('attempts')
        batch.drop_column('destination')
    op.drop_index('uq_dana_workflow_execution_running', table_name='dana_workflow_execution')
    op.drop_index('ix_dana_workflow_execution_user_id', table_name='dana_workflow_execution')
    op.drop_index('ix_dana_workflow_execution_automation_id', table_name='dana_workflow_execution')
    op.drop_table('dana_workflow_execution')
