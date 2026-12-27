"""Regles, controles, evaluations, zones, affectations et droit rejeter_valides

Revision ID: a7c2e9f13b64
Revises: f4a1d6e85c29
Create Date: 2026-12-27

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'a7c2e9f13b64'
down_revision: Union[str, Sequence[str], None] = 'f4a1d6e85c29'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Le niveau 1 a tous les droits, y compris le nouveau.
    op.execute(
        "UPDATE niveaux SET droits = array_append(droits, 'rejeter_valides') "
        "WHERE position = 1 AND NOT 'rejeter_valides' = ANY(droits)"
    )

    validite = sa.Enum('valide', 'invalide', 'a_evaluer', name='validite')
    validite.create(op.get_bind(), checkfirst=False)
    op.add_column('soumissions', sa.Column('validite', validite, nullable=True))
    op.add_column('soumissions', sa.Column('reponses_changees_depuis_rejet', sa.Boolean(), server_default='false', nullable=False))

    op.create_table('regles',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('enquete_id', sa.Integer(), nullable=False),
    sa.Column('type', sa.String(), nullable=False),
    sa.Column('active', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('parametres', postgresql.JSONB(), server_default='{}', nullable=False),
    sa.ForeignKeyConstraint(['enquete_id'], ['enquetes.id']),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('enquete_id', 'type', name='uq_regles_enquete_type')
    )
    op.create_table('controles',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('soumission_id', sa.Integer(), nullable=False),
    sa.Column('type_regle', sa.String(), nullable=False),
    sa.Column('resultat', sa.Enum('reussi', 'echoue', 'a_evaluer', name='resultat'), nullable=False),
    sa.Column('valeur', postgresql.JSONB(), nullable=True),
    sa.ForeignKeyConstraint(['soumission_id'], ['soumissions.id']),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('soumission_id', 'type_regle', name='uq_controles_soumission_regle')
    )
    op.create_table('evaluations',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('soumission_id', sa.Integer(), nullable=False),
    sa.Column('membre_id', sa.Integer(), nullable=False),
    sa.Column('decision', sa.Enum('validee', 'rejetee', name='decision'), nullable=False),
    sa.Column('motif', sa.Text(), nullable=True),
    sa.Column('decide_le', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.Column('problemes', postgresql.JSONB(), nullable=False),
    sa.Column('reponses_empreinte', sa.String(), nullable=False),
    sa.ForeignKeyConstraint(['soumission_id'], ['soumissions.id']),
    sa.ForeignKeyConstraint(['membre_id'], ['membres.id']),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_evaluations_soumission', 'evaluations', ['soumission_id'])
    op.create_table('zones',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('enquete_id', sa.Integer(), nullable=False),
    sa.Column('nom', sa.String(), nullable=False),
    sa.Column('latitude', sa.Float(), nullable=False),
    sa.Column('longitude', sa.Float(), nullable=False),
    sa.Column('rayon_metres', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['enquete_id'], ['enquetes.id']),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('id', 'enquete_id', name='uq_zones_id_enquete')
    )
    op.create_table('affectations',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('enquete_id', sa.Integer(), nullable=False),
    sa.Column('zone_id', sa.Integer(), nullable=False),
    sa.Column('membre_id', sa.Integer(), nullable=False),
    sa.Column('date_debut', sa.Date(), nullable=True),
    sa.Column('date_fin', sa.Date(), nullable=True),
    sa.Column('est_active', sa.Boolean(), server_default='true', nullable=False),
    sa.ForeignKeyConstraint(['zone_id', 'enquete_id'], ['zones.id', 'zones.enquete_id'], name='fk_affectations_zone_enquete'),
    sa.ForeignKeyConstraint(['membre_id', 'enquete_id'], ['membres.id', 'membres.enquete_id'], name='fk_affectations_membre_enquete'),
    sa.PrimaryKeyConstraint('id')
    )


def downgrade() -> None:
    """Downgrade schema."""
    for table in ['affectations', 'zones', 'evaluations', 'controles', 'regles']:
        op.drop_table(table)
    op.drop_column('soumissions', 'reponses_changees_depuis_rejet')
    op.drop_column('soumissions', 'validite')
    for type_enum in ['decision', 'resultat', 'validite']:
        op.execute(f"DROP TYPE {type_enum}")
    op.execute("UPDATE niveaux SET droits = array_remove(droits, 'rejeter_valides')")
