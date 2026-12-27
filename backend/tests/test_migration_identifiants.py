import subprocess
import sys

from sqlalchemy import text

from tests.conftest import BACKEND_DIR
from tests.fabriques import compte
from tests.test_migration import alembic

AVANT = "a3d8b6c4e172"


def inserer(database, *noms):
    with database.begin() as conn:
        for nom in noms:
            conn.execute(
                text("INSERT INTO users (username, password_hash) VALUES (:nom, 'x')"),
                {"nom": nom},
            )


def noms(database):
    with database.connect() as conn:
        return conn.scalars(text("SELECT username FROM users ORDER BY id")).all()


def test_the_migration_stops_on_identifiers_differing_only_by_case(db, database):
    db.close()
    try:
        alembic("downgrade", AVANT)
        inserer(database, "Agent.Fictif", "agent.fictif")

        essai = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=BACKEND_DIR, capture_output=True, text=True,
        )

        assert essai.returncode != 0
        assert "Agent.Fictif et agent.fictif" in essai.stderr
        assert noms(database) == ["Agent.Fictif", "agent.fictif"]
    finally:
        with database.begin() as conn:
            conn.execute(text("DELETE FROM users"))
        alembic("upgrade", "head")


def test_the_migration_lowercases_and_keeps_existing_admins(db, database):
    compte(db, "autre.fictif")
    db.close()
    try:
        alembic("downgrade", AVANT)
        inserer(database, "Ancien.FICTIF", "Élodie")
        with database.begin() as conn:
            conn.execute(text("UPDATE users SET est_admin = true WHERE username = 'Élodie'"))
    finally:
        alembic("upgrade", "head")

    assert noms(database) == ["autre.fictif", "ancien.fictif", "élodie"]
    with database.connect() as conn:
        assert conn.scalars(
            text("SELECT username FROM users WHERE anterieur_historique")
        ).all() == ["élodie"]
