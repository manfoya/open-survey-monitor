"""Renommer les tables de l'ancien dictionnaire

Revision ID: b2d4e8f61a90
Revises: a1f3c9d27b40
Create Date: 2026-12-27

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'b2d4e8f61a90'
down_revision: Union[str, Sequence[str], None] = 'a1f3c9d27b40'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Les noms des index et contraintes sont libérés pour les nouvelles tables.
INDEX = {"variables": ["id", "slug", "is_quota"], "modalites": ["id"]}


def _renommer(ancien_prefixe: str, nouveau_prefixe: str) -> None:
    for table, colonnes in INDEX.items():
        source, cible = f"{ancien_prefixe}{table}", f"{nouveau_prefixe}{table}"
        op.rename_table(source, cible)
        op.execute(f"ALTER SEQUENCE {source}_id_seq RENAME TO {cible}_id_seq")
        op.execute(f"ALTER TABLE {cible} RENAME CONSTRAINT {source}_pkey TO {cible}_pkey")
        for colonne in colonnes:
            op.execute(f"ALTER INDEX ix_{source}_{colonne} RENAME TO ix_{cible}_{colonne}")
    op.execute(
        f"ALTER TABLE {nouveau_prefixe}modalites "
        f"RENAME CONSTRAINT {ancien_prefixe}modalites_variable_id_fkey "
        f"TO {nouveau_prefixe}modalites_variable_id_fkey"
    )


def upgrade() -> None:
    """Upgrade schema."""
    _renommer("", "ancien_")


def downgrade() -> None:
    """Downgrade schema."""
    _renommer("ancien_", "")
