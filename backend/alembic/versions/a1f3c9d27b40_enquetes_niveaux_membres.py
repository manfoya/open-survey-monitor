"""Enquetes, niveaux, membres et comptes admin

Revision ID: a1f3c9d27b40
Revises: 684e78f11427
Create Date: 2026-12-27

"""
import secrets
from typing import Sequence, Union

from alembic import op
from passlib.context import CryptContext
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'a1f3c9d27b40'
down_revision: Union[str, Sequence[str], None] = '684e78f11427'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('users', sa.Column('est_admin', sa.Boolean(), server_default='false', nullable=False))
    op.add_column('users', sa.Column('est_actif', sa.Boolean(), server_default='true', nullable=False))
    op.alter_column('users', 'role', nullable=True)
    op.create_check_constraint('ck_users_admin_sans_role', 'users', 'NOT est_admin OR role IS NULL')

    op.create_table('enquetes',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('nom', sa.String(), nullable=False),
    sa.Column('statut', sa.Enum('preparation', 'active', 'terminee', name='statutenquete'), server_default='preparation', nullable=False),
    sa.Column('fuseau_horaire', sa.String(), server_default='Africa/Porto-Novo', nullable=False),
    sa.Column('type_source', sa.Enum('cspro', 'kobo', name='typesource'), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('niveaux',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('enquete_id', sa.Integer(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('nom', sa.String(), nullable=False),
    sa.Column('droits', postgresql.ARRAY(sa.String()), server_default='{}', nullable=False),
    sa.Column('multi_enquetes', sa.Boolean(), server_default='false', nullable=False),
    sa.CheckConstraint('position BETWEEN 1 AND 5', name='ck_niveaux_position'),
    sa.ForeignKeyConstraint(['enquete_id'], ['enquetes.id']),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('enquete_id', 'position', name='uq_niveaux_enquete_position', deferrable=True, initially='DEFERRED'),
    sa.UniqueConstraint('id', 'enquete_id', name='uq_niveaux_id_enquete')
    )
    op.create_table('membres',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('enquete_id', sa.Integer(), nullable=False),
    sa.Column('niveau_id', sa.Integer(), nullable=False),
    sa.Column('chef_id', sa.Integer(), nullable=True),
    sa.Column('code_agent', sa.String(), nullable=True),
    sa.Column('retire_le', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id']),
    sa.ForeignKeyConstraint(['enquete_id'], ['enquetes.id']),
    sa.ForeignKeyConstraint(['niveau_id', 'enquete_id'], ['niveaux.id', 'niveaux.enquete_id'], name='fk_membres_niveau_enquete'),
    sa.ForeignKeyConstraint(['chef_id', 'enquete_id'], ['membres.id', 'membres.enquete_id'], name='fk_membres_chef_enquete'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('user_id', 'enquete_id', name='uq_membres_user_enquete'),
    sa.UniqueConstraint('enquete_id', 'code_agent', name='uq_membres_enquete_code_agent'),
    sa.UniqueConstraint('id', 'enquete_id', name='uq_membres_id_enquete')
    )
    op.create_index('uq_membres_responsable_actif', 'membres', ['enquete_id'], unique=True,
                    postgresql_where=sa.text('chef_id IS NULL AND retire_le IS NULL'))

    # Un membre n'est jamais un admin, et n'a pas de chef seulement au niveau 1.
    op.execute("""
        CREATE FUNCTION verifier_membre() RETURNS trigger AS $$
        DECLARE
            compte_admin boolean;
            position_niveau integer;
        BEGIN
            SELECT est_admin INTO compte_admin FROM users WHERE id = NEW.user_id FOR SHARE;
            IF compte_admin THEN
                RAISE EXCEPTION 'un compte admin ne peut pas être membre'
                    USING ERRCODE = 'check_violation';
            END IF;
            SELECT position INTO position_niveau FROM niveaux WHERE id = NEW.niveau_id;
            IF (position_niveau = 1) <> (NEW.chef_id IS NULL) THEN
                RAISE EXCEPTION 'seul le niveau 1 est sans chef'
                    USING ERRCODE = 'check_violation';
            END IF;
            RETURN NEW;
        END $$ LANGUAGE plpgsql
    """)
    op.execute("""
        CREATE TRIGGER membres_verification BEFORE INSERT OR UPDATE ON membres
        FOR EACH ROW EXECUTE FUNCTION verifier_membre()
    """)
    op.execute("""
        CREATE FUNCTION refuser_admin_membre() RETURNS trigger AS $$
        BEGIN
            IF EXISTS (SELECT 1 FROM membres WHERE user_id = NEW.id) THEN
                RAISE EXCEPTION 'un membre ne peut pas devenir admin'
                    USING ERRCODE = 'check_violation';
            END IF;
            RETURN NEW;
        END $$ LANGUAGE plpgsql
    """)
    op.execute("""
        CREATE TRIGGER users_admin_non_membre BEFORE UPDATE OF est_admin ON users
        FOR EACH ROW WHEN (NEW.est_admin) EXECUTE FUNCTION refuser_admin_membre()
    """)


def downgrade() -> None:
    """Downgrade schema."""
    # Sans est_actif, seul un mot de passe inconnu de tous garde un compte bloqué.
    inutilisable = CryptContext(schemes=["bcrypt"]).hash(secrets.token_hex(32))
    op.execute(
        sa.text("UPDATE users SET password_hash = :hash WHERE NOT est_actif")
        .bindparams(hash=inutilisable)
    )

    op.execute("DROP TRIGGER users_admin_non_membre ON users")
    op.execute("DROP FUNCTION refuser_admin_membre()")
    op.drop_table('membres')
    op.execute("DROP FUNCTION verifier_membre()")
    op.drop_table('niveaux')
    op.drop_table('enquetes')
    op.execute("DROP TYPE statutenquete")
    op.execute("DROP TYPE typesource")

    op.drop_constraint('ck_users_admin_sans_role', 'users', type_='check')
    op.execute("UPDATE users SET role = 'directeur' WHERE role IS NULL AND est_admin")
    op.execute("UPDATE users SET role = 'agent' WHERE role IS NULL")
    op.alter_column('users', 'role', nullable=False)
    op.drop_column('users', 'est_actif')
    op.drop_column('users', 'est_admin')
