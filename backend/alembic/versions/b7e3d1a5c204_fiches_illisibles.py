"""Compter et nommer les questionnaires illisibles d'une synchro

Revision ID: b7e3d1a5c204
Revises: a6d2c4f8e913
Create Date: 2026-12-27

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'b7e3d1a5c204'
down_revision: Union[str, Sequence[str], None] = 'a6d2c4f8e913'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('synchros', sa.Column('illisibles', sa.Integer(), server_default='0', nullable=False))
    op.add_column(
        'synchros',
        sa.Column('fiches_illisibles', postgresql.JSONB(), server_default='[]', nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('synchros', 'fiches_illisibles')
    op.drop_column('synchros', 'illisibles')
