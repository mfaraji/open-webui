"""Assistant: what a person lets their agent do with each connected app

Revision ID: b7d4f1a8c3e6
Revises: a9c3e7d1b542
"""

import sqlalchemy as sa
from alembic import op

revision = 'b7d4f1a8c3e6'
down_revision = 'a9c3e7d1b542'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'dana_integration_policy',
        sa.Column('id', sa.Text(), primary_key=True),
        sa.Column('user_id', sa.Text(), nullable=False),
        sa.Column('server_id', sa.Text(), nullable=False),
        sa.Column('scope', sa.Text(), nullable=False),
        sa.Column('mode', sa.Text(), nullable=False),
        sa.Column('created_at', sa.BigInteger(), nullable=False),
        sa.Column('updated_at', sa.BigInteger(), nullable=False),
        sa.UniqueConstraint('user_id', 'server_id', 'scope', name='uq_dana_integration_policy'),
    )
    op.create_index('ix_dana_integration_policy_user_id', 'dana_integration_policy', ['user_id'])


def downgrade():
    op.drop_index('ix_dana_integration_policy_user_id', table_name='dana_integration_policy')
    op.drop_table('dana_integration_policy')
