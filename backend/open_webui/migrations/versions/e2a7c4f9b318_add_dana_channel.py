"""Channels of the personal agent: named conversations with the same agent

Revision ID: e2a7c4f9b318
Revises: d8f4b2a6c915
"""

import sqlalchemy as sa
from alembic import op

revision = 'e2a7c4f9b318'
down_revision = 'd8f4b2a6c915'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'dana_channel',
        sa.Column('id', sa.Text(), primary_key=True),
        sa.Column('user_id', sa.Text(), nullable=False),
        sa.Column('chat_id', sa.Text(), nullable=False),
        sa.Column('name', sa.Text(), nullable=False),
        sa.Column('archived_at', sa.BigInteger(), nullable=True),
        sa.Column('created_at', sa.BigInteger(), nullable=False),
        sa.Column('updated_at', sa.BigInteger(), nullable=False),
        sa.UniqueConstraint('chat_id', name='uq_dana_channel_chat'),
    )
    op.create_index('ix_dana_channel_user_id', 'dana_channel', ['user_id'])


def downgrade():
    op.drop_index('ix_dana_channel_user_id', table_name='dana_channel')
    op.drop_table('dana_channel')
