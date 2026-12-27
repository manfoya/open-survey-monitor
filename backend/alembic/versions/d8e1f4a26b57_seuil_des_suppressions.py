"""Seuil des suppressions d'une synchro

Revision ID: d8e1f4a26b57
Revises: c5a7b9d03e12
Create Date: 2026-12-27

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd8e1f4a26b57'
down_revision: Union[str, Sequence[str], None] = 'c5a7b9d03e12'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('synchros', sa.Column('suppressions_acceptees', sa.Integer(), nullable=True))
    op.add_column('synchros', sa.Column('suppressions_refusees', sa.Integer(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('synchros', 'suppressions_refusees')
    op.drop_column('synchros', 'suppressions_acceptees')
