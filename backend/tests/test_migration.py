import subprocess
import sys

from sqlalchemy import inspect, text

from app.core.security import get_password_hash, verify_password
from app.models.users import User
from tests.conftest import BACKEND_DIR

REVISION = "a1f3c9d27b40"
PRECEDENTE = "684e78f11427"
NOUVELLES_TABLES = {
    "enquetes", "niveaux", "membres", "variables", "modalites", "soumissions", "synchros",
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

        # variables et modalites reprennent leur place : ce sont les anciennes.
        restantes = NOUVELLES_TABLES & set(inspect(database).get_table_names())
        assert restantes == {"variables", "modalites"}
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
        alembic("upgrade", "head")

    assert NOUVELLES_TABLES <= set(inspect(database).get_table_names())
