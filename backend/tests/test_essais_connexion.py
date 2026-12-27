from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.admin import EssaiConnexion
from app.services import connexion
from tests.fabriques import MOT_DE_PASSE, compte

client = TestClient(app)


def essayer(identifiant="agent.fictif", mot_de_passe="faux-mot-de-passe", **champs):
    return client.post(
        "/api/v1/auth/login",
        data={"username": identifiant, "password": mot_de_passe, **champs},
    )


def rater(identifiant="agent.fictif"):
    for _ in range(connexion.ESSAIS_LIBRES):
        assert essayer(identifiant).status_code == 401


def laisser_passer(db, duree):
    for essai in db.query(EssaiConnexion):
        essai.dernier_le -= duree
        if essai.attendre_jusqu_a:
            essai.attendre_jusqu_a -= duree
    db.commit()


@pytest.mark.parametrize("identifiant", ["agent.fictif", "personne.inconnue"])
def test_failed_attempts_are_slowed_down_the_same_way(db, identifiant):
    compte(db, "agent.fictif")
    rater(identifiant)

    reponse = essayer(identifiant, MOT_DE_PASSE)

    assert reponse.status_code == 429
    assert reponse.json()["detail"] == "Trop d'essais. Attendez 2 secondes puis réessayez."


def test_the_wait_is_capped_and_refused_attempts_do_not_extend_it(db):
    compte(db, "agent.fictif")
    rater()
    for _ in range(10):
        laisser_passer(db, timedelta(seconds=connexion.ATTENTE_MAX_SECONDES))
        assert essayer().status_code == 401

    attente = int(essayer().headers["Retry-After"])
    assert attente <= connexion.ATTENTE_MAX_SECONDES
    assert int(essayer().headers["Retry-After"]) <= attente

    laisser_passer(db, timedelta(seconds=attente))
    assert essayer(mot_de_passe=MOT_DE_PASSE).status_code == 200
    assert db.query(EssaiConnexion).count() == 0


def test_a_known_device_is_not_slowed_by_a_stranger(db):
    compte(db, "agent.fictif")
    appareil = essayer(mot_de_passe=MOT_DE_PASSE).json()["appareil"]
    rater()

    assert essayer(mot_de_passe=MOT_DE_PASSE, appareil="0.invente").status_code == 429
    assert essayer("Agent.Fictif", MOT_DE_PASSE, appareil=appareil).status_code == 200
