"""Needs attention: what the person snoozed or dismissed

Revision ID: a9c3e7d1b542
Revises: f5b8d2c4a671
"""

import sqlalchemy as sa
from alembic import op

revision = 'a9c3e7d1b542'
down_revision = 'f5b8d2c4a671'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'dana_attention_state',
        sa.Column('id', sa.Text(), primary_key=True),
        sa.Column('user_id', sa.Text(), nullable=False),
        sa.Column('item_key', sa.Text(), nullable=False),
        sa.Column('state', sa.Text(), nullable=False),
        sa.Column('until', sa.BigInteger(), nullable=True),
        sa.Column('created_at', sa.BigInteger(), nullable=False),
        sa.Column('updated_at', sa.BigInteger(), nullable=False),
        sa.UniqueConstraint('user_id', 'item_key', name='uq_dana_attention_state_item'),
    )
    op.create_index('ix_dana_attention_state_user_id', 'dana_attention_state', ['user_id'])


def downgrade():
    op.drop_index('ix_dana_attention_state_user_id', table_name='dana_attention_state')
    op.drop_table('dana_attention_state')
