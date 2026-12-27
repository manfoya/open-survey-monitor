import json

import pytest
from fastapi.testclient import TestClient

from app.core.secret_source import dechiffrer
from app.main import app
from app.models.enquetes import Enquete, StatutEnquete
from tests.fabriques import ADMIN_URL, admin, enquete, entetes, membre, url
from tests.test_secret_key import import_app

client = TestClient(app)
SECRET = {"username": "lecteur.fictif", "password": "secret-fictif-de-la-source"}
REGLAGE = {"config": {"adresse": "https://source.exemple"}, "secret": SECRET}


@pytest.fixture
def base(db):
    objet = enquete(db)
    chef = membre(db, objet, "principale.fictive", 1)
    return objet, chef, admin(db)


def adresse(objet):
    return f"{ADMIN_URL}/{objet.id}/source"


def test_secret_is_stored_encrypted_and_never_returned(db, base):
    objet, chef, moi = base

    reponses = [
        client.put(adresse(objet), headers=entetes(moi), json=REGLAGE),
        client.get(adresse(objet), headers=entetes(moi)),
        client.get(f"{ADMIN_URL}/{objet.id}", headers=entetes(moi)),
        client.get(ADMIN_URL, headers=entetes(moi)),
        client.get(url(objet), headers=entetes(chef.user)),
    ]

    assert all(r.status_code == 200 for r in reponses)
    assert reponses[1].json()["secret_defini"] is True
    assert not any(SECRET["password"] in r.text for r in reponses)
    assert "source.exemple" not in reponses[-1].text
    db.expire_all()
    chiffre = db.get(Enquete, objet.id).secret_source
    assert SECRET["password"] not in chiffre
    assert dechiffrer(chiffre) == SECRET


def test_secret_is_kept_when_the_config_does_not_change(db, base):
    objet, _, moi = base
    client.put(adresse(objet), headers=entetes(moi), json=REGLAGE)

    reponse = client.put(adresse(objet), headers=entetes(moi), json={"config": REGLAGE["config"]})

    assert reponse.status_code == 200
    db.expire_all()
    assert dechiffrer(db.get(Enquete, objet.id).secret_source) == SECRET


def test_changing_the_config_requires_the_secret_again(db, base):
    objet, _, moi = base
    client.put(adresse(objet), headers=entetes(moi), json=REGLAGE)
    nouvelle = {"adresse": "https://autre.exemple"}

    refus = client.put(adresse(objet), headers=entetes(moi), json={"config": nouvelle})

    assert refus.status_code == 400
    assert client.get(adresse(objet), headers=entetes(moi)).json()["config"] == REGLAGE["config"]
    accepte = client.put(
        adresse(objet), headers=entetes(moi), json={"config": nouvelle, "secret": SECRET}
    )
    assert accepte.json()["config"] == nouvelle


def test_refused_secret_is_not_echoed(base):
    objet, _, moi = base
    donnees = {"config": {}, "secret": {"password": [SECRET["password"]]}}

    reponse = client.put(adresse(objet), headers=entetes(moi), json=donnees)

    assert reponse.status_code == 422
    assert SECRET["password"] not in reponse.text


def test_only_the_admin_sets_the_source(base):
    objet, chef, _ = base

    assert client.get(adresse(objet), headers=entetes(chef.user)).status_code == 403
    assert client.put(adresse(objet), headers=entetes(chef.user), json=REGLAGE).status_code == 403


def test_source_of_a_finished_survey_is_read_only(db, base):
    moi = base[2]
    objet = enquete(db, statut=StatutEnquete.terminee)

    assert client.put(adresse(objet), headers=entetes(moi), json=REGLAGE).status_code == 409


@pytest.mark.parametrize("cle", [None, "", "x" * 31, "cle-fictive-reservee-aux-tests-uniquement"],
                         ids=["absente", "vide", "courte", "identique"])
def test_backend_refuses_to_start_without_its_own_source_key(monkeypatch, cle):
    if cle is None:
        monkeypatch.delenv("SOURCE_SECRET_KEY")
    else:
        monkeypatch.setenv("SOURCE_SECRET_KEY", cle)

    resultat = import_app("cle-fictive-reservee-aux-tests-uniquement")

    assert resultat.returncode != 0
    assert "SOURCE_SECRET_KEY est obligatoire" in resultat.stderr
