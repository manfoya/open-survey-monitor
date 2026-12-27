"""Garder la marque « partielle » donnée par la source

Revision ID: a6d2c4f8e913
Revises: d3f9b6e2a81c
Create Date: 2026-12-27

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a6d2c4f8e913'
down_revision: Union[str, Sequence[str], None] = 'd3f9b6e2a81c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'soumissions',
        sa.Column('partielle', sa.Boolean(), nullable=False, server_default='false'),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('soumissions', 'partielle')
