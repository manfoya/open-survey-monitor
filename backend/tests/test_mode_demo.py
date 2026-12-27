"""Mode démonstration (DEMO=1) : démarrage, entrée par un rôle, lecture seule."""

import os
import re
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from app.core.demo import RIEN_ENREGISTRE, ROLES
from app.main import app
from app.models.enquetes import TOUS_LES_DROITS
from app.models.messages_enquetes import MessageEnquete
from tests import fabriques
from tests.conftest import BACKEND_DIR
from tests.fabriques import routes
from tests.test_secret_key import IMPORT_APP

client = TestClient(app)
ENTREE = "/api/v1/auth/demo"


@pytest.fixture
def demo(monkeypatch):
    monkeypatch.setenv("DEMO", "1")


def demarrer(base, demo):
    adresse = f"postgresql://postgres@localhost:1/{base}"
    return subprocess.run(
        [sys.executable, "-c", IMPORT_APP], cwd=BACKEND_DIR, capture_output=True, text=True,
        env={**os.environ, "DATABASE_URL": adresse, "DEMO": demo},
    )


@pytest.mark.parametrize("base", ["open_survey_monitor", "osm_demo_2", "demo"])
def test_the_api_refuses_to_start_on_another_base(base):
    resultat = demarrer(base, "1")

    assert resultat.returncode != 0
    assert "doit finir par _demo" in resultat.stderr


@pytest.mark.parametrize("base, demo", [("osm_demo", "1"), ("open_survey_monitor", ""),
                                        ("open_survey_monitor", "0")])
def test_the_api_starts_on_its_base_or_outside_demo(base, demo):
    resultat = demarrer(base, demo)

    assert resultat.returncode == 0, resultat.stderr


def test_outside_demo_no_role_opens_a_session(db):
    fabriques.compte(db, ROLES["agent"])

    assert client.get(ENTREE).json() == {"active": False}
    for corps in [{"role": "agent"}, {"role": "admin"}, {}]:
        assert client.post(ENTREE, json=corps).status_code == 404


def test_each_role_opens_a_session(db, demo):
    assert client.get(ENTREE).json() == {"active": True}
    for role, identifiant in ROLES.items():
        fabriques.compte(db, identifiant)
        reponse = client.post(ENTREE, json={"role": role})
        assert reponse.status_code == 200
        jeton = {"Authorization": f"Bearer {reponse.json()['access_token']}"}
        moi = client.get("/api/v1/auth/moi", headers=jeton).json()
        assert (moi["username"], moi["est_admin"]) == (identifiant, False)


@pytest.mark.parametrize("role", ["admin", "administrateur", "admin.fictif", "adjovi", ""])
def test_no_other_role_and_never_an_admin(db, demo, role):
    fabriques.admin(db)
    fabriques.compte(db, "adjovi")

    assert client.post(ENTREE, json={"role": role}).status_code == 400


@pytest.mark.parametrize("champs", [None, {"est_admin": True}, {"est_actif": False}])
def test_a_character_missing_admin_or_inactive_opens_nothing(db, demo, champs):
    if champs:
        fabriques.compte(db, ROLES["agent"], **champs)

    assert client.post(ENTREE, json={"role": "agent"}).status_code == 503


def test_no_password_opens_a_session(db, demo):
    fabriques.admin(db)

    reponse = client.post(
        "/api/v1/auth/login",
        data={"username": "admin.fictif", "password": fabriques.MOT_DE_PASSE},
    )

    assert reponse.status_code == 403
    assert reponse.json()["detail"] == RIEN_ENREGISTRE


def test_every_write_route_is_refused_before_it_runs(demo):
    """Sans jeton : le blocage vient avant toute route, donc vaut pour tous les comptes."""
    essais = 0
    for methode, chemin in routes(app.router):
        if methode in ("GET", "HEAD", "OPTIONS") or (methode, chemin) == ("POST", ENTREE):
            continue
        reponse = client.request(methode, re.sub(r"{.*?}", "1", chemin))
        assert reponse.status_code == 403, (methode, chemin)
        assert reponse.json()["detail"] == RIEN_ENREGISTRE
        essais += 1
    assert essais > 50


def test_other_methods_on_the_entry_are_refused(demo):
    for methode in ["PUT", "PATCH", "DELETE"]:
        assert client.request(methode, ENTREE).status_code == 403


def test_a_refusal_keeps_its_cors_headers(demo):
    reponse = client.post("/api/v1/auth/login", headers={"Origin": "http://localhost:3000"})

    assert reponse.status_code == 403
    assert reponse.headers["access-control-allow-origin"] == "http://localhost:3000"


def test_the_survey_is_read_but_not_changed(db, demo):
    objet = fabriques.enquete(db)
    chef = fabriques.membre(db, objet, ROLES["directeur"], 1, droits=TOUS_LES_DROITS)
    jeton = fabriques.entetes(chef.user)

    assert client.get(fabriques.url(objet, "/soumissions"), headers=jeton).status_code == 200
    for reponse in [
        client.get(fabriques.url(objet, "/soumissions/export.xlsx"), headers=jeton),
        client.post(
            fabriques.url(objet, "/messages"), headers=jeton,
            json={"cible": "tous", "titre": "Bonjour", "contenu": "Bonjour"},
        ),
    ]:
        assert (reponse.status_code, reponse.json()["detail"]) == (403, RIEN_ENREGISTRE)
    assert db.query(MessageEnquete).count() == 0
