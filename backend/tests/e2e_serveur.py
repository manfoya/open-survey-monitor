"""
API sur une base jetable, avec des comptes fictifs, pour les tests du navigateur
(frontend/e2e). La base est effacée à chaque démarrage : son nom doit finir par _test.

    python -m tests.e2e_serveur
"""

import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

URL = make_url(
    os.getenv("E2E_DATABASE_URL", "postgresql://postgres@localhost:5433/osm_e2e_test")
)
if not (URL.database or "").endswith("_test"):
    raise SystemExit("Le nom de la base de E2E_DATABASE_URL doit finir par _test.")

os.environ["DATABASE_URL"] = URL.render_as_string(hide_password=False)
os.environ["SECRET_KEY"] = "cle-fictive-reservee-aux-tests-uniquement"
os.environ["SOURCE_SECRET_KEY"] = "cle-fictive-des-sources-pour-les-tests"
os.environ["ALGORITHM"] = "HS256"
os.environ["ACCESS_TOKEN_EXPIRE_MINUTES"] = "60"
os.environ["DEMO"] = ""


def preparer_la_base():
    serveur = create_engine(URL.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with serveur.connect() as conn:
        existe = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :nom"), {"nom": URL.database}
        ).first()
        if not existe:
            conn.execute(text(f'CREATE DATABASE "{URL.database}"'))
    base = create_engine(URL)
    with base.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=Path(__file__).resolve().parents[1], check=True,
    )


def remplir():
    # Tous les modèles doivent être chargés avant de s'en servir.
    import app.main  # noqa: F401
    from app.core.database import SessionLocal
    from app.models.enquetes import StatutEnquete
    from tests import e2e_terrain, fabriques

    with SessionLocal() as db:
        fabriques.admin(db)
        for nom in ["sans.enquete", "a.modifier"]:
            fabriques.compte(db, nom)
        alpha = fabriques.enquete(
            db, niveaux=3, statut=StatutEnquete.active, nom="Enquête Alpha"
        )
        beta = fabriques.enquete(db, nom="Enquête Beta")
        for objet in [alpha, beta]:
            for position, nom in [(1, "Directeur"), (2, "Chef d'équipe")]:
                niveau = fabriques.niveau(db, objet, position)
                niveau.nom, niveau.multi_enquetes = nom, position == 1
        fabriques.niveau(db, alpha, 3).nom = "Enquêteur"
        db.commit()
        chef_alpha = fabriques.membre(db, alpha, "principale", 1)
        chef_beta = fabriques.membre(db, beta, "principale", 1)
        chef = fabriques.membre(
            db, alpha, "chef", 2, chef_alpha,
            droits=["evaluer_soumissions", "gerer_membres", "gerer_zones", "envoyer_messages"],
        )
        fabriques.membre(db, alpha, "agent", 3, chef, droits=["collecter"])
        fabriques.membre(db, alpha, "a.desactiver", 3, chef)
        # Un autre compte, membre des deux mêmes enquêtes que « principale ».
        fabriques.membre(db, alpha, "seconde", 2, chef_alpha)
        second = fabriques.niveau(db, alpha, 2)
        second.multi_enquetes = True
        db.commit()
        fabriques.membre(db, beta, "seconde", 2, chef_beta)
        # Sans responsable principal : personne ne peut encore y être ajouté.
        fabriques.enquete(db, nom="Enquête Gamma")
        e2e_terrain.remplir(db)


if __name__ == "__main__":
    preparer_la_base()
    remplir()

    import uvicorn

    from app.main import app

    uvicorn.run(app, host="127.0.0.1", port=8001, log_level="warning")
