"""Variables, soumissions, synchros et réglages de la source

Revision ID: c5a7b9d03e12
Revises: b2d4e8f61a90
Create Date: 2026-12-27

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'c5a7b9d03e12'
down_revision: Union[str, Sequence[str], None] = 'b2d4e8f61a90'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _compteur(nom):
    return sa.Column(nom, sa.Integer(), server_default='0', nullable=False)


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('enquetes', sa.Column('config_source', postgresql.JSONB(), nullable=True))
    op.add_column('enquetes', sa.Column('secret_source', sa.Text(), nullable=True))
    op.add_column('enquetes', sa.Column('synchro_intervalle_minutes', sa.Integer(), nullable=True))
    op.create_check_constraint('ck_enquetes_intervalle', 'enquetes', 'synchro_intervalle_minutes >= 15')

    op.create_table('variables',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('enquete_id', sa.Integer(), nullable=False),
    sa.Column('nom_source', sa.String(), nullable=False),
    sa.Column('libelle', sa.String(), nullable=False),
    sa.Column('type', sa.String(), nullable=False),
    sa.Column('fonction', sa.String(), nullable=True),
    sa.Column('format_date', sa.String(), nullable=True),
    sa.Column('valeurs_statut', postgresql.JSONB(), nullable=True),
    sa.Column('absente_de_la_source', sa.Boolean(), server_default='false', nullable=False),
    sa.ForeignKeyConstraint(['enquete_id'], ['enquetes.id']),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('enquete_id', 'nom_source', name='uq_variables_enquete_nom')
    )
    op.create_index('uq_variables_enquete_fonction', 'variables', ['enquete_id', 'fonction'],
                    unique=True, postgresql_where=sa.text('fonction IS NOT NULL'))
    op.create_table('modalites',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('variable_id', sa.Integer(), nullable=False),
    sa.Column('valeur', sa.String(), nullable=False),
    sa.Column('libelle', sa.String(), nullable=False),
    sa.Column('ordre', sa.Integer(), server_default='0', nullable=False),
    sa.ForeignKeyConstraint(['variable_id'], ['variables.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('variable_id', 'valeur', name='uq_modalites_variable_valeur')
    )
    op.create_table('soumissions',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('enquete_id', sa.Integer(), nullable=False),
    sa.Column('id_source', sa.String(), nullable=False),
    sa.Column('membre_id', sa.Integer(), nullable=True),
    sa.Column('code_agent', sa.String(), nullable=True),
    sa.Column('statut', sa.Enum('complet', 'partiel', 'refus', name='statutsoumission'), nullable=True),
    sa.Column('debut', sa.DateTime(timezone=True), nullable=True),
    sa.Column('fin', sa.DateTime(timezone=True), nullable=True),
    sa.Column('date_entretien', sa.Date(), nullable=True),
    sa.Column('latitude', sa.Float(), nullable=True),
    sa.Column('longitude', sa.Float(), nullable=True),
    sa.Column('reponses', postgresql.JSONB(), nullable=False),
    sa.Column('supprimee_le', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['enquete_id'], ['enquetes.id']),
    sa.ForeignKeyConstraint(['membre_id', 'enquete_id'], ['membres.id', 'membres.enquete_id'], name='fk_soumissions_membre_enquete'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('enquete_id', 'id_source', name='uq_soumissions_enquete_source')
    )
    op.create_index('ix_soumissions_enquete_membre', 'soumissions', ['enquete_id', 'membre_id'])
    op.create_index('ix_soumissions_enquete_code', 'soumissions', ['enquete_id', 'code_agent'])
    op.create_table('synchros',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('enquete_id', sa.Integer(), nullable=False),
    sa.Column('origine', sa.Enum('manuelle', 'planifiee', name='originesynchro'), nullable=False),
    sa.Column('etat', sa.Enum('en_attente', 'en_cours', 'reussie', 'echec', name='etatsynchro'), server_default='en_attente', nullable=False),
    sa.Column('demandee_le', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.Column('demandee_par', sa.Integer(), nullable=True),
    sa.Column('debut', sa.DateTime(timezone=True), nullable=True),
    sa.Column('fin', sa.DateTime(timezone=True), nullable=True),
    _compteur('lues'), _compteur('ajoutees'), _compteur('modifiees'), _compteur('supprimees'),
    _compteur('statuts_non_declares'), _compteur('codes_inconnus'),
    _compteur('dates_illisibles'), _compteur('gps_illisibles'),
    sa.Column('erreur', sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(['enquete_id'], ['enquetes.id']),
    sa.ForeignKeyConstraint(['demandee_par'], ['users.id']),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('uq_synchros_enquete_active', 'synchros', ['enquete_id'], unique=True,
                    postgresql_where=sa.text("etat IN ('en_attente', 'en_cours')"))


def downgrade() -> None:
    """Downgrade schema."""
    for table in ['synchros', 'soumissions', 'modalites', 'variables']:
        op.drop_table(table)
    for type_enum in ['etatsynchro', 'originesynchro', 'statutsoumission']:
        op.execute(f"DROP TYPE {type_enum}")
    op.drop_constraint('ck_enquetes_intervalle', 'enquetes', type_='check')
    op.drop_column('enquetes', 'synchro_intervalle_minutes')
    op.drop_column('enquetes', 'secret_source')
    op.drop_column('enquetes', 'config_source')
