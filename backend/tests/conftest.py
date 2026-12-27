import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

BACKEND_DIR = Path(__file__).resolve().parents[1]
TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL", "postgresql://postgres@localhost:5433/osm_test"
)

TEST_SECRET_KEY = "cle-fictive-reservee-aux-tests-uniquement"

# Les tests effacent la base : on refuse tout ce qui n'est pas une base de test.
if not (make_url(TEST_DATABASE_URL).database or "").endswith("_test"):
    raise pytest.UsageError("Le nom de la base de TEST_DATABASE_URL doit finir par _test.")

# Défini avant tout import de l'application (load_dotenv n'écrase pas ces valeurs).
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["SECRET_KEY"] = TEST_SECRET_KEY
os.environ["SOURCE_SECRET_KEY"] = "cle-fictive-des-sources-pour-les-tests"
os.environ["ALGORITHM"] = "HS256"
os.environ["ACCESS_TOKEN_EXPIRE_MINUTES"] = "60"
os.environ["DEMO"] = ""


@pytest.fixture(scope="session")
def database():
    """Recrée le schéma de la base de test à partir des migrations."""
    # Tous les modèles, pour qu'un fichier de test puisse être lancé seul.
    import app.main  # noqa: F401

    engine = create_engine(TEST_DATABASE_URL)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        check=True,
    )
    yield engine
    engine.dispose()


@pytest.fixture
def db(database):
    from app.core.database import SessionLocal

    with database.begin() as conn:
        conn.execute(text("TRUNCATE users, enquetes, global_settings, essais_connexion RESTART IDENTITY CASCADE"))
    session = SessionLocal()
    yield session
    session.close()


@pytest.fixture
def first_user_env(monkeypatch):
    credentials = {"username": "directrice.fictive", "password": "Mot-de-passe-fictif-1"}
    monkeypatch.setenv("FIRST_USER_USERNAME", credentials["username"])
    monkeypatch.setenv("FIRST_USER_PASSWORD", credentials["password"])
    return credentials
