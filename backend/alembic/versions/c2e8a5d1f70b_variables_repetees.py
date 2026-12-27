"""Signaler les variables répétées dans un questionnaire

Revision ID: c2e8a5d1f70b
Revises: b9d4f7a1c2e8
Create Date: 2026-12-27

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c2e8a5d1f70b'
down_revision: Union[str, Sequence[str], None] = 'b9d4f7a1c2e8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('variables', sa.Column('repetee', sa.Boolean(), server_default='false', nullable=False))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('variables', 'repetee')
