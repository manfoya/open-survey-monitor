"""Renommer les tables des anciennes zones et affectations

Revision ID: f4a1d6e85c29
Revises: e3b9c0d74a18
Create Date: 2026-12-27

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'f4a1d6e85c29'
down_revision: Union[str, Sequence[str], None] = 'e3b9c0d74a18'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Les noms des index et contraintes sont libérés pour les nouvelles tables.
INDEX = {"zones": ["id", "nom_zone"], "affectations": ["id"]}
CONTRAINTES = ["controleur_id_fkey", "zone_id_fkey"]


def _renommer(ancien_prefixe: str, nouveau_prefixe: str) -> None:
    for table, colonnes in INDEX.items():
        source, cible = f"{ancien_prefixe}{table}", f"{nouveau_prefixe}{table}"
        op.rename_table(source, cible)
        op.execute(f"ALTER SEQUENCE {source}_id_seq RENAME TO {cible}_id_seq")
        op.execute(f"ALTER TABLE {cible} RENAME CONSTRAINT {source}_pkey TO {cible}_pkey")
        for colonne in colonnes:
            op.execute(f"ALTER INDEX ix_{source}_{colonne} RENAME TO ix_{cible}_{colonne}")
    table = f"{nouveau_prefixe}affectations"
    for suffixe in CONTRAINTES:
        op.execute(
            f"ALTER TABLE {table} RENAME CONSTRAINT {ancien_prefixe}affectations_{suffixe} "
            f"TO {table}_{suffixe}"
        )


def upgrade() -> None:
    """Upgrade schema."""
    _renommer("", "ancien_")
    op.execute(
        "ALTER TABLE ancien_affectations RENAME CONSTRAINT uq_controleur_zone "
        "TO uq_ancien_controleur_zone"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute(
        "ALTER TABLE ancien_affectations RENAME CONSTRAINT uq_ancien_controleur_zone "
        "TO uq_controleur_zone"
    )
    _renommer("ancien_", "")
