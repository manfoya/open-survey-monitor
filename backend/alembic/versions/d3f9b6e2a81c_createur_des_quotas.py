"""Garder le créateur de chaque quota

Revision ID: d3f9b6e2a81c
Revises: c2e8a5d1f70b
Create Date: 2026-12-27

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd3f9b6e2a81c'
down_revision: Union[str, Sequence[str], None] = 'c2e8a5d1f70b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Vide pour un quota déjà créé : seul le niveau 1 le modifie.
    op.add_column('quotas', sa.Column('createur_id', sa.Integer(), nullable=True))
    op.create_foreign_key(
        'fk_quotas_createur_enquete', 'quotas', 'membres',
        ['createur_id', 'enquete_id'], ['id', 'enquete_id'],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('fk_quotas_createur_enquete', 'quotas', type_='foreignkey')
    op.drop_column('quotas', 'createur_id')
