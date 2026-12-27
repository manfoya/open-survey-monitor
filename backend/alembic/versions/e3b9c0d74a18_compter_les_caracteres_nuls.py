"""Compter les soumissions dont des caractères nuls ont été retirés

Revision ID: e3b9c0d74a18
Revises: d8e1f4a26b57
Create Date: 2026-12-27

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e3b9c0d74a18'
down_revision: Union[str, Sequence[str], None] = 'd8e1f4a26b57'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('synchros', sa.Column('caracteres_nuls', sa.Integer(), server_default='0', nullable=False))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('synchros', 'caracteres_nuls')
