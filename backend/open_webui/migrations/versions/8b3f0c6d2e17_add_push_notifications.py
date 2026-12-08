"""Add Web Push subscriptions and reminder delivery log

Revision ID: 8b3f0c6d2e17
Revises: 5e7a2c9d4b13
"""

import sqlalchemy as sa
from alembic import op

revision = '8b3f0c6d2e17'
down_revision = '5e7a2c9d4b13'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'push_subscription',
        sa.Column('id', sa.Text(), primary_key=True),
        sa.Column('user_id', sa.Text(), nullable=False),
        sa.Column('endpoint', sa.Text(), nullable=False, unique=True),
        sa.Column('p256dh', sa.Text(), nullable=False),
        sa.Column('auth', sa.Text(), nullable=False),
        sa.Column('user_agent', sa.Text(), nullable=True),
        sa.Column('last_success_at', sa.BigInteger(), nullable=True),
        sa.Column('last_failure_at', sa.BigInteger(), nullable=True),
        sa.Column('last_error', sa.Text(), nullable=True),
        sa.Column('created_at', sa.BigInteger(), nullable=False),
        sa.Column('updated_at', sa.BigInteger(), nullable=False),
    )
    op.create_index('ix_push_subscription_user_id', 'push_subscription', ['user_id'])

    op.create_table(
        'push_delivery',
        sa.Column('id', sa.Text(), primary_key=True),
        sa.Column('user_id', sa.Text(), nullable=False),
        sa.Column('kind', sa.Text(), nullable=False),
        # One row per reminder occurrence: the unique key is what keeps an occurrence from firing twice.
        sa.Column('dedupe_key', sa.Text(), nullable=False, unique=True),
        sa.Column('event_id', sa.Text(), nullable=True),
        sa.Column('occurrence_at', sa.BigInteger(), nullable=True),
        sa.Column('title', sa.Text(), nullable=True),
        sa.Column('status', sa.Text(), nullable=False),
        sa.Column('error', sa.Text(), nullable=True),
        sa.Column('sent', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('failed', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('created_at', sa.BigInteger(), nullable=False),
        sa.Column('updated_at', sa.BigInteger(), nullable=False),
    )
    op.create_index('ix_push_delivery_user_created', 'push_delivery', ['user_id', 'created_at'])


def downgrade():
    op.drop_index('ix_push_delivery_user_created', table_name='push_delivery')
    op.drop_table('push_delivery')
    op.drop_index('ix_push_subscription_user_id', table_name='push_subscription')
    op.drop_table('push_subscription')
