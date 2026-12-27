"""Messages des enquêtes, et renommage de l'ancienne table

Revision ID: e2a7c5d81f34
Revises: d9f1b3a7c260
Create Date: 2026-12-27

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e2a7c5d81f34'
down_revision: Union[str, Sequence[str], None] = 'd9f1b3a7c260'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _renommer(source: str, cible: str) -> None:
    op.rename_table(source, cible)
    op.execute(f"ALTER SEQUENCE {source}_id_seq RENAME TO {cible}_id_seq")
    op.execute(f"ALTER TABLE {cible} RENAME CONSTRAINT {source}_pkey TO {cible}_pkey")
    op.execute(f"ALTER INDEX ix_{source}_id RENAME TO ix_{cible}_id")
    for colonne in ["sender_id", "target_user_id"]:
        op.execute(
            f"ALTER TABLE {cible} RENAME CONSTRAINT {source}_{colonne}_fkey "
            f"TO {cible}_{colonne}_fkey"
        )


def upgrade() -> None:
    """Upgrade schema."""
    _renommer("messages", "ancien_messages")
    op.create_table(
        "messages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("enquete_id", sa.Integer(), sa.ForeignKey("enquetes.id"), nullable=False),
        sa.Column("expediteur_id", sa.Integer(), nullable=False),
        sa.Column(
            "cible", sa.Enum("tous", "niveau", "membre", name="ciblemessage"), nullable=False
        ),
        sa.Column("cible_id", sa.Integer(), nullable=True),
        sa.Column("cible_nom", sa.String(), nullable=True),
        sa.Column("titre", sa.String(), nullable=False),
        sa.Column("contenu", sa.Text(), nullable=False),
        sa.Column(
            "envoye_le", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("id", "enquete_id", name="uq_messages_id_enquete"),
        sa.ForeignKeyConstraint(
            ["expediteur_id", "enquete_id"], ["membres.id", "membres.enquete_id"],
            name="fk_messages_expediteur_enquete",
        ),
    )
    op.create_index("ix_messages_enquete_expediteur", "messages", ["enquete_id", "expediteur_id"])
    op.create_table(
        "messages_destinataires",
        sa.Column("message_id", sa.Integer(), primary_key=True),
        sa.Column("membre_id", sa.Integer(), primary_key=True),
        sa.Column("enquete_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["message_id", "enquete_id"], ["messages.id", "messages.enquete_id"],
            name="fk_destinataires_message_enquete", ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["membre_id", "enquete_id"], ["membres.id", "membres.enquete_id"],
            name="fk_destinataires_membre_enquete",
        ),
    )
    op.create_index("ix_destinataires_membre", "messages_destinataires", ["membre_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("messages_destinataires")
    op.drop_table("messages")
    op.execute("DROP TYPE ciblemessage")
    _renommer("ancien_messages", "messages")
