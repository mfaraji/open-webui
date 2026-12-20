"""Merge the Dana migration branch with upstream's v0.14 branch.

Revision ID: f5b8d2c4a671
Revises: a8c3e5f2d917, e2a7c4f9b318
Create Date: 2026-12-20 18:00:00.000000

The two branches add unrelated tables, so there is nothing to do.
"""

from typing import Sequence, Union

revision: str = 'f5b8d2c4a671'
down_revision: Union[str, Sequence[str], None] = ('a8c3e5f2d917', 'e2a7c4f9b318')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
