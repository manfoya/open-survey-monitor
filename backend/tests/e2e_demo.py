"""
API en démonstration (DEMO=1), pour les parcours du navigateur (frontend/e2e-demo). La
base est vidée à chaque démarrage : son nom doit finir par _e2e_demo.

    python -m tests.e2e_demo
"""

import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

URL = make_url(
    os.getenv("E2E_DEMO_DATABASE_URL", "postgresql://postgres@localhost:5433/osm_e2e_demo")
)
if not (URL.database or "").endswith("_e2e_demo"):
    raise SystemExit("Le nom de la base de E2E_DEMO_DATABASE_URL doit finir par _e2e_demo.")

os.environ.update(
    DATABASE_URL=URL.render_as_string(hide_password=False),
    SECRET_KEY="cle-fictive-reservee-aux-tests-uniquement",
    SOURCE_SECRET_KEY="cle-fictive-des-sources-pour-les-tests",
    ALGORITHM="HS256",
    ACCESS_TOKEN_EXPIRE_MINUTES="60",
    DEMO="1",
)
BACKEND = Path(__file__).resolve().parents[1]


def creer_la_base():
    serveur = create_engine(URL.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with serveur.connect() as conn:
        existe = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :nom"), {"nom": URL.database}
        ).first()
        if not existe:
            conn.execute(text(f'CREATE DATABASE "{URL.database}"'))


if __name__ == "__main__":
    creer_la_base()
    # Les mêmes commandes que l'installation (docker-compose.demo.yml).
    for commande in [["alembic", "upgrade", "head"], ["app.demo", "--recommencer"]]:
        subprocess.run([sys.executable, "-m", *commande], cwd=BACKEND, check=True)

    import uvicorn

    from app.main import app

    uvicorn.run(app, host="127.0.0.1", port=8002, log_level="warning")
