"""Suppression des tables et colonnes de l'ancienne application

Revision ID: c6f2a9d4e1b7
Revises: b1e7c4a9d250
Create Date: 2026-12-28

La migration ne détruit aucune donnée : elle s'arrête si une ancienne table a des
lignes ou si un compte a encore un rôle. Seuls les réglages globaux, remplis d'office
au démarrage, sont effacés avec leur table.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c6f2a9d4e1b7'
down_revision: Union[str, Sequence[str], None] = 'b1e7c4a9d250'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Dans l'ordre de suppression : une table avant celles qu'elle désigne.
ANCIENNES = [
    "ancien_affectations", "ancien_zones", "ancien_modalites", "ancien_variables",
    "ancien_user_quotas", "ancien_quotas", "ancien_messages", "survey_data",
]


def upgrade() -> None:
    # Rien ne doit s'écrire entre la vérification et la suppression.
    op.execute(f"LOCK TABLE users, {', '.join(ANCIENNES)} IN ACCESS EXCLUSIVE MODE")
    base = op.get_bind()
    restes = []
    for table in ANCIENNES:
        lignes = base.execute(sa.text(f"SELECT count(*) FROM {table}")).scalar()
        if lignes:
            restes.append(f"{table} : {lignes} ligne(s)")
    comptes = base.execute(sa.text("SELECT count(*) FROM users WHERE role IS NOT NULL")).scalar()
    if comptes:
        restes.append(f"users : {comptes} compte(s) avec un rôle de l'ancienne application")
    if restes:
        raise RuntimeError(
            "Migration arrêtée, rien n'a été modifié : il reste des données de l'ancienne "
            f"application ({' ; '.join(restes)}). Sauvegardez la base, puis videz ces tables "
            "ou mettez role à NULL avant de recommencer."
        )

    for table in [*ANCIENNES, "global_settings"]:
        op.drop_table(table)
    op.drop_constraint("ck_users_admin_sans_role", "users", type_="check")
    # Leurs index et la clé étrangère de chef_id partent avec les colonnes.
    for colonne in ("role", "cspro_code", "chef_id"):
        op.drop_column("users", colonne)
    op.execute("DROP TYPE roleenum")
    op.execute("DROP TYPE surveystatus")


def downgrade() -> None:
    """Recrée les tables et colonnes, vides."""
    op.execute("CREATE TYPE roleenum AS ENUM ('directeur', 'superviseur', 'controleur', 'agent')")
    op.execute("CREATE TYPE surveystatus AS ENUM ('complet', 'partiel', 'refus')")

    op.add_column("users", sa.Column("role", sa.Enum(name="roleenum", create_type=False)))
    op.add_column("users", sa.Column("cspro_code", sa.String()))
    op.add_column("users", sa.Column("chef_id", sa.Integer()))
    op.create_index("ix_users_cspro_code", "users", ["cspro_code"], unique=True)
    op.create_foreign_key("users_chef_id_fkey", "users", "users", ["chef_id"], ["id"])
    op.create_check_constraint("ck_users_admin_sans_role", "users", "NOT est_admin OR role IS NULL")

    for instruction in TABLES.split(";"):
        if instruction.strip():
            op.execute(instruction)


TABLES = """
CREATE TABLE ancien_zones (
    id serial PRIMARY KEY,
    nom_zone varchar NOT NULL,
    latitude_centrale double precision NOT NULL,
    longitude_centrale double precision NOT NULL,
    rayon_tolerance_metres integer
);
CREATE INDEX ix_ancien_zones_id ON ancien_zones (id);
CREATE INDEX ix_ancien_zones_nom_zone ON ancien_zones (nom_zone);

CREATE TABLE ancien_affectations (
    id serial PRIMARY KEY,
    controleur_id integer NOT NULL REFERENCES users (id),
    zone_id integer NOT NULL REFERENCES ancien_zones (id),
    quota_attendu integer,
    date_debut timestamp,
    date_fin timestamp,
    est_actif boolean,
    objectifs_quota json,
    CONSTRAINT uq_ancien_controleur_zone UNIQUE (controleur_id, zone_id)
);
CREATE INDEX ix_ancien_affectations_id ON ancien_affectations (id);

CREATE TABLE ancien_variables (
    id serial PRIMARY KEY,
    label varchar NOT NULL,
    slug varchar NOT NULL,
    data_type varchar NOT NULL,
    ui_config json,
    excluded_operators json,
    is_quota boolean,
    source_column varchar
);
CREATE INDEX ix_ancien_variables_id ON ancien_variables (id);
CREATE INDEX ix_ancien_variables_is_quota ON ancien_variables (is_quota);
CREATE UNIQUE INDEX ix_ancien_variables_slug ON ancien_variables (slug);

CREATE TABLE ancien_modalites (
    id serial PRIMARY KEY,
    variable_id integer NOT NULL REFERENCES ancien_variables (id),
    label varchar NOT NULL,
    value varchar NOT NULL,
    "order" integer
);
CREATE INDEX ix_ancien_modalites_id ON ancien_modalites (id);

CREATE TABLE ancien_quotas (
    id serial PRIMARY KEY,
    description varchar NOT NULL,
    is_active boolean,
    definition json NOT NULL
);
CREATE INDEX ix_ancien_quotas_id ON ancien_quotas (id);

CREATE TABLE ancien_user_quotas (
    id serial PRIMARY KEY,
    user_id integer NOT NULL REFERENCES users (id),
    quota_id integer NOT NULL REFERENCES ancien_quotas (id),
    effectif_cible integer NOT NULL,
    effectif_actuel integer NOT NULL,
    is_active boolean
);
CREATE INDEX ix_ancien_user_quotas_id ON ancien_user_quotas (id);

CREATE TABLE ancien_messages (
    id serial PRIMARY KEY,
    sender_id integer NOT NULL REFERENCES users (id),
    title varchar NOT NULL,
    content text NOT NULL,
    created_at timestamp,
    target_role varchar,
    target_user_id integer REFERENCES users (id)
);
CREATE INDEX ix_ancien_messages_id ON ancien_messages (id);

CREATE TABLE survey_data (
    id serial PRIMARY KEY,
    questionnaire_uuid varchar NOT NULL,
    agent_code varchar,
    status surveystatus,
    latitude double precision,
    longitude double precision,
    date_entretien timestamp,
    date_synchro timestamp,
    duree_minutes integer,
    user_id integer REFERENCES users (id),
    is_valid boolean,
    qc_results json,
    answers json
);
CREATE INDEX ix_survey_data_agent_code ON survey_data (agent_code);
CREATE INDEX ix_survey_data_id ON survey_data (id);
CREATE UNIQUE INDEX ix_survey_data_questionnaire_uuid ON survey_data (questionnaire_uuid);

CREATE TABLE global_settings (
    id serial PRIMARY KEY,
    heure_debut_travail time,
    heure_fin_travail time,
    jours_interdits varchar,
    tolerance_gps_metres integer,
    message_du_jour text,
    check_heure boolean,
    check_jours boolean,
    check_gps boolean,
    check_duree boolean,
    min_duree_minutes integer,
    check_vitesse boolean,
    max_enquetes_par_jour integer,
    variable_duree_start varchar,
    variable_duree_end varchar,
    variable_gps_lat varchar,
    variable_gps_lon varchar,
    variable_date_enquete varchar,
    target_table_name varchar,
    variable_heure_enquete varchar,
    variable_indicateur_partiel varchar,
    valeur_partiel varchar,
    variable_id_interne varchar,
    variable_code_agent varchar
)
"""
