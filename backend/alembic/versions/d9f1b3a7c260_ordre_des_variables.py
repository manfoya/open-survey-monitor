"""Ordre des variables dans le questionnaire

Revision ID: d9f1b3a7c260
Revises: c4a8e2f6b915
Create Date: 2026-12-27

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd9f1b3a7c260'
down_revision: Union[str, Sequence[str], None] = 'c4a8e2f6b915'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('variables', sa.Column('ordre', sa.Integer(), server_default='0', nullable=False))
    # En attendant le prochain import : l'ordre d'arrivée.
    op.execute('UPDATE variables SET ordre = id')


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('variables', 'ordre')
