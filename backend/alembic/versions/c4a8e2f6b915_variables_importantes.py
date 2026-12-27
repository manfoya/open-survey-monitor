"""Variables importantes d'une fiche

Revision ID: c4a8e2f6b915
Revises: b7e3d1a5c204
Create Date: 2026-12-27

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c4a8e2f6b915'
down_revision: Union[str, Sequence[str], None] = 'b7e3d1a5c204'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('variables', sa.Column('rang_fiche', sa.Integer(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('variables', 'rang_fiche')
