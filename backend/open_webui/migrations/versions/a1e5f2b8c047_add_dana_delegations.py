"""Add Dana delegations

Revision ID: a1e5f2b8c047
Revises: 9c4d1e7f3a28
"""

import sqlalchemy as sa
from alembic import op

revision = 'a1e5f2b8c047'
down_revision = '9c4d1e7f3a28'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'dana_delegation',
        sa.Column('id', sa.Text(), primary_key=True),
        sa.Column('user_id', sa.Text(), nullable=False),
        sa.Column('source_chat_id', sa.Text(), nullable=False),
        sa.Column('source_message_id', sa.Text(), nullable=False),
        sa.Column('scope', sa.Text(), nullable=False),
        sa.Column('mode', sa.Text(), nullable=False),
        sa.Column('instruction', sa.Text(), nullable=False),
        sa.Column('context', sa.JSON(), nullable=False),
        sa.Column('dana_chat_id', sa.Text(), nullable=True),
        sa.Column('status', sa.Text(), nullable=False),
        sa.Column('proposal_id', sa.Text(), nullable=True),
        sa.Column('summary', sa.Text(), nullable=True),
        sa.Column('error', sa.Text(), nullable=True),
        sa.Column('created_at', sa.BigInteger(), nullable=False),
        sa.Column('updated_at', sa.BigInteger(), nullable=False),
    )
    op.create_index('ix_dana_delegation_user_id', 'dana_delegation', ['user_id'])
    op.create_index('ix_dana_delegation_source_chat_id', 'dana_delegation', ['source_chat_id'])
    op.create_index('ix_dana_delegation_dana_chat_id', 'dana_delegation', ['dana_chat_id'])


def downgrade():
    op.drop_index('ix_dana_delegation_dana_chat_id', table_name='dana_delegation')
    op.drop_index('ix_dana_delegation_source_chat_id', table_name='dana_delegation')
    op.drop_index('ix_dana_delegation_user_id', table_name='dana_delegation')
    op.drop_table('dana_delegation')
