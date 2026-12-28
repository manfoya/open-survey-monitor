"""Chacun change son propre mot de passe."""

import pytest
from fastapi.testclient import TestClient

from app.core.security import get_password_hash, verify_password
from app.main import app
from app.models.admin import TraceAdmin
from tests.fabriques import admin, compte, entetes

client = TestClient(app)

URL = "/api/v1/auth/mot-de-passe"
ACTUEL = "Mot-de-passe-actuel-1"
NOUVEAU = "Mot-de-passe-nouveau-2"


def personne(db, **champs):
    return compte(
        db, "personne.fictive", password_hash=get_password_hash(ACTUEL), **champs
    )


def connecter(nom, mot_de_passe):
    return client.post("/api/v1/auth/login", data={"username": nom, "password": mot_de_passe})


def session(nom):
    jeton = connecter(nom, ACTUEL).json()["access_token"]
    return {"Authorization": f"Bearer {jeton}"}


def changer(headers, actuel=ACTUEL, nouveau=NOUVEAU):
    return client.post(URL, headers=headers, json={"actuel": actuel, "nouveau": nouveau})


def suite(headers):
    return client.get("/api/v1/auth/moi", headers=headers).status_code


@pytest.mark.parametrize("champs", [{"est_admin": True}, {}], ids=["admin", "sans-enquete"])
def test_the_other_sessions_are_closed_and_this_one_goes_on(db, champs):
    personne(db, **champs)
    ici, ailleurs = session("personne.fictive"), session("personne.fictive")

    reponse = changer(ici)

    assert reponse.status_code == 200
    assert suite({"Authorization": f"Bearer {reponse.json()['access_token']}"}) == 200
    assert (suite(ici), suite(ailleurs)) == (401, 401)
    assert connecter("personne.fictive", ACTUEL).status_code == 401
    assert connecter("personne.fictive", NOUVEAU).status_code == 200
    traces = [(t.action, t.acteur, t.compte, t.detail) for t in db.query(TraceAdmin)]
    attendues = [("Mot de passe changé", "personne.fictive", "personne.fictive", None)]
    assert traces == (attendues if champs else [])


def test_the_current_password_is_required(db):
    cible = personne(db)
    headers = session("personne.fictive")

    reponse = changer(headers, actuel="Faux-mot-de-passe")

    assert reponse.status_code == 400
    assert suite(headers) == 200
    db.refresh(cible)
    assert verify_password(ACTUEL, cible.password_hash)


@pytest.mark.parametrize("nouveau", ["a" * 7, "a" * 73, " " * 8])
def test_the_new_password_follows_the_rules_and_is_not_echoed(db, nouveau):
    personne(db)

    reponse = changer(session("personne.fictive"), nouveau=nouveau)

    assert reponse.status_code == 422
    assert ACTUEL not in reponse.text and nouveau not in reponse.text


def test_failed_tries_slow_down_as_at_sign_in(db):
    personne(db)
    headers = session("personne.fictive")

    codes = [changer(headers, actuel="Faux-mot-de-passe").status_code for _ in range(6)]

    assert codes == [400] * 5 + [429]
    # Même compteur que la connexion, et le bon mot de passe attend aussi.
    assert changer(headers).status_code == 429
    assert connecter("personne.fictive", ACTUEL).status_code == 429


def test_nobody_is_signed_in(db):
    assert client.post(URL, json={"actuel": ACTUEL, "nouveau": NOUVEAU}).status_code == 401


def test_the_demonstration_refuses(db, monkeypatch):
    user = admin(db)
    headers = entetes(user)
    monkeypatch.setenv("DEMO", "1")

    reponse = changer(headers)

    assert reponse.status_code == 403
    assert reponse.json()["detail"] == "Démonstration : rien n'est enregistré."
