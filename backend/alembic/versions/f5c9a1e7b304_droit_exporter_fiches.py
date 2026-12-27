"""Droit exporter_fiches pour les responsables principaux existants

Revision ID: f5c9a1e7b304
Revises: e2a7c5d81f34
Create Date: 2026-12-27

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'f5c9a1e7b304'
down_revision: Union[str, Sequence[str], None] = 'e2a7c5d81f34'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute(
        "UPDATE niveaux SET droits = array_append(droits, 'exporter_fiches') "
        "WHERE position = 1 AND NOT ('exporter_fiches' = ANY(droits))"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("UPDATE niveaux SET droits = array_remove(droits, 'exporter_fiches')")
