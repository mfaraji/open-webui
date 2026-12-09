"""Add the personal Dana agent

Revision ID: b4d2c6e8f913
Revises: a1e5f2b8c047
"""

import sqlalchemy as sa
from alembic import op

revision = 'b4d2c6e8f913'
down_revision = 'a1e5f2b8c047'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'dana_agent',
        sa.Column('id', sa.Text(), primary_key=True),
        sa.Column('user_id', sa.Text(), nullable=False),
        sa.Column('name', sa.Text(), nullable=True),
        sa.Column('base_model_id', sa.Text(), nullable=True),
        sa.Column('personality', sa.Text(), nullable=True),
        sa.Column('instructions', sa.Text(), nullable=True),
        sa.Column('primary_chat_id', sa.Text(), nullable=True),
        sa.Column('created_at', sa.BigInteger(), nullable=False),
        sa.Column('updated_at', sa.BigInteger(), nullable=False),
    )
    op.create_index('ix_dana_agent_user_id', 'dana_agent', ['user_id'], unique=True)


def downgrade():
    op.drop_index('ix_dana_agent_user_id', table_name='dana_agent')
    op.drop_table('dana_agent')
