import subprocess
import sys

from sqlalchemy import inspect, text

from app.core.security import get_password_hash, verify_password
from app.models.users import User
from tests.conftest import BACKEND_DIR

REVISION = "a1f3c9d27b40"
PRECEDENTE = "684e78f11427"
# Dernière révision qui a encore les tables de l'ancienne application.
AVANT_NETTOYAGE = "b1e7c4a9d250"
NOUVELLES_TABLES = {
    "enquetes", "niveaux", "membres", "variables", "modalites", "soumissions", "synchros",
    "regles", "controles", "evaluations", "zones", "affectations", "quotas", "objectifs_quota",
}


def alembic(*args):
    subprocess.run([sys.executable, "-m", "alembic", *args], cwd=BACKEND_DIR, check=True)


def test_migration_down_and_up(db, database):
    mot_de_passe = "Mot-de-passe-fictif-1"
    empreinte = get_password_hash(mot_de_passe)
    db.add_all([
        User(username="admin.fictif", password_hash=empreinte, est_admin=True),
        User(username="actif.fictif", password_hash=empreinte),
        User(username="inactif.fictif", password_hash=empreinte, est_actif=False),
    ])
    db.commit()
    db.close()

    try:
        alembic("downgrade", PRECEDENTE)

        # variables, modalites, zones et quotas reprennent leur place : ce sont les anciennes.
        restantes = NOUVELLES_TABLES & set(inspect(database).get_table_names())
        assert restantes == {"variables", "modalites", "zones", "affectations", "quotas"}
        assert "slug" in {c["name"] for c in inspect(database).get_columns("variables")}
        with database.connect() as conn:
            comptes = {
                ligne.username: ligne
                for ligne in conn.execute(text("SELECT username, role, password_hash FROM users"))
            }
        assert comptes["admin.fictif"].role == "directeur"
        assert comptes["actif.fictif"].role == "agent"
        assert verify_password(mot_de_passe, comptes["actif.fictif"].password_hash)
        # Le compte inactif reste bloqué.
        assert not verify_password(mot_de_passe, comptes["inactif.fictif"].password_hash)
    finally:
        alembic("upgrade", AVANT_NETTOYAGE)
        with database.begin() as conn:
            conn.execute(text("UPDATE users SET role = NULL"))
        alembic("upgrade", "head")

    assert NOUVELLES_TABLES <= set(inspect(database).get_table_names())


def test_the_new_right_is_given_to_existing_first_levels(db, database):
    with database.begin() as conn:
        conn.execute(text("INSERT INTO enquetes (id, nom, type_source) VALUES (900, 'f', 'cspro')"))
    try:
        alembic("downgrade", "f4a1d6e85c29")
        with database.begin() as conn:
            conn.execute(text(
                "INSERT INTO niveaux (id, enquete_id, position, nom, droits) VALUES "
                "(900, 900, 1, 'a', '{collecter}'), (901, 900, 2, 'b', '{collecter}')"
            ))
    finally:
        alembic("upgrade", "head")

    with database.connect() as conn:
        droits = dict(conn.execute(text("SELECT position, droits FROM niveaux")).all())
    assert "rejeter_valides" in droits[1]
    assert droits[2] == ["collecter"]
