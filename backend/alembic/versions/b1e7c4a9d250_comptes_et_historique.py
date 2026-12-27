"""Identifiants en minuscules, historique de l'admin, essais de connexion

Revision ID: b1e7c4a9d250
Revises: a3d8b6c4e172
Create Date: 2026-12-27

"""
from collections import defaultdict
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b1e7c4a9d250'
down_revision: Union[str, Sequence[str], None] = 'a3d8b6c4e172'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _identifiants_en_minuscules() -> None:
    base = op.get_bind()
    comptes = base.execute(sa.text("SELECT id, username FROM users ORDER BY id")).all()
    groupes = defaultdict(list)
    for compte in comptes:
        groupes[compte.username.lower()].append(compte.username)
    doublons = [" et ".join(noms) for noms in groupes.values() if len(noms) > 1]
    if doublons:
        raise RuntimeError(
            "Migration arrêtée : des identifiants ne diffèrent que par les majuscules "
            f"({' ; '.join(doublons)}). Renommez-en un, puis relancez."
        )
    for compte in comptes:
        if compte.username != compte.username.lower():
            base.execute(
                sa.text("UPDATE users SET username = :nom WHERE id = :id"),
                {"nom": compte.username.lower(), "id": compte.id},
            )


def upgrade() -> None:
    """Upgrade schema."""
    _identifiants_en_minuscules()
    op.add_column(
        "users",
        sa.Column("anterieur_historique", sa.Boolean(), server_default="false", nullable=False),
    )
    # Ce qu'un admin a fait avant l'historique est inconnu : son compte se garde.
    op.execute("UPDATE users SET anterieur_historique = true WHERE est_admin")
    op.create_table(
        "trace_admin",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "fait_le", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("acteur_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("acteur", sa.String(), nullable=False),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("compte", sa.String(), nullable=True),
        sa.Column("enquete", sa.String(), nullable=True),
        sa.Column("detail", sa.Text(), nullable=True),
    )
    op.create_index("ix_trace_admin_acteur_id", "trace_admin", ["acteur_id"])
    op.create_table(
        "essais_connexion",
        sa.Column("cle", sa.String(64), primary_key=True),
        sa.Column("echecs", sa.Integer(), nullable=False),
        sa.Column("dernier_le", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attendre_jusqu_a", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    """Downgrade schema. Les identifiants restent en minuscules."""
    op.drop_table("essais_connexion")
    op.drop_table("trace_admin")
    op.drop_column("users", "anterieur_historique")
