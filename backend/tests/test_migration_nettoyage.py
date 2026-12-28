import subprocess
import sys

import pytest
from sqlalchemy import inspect, text

from tests.conftest import BACKEND_DIR
from tests.fabriques import compte
from tests.test_migration import AVANT_NETTOYAGE, alembic

SUPPRIMEES = {
    "ancien_affectations", "ancien_zones", "ancien_modalites", "ancien_variables",
    "ancien_user_quotas", "ancien_quotas", "ancien_messages", "survey_data", "global_settings",
}
COLONNES = {"role", "cspro_code", "chef_id"}


def etat(database):
    inspecteur = inspect(database)
    colonnes = {c["name"] for c in inspecteur.get_columns("users")}
    return SUPPRIMEES & set(inspecteur.get_table_names()), COLONNES & colonnes


def monter():
    return subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR, capture_output=True, text=True,
    )


@pytest.fixture
def ancienne_base(db, database):
    """La base telle qu'avant le nettoyage, avec un compte sans rôle."""
    compte(db, "compte.fictif")
    db.close()
    alembic("downgrade", AVANT_NETTOYAGE)
    try:
        yield database
    finally:
        with database.begin() as conn:
            tables, colonnes = etat(database)
            for table in sorted(tables, key=lambda nom: nom == "ancien_zones"):
                conn.execute(text(f"TRUNCATE {table} CASCADE"))
            if "role" in colonnes:
                conn.execute(text("UPDATE users SET role = NULL"))
        alembic("upgrade", "head")


def test_going_back_recreates_empty_tables_and_columns(ancienne_base):
    assert etat(ancienne_base) == (SUPPRIMEES, COLONNES)
    with ancienne_base.connect() as conn:
        for table in SUPPRIMEES:
            assert conn.execute(text(f"SELECT count(*) FROM {table}")).scalar() == 0
        assert conn.execute(text("SELECT username, role, chef_id FROM users")).one() == (
            "compte.fictif", None, None
        )


def test_the_global_settings_do_not_block(ancienne_base):
    with ancienne_base.begin() as conn:
        conn.execute(text("INSERT INTO global_settings (id) VALUES (1)"))

    resultat = monter()

    assert resultat.returncode == 0, resultat.stderr
    assert etat(ancienne_base) == (set(), set())


@pytest.mark.parametrize("instruction, reste", [
    ("INSERT INTO survey_data (questionnaire_uuid) VALUES ('fictif')", "survey_data : 1 ligne"),
    ("INSERT INTO ancien_zones (nom_zone, latitude_centrale, longitude_centrale) "
     "VALUES ('Fictive', 0, 0)", "ancien_zones : 1 ligne"),
    ("UPDATE users SET role = 'agent'", "users : 1 compte(s) avec un rôle"),
])
def test_old_data_stops_the_migration_and_nothing_changes(ancienne_base, instruction, reste):
    with ancienne_base.begin() as conn:
        conn.execute(text(instruction))

    resultat = monter()

    assert resultat.returncode != 0
    assert "Migration arrêtée" in resultat.stderr and reste in resultat.stderr
    assert etat(ancienne_base) == (SUPPRIMEES, COLONNES)
