"""Renommer les anciennes tables de quotas, créer quotas et objectifs_quota

Revision ID: b9d4f7a1c2e8
Revises: a7c2e9f13b64
Create Date: 2026-12-27

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'b9d4f7a1c2e8'
down_revision: Union[str, Sequence[str], None] = 'a7c2e9f13b64'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _renommer(ancien_prefixe: str, nouveau_prefixe: str) -> None:
    # Les noms des index et contraintes sont libérés pour les nouvelles tables.
    for table in ["quotas", "user_quotas"]:
        source, cible = f"{ancien_prefixe}{table}", f"{nouveau_prefixe}{table}"
        op.rename_table(source, cible)
        op.execute(f"ALTER SEQUENCE {source}_id_seq RENAME TO {cible}_id_seq")
        op.execute(f"ALTER TABLE {cible} RENAME CONSTRAINT {source}_pkey TO {cible}_pkey")
        op.execute(f"ALTER INDEX ix_{source}_id RENAME TO ix_{cible}_id")
    table = f"{nouveau_prefixe}user_quotas"
    for suffixe in ["quota_id_fkey", "user_id_fkey"]:
        op.execute(
            f"ALTER TABLE {table} RENAME CONSTRAINT {ancien_prefixe}user_quotas_{suffixe} "
            f"TO {table}_{suffixe}"
        )


def upgrade() -> None:
    """Upgrade schema."""
    _renommer("", "ancien_")
    op.create_table('quotas',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('enquete_id', sa.Integer(), nullable=False),
    sa.Column('description', sa.String(), nullable=False),
    sa.Column('definition', postgresql.JSONB(), nullable=False),
    sa.Column('est_actif', sa.Boolean(), server_default='true', nullable=False),
    sa.ForeignKeyConstraint(['enquete_id'], ['enquetes.id']),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('id', 'enquete_id', name='uq_quotas_id_enquete')
    )
    op.create_table('objectifs_quota',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('enquete_id', sa.Integer(), nullable=False),
    sa.Column('quota_id', sa.Integer(), nullable=False),
    sa.Column('membre_id', sa.Integer(), nullable=False),
    sa.Column('cible', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['quota_id', 'enquete_id'], ['quotas.id', 'quotas.enquete_id'], name='fk_objectifs_quota_enquete'),
    sa.ForeignKeyConstraint(['membre_id', 'enquete_id'], ['membres.id', 'membres.enquete_id'], name='fk_objectifs_membre_enquete'),
    sa.CheckConstraint('cible >= 0', name='ck_objectifs_cible'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('quota_id', 'membre_id', name='uq_objectifs_quota_membre')
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('objectifs_quota')
    op.drop_table('quotas')
    _renommer("ancien_", "")
