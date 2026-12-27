"""Un code qui a déjà des soumissions ne change pas de mains par erreur."""

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.enquetes import Membre
from tests.fabriques import enquete, entetes, membre, niveau, soumission, url

client = TestClient(app)


@pytest.fixture
def base(db):
    objet = enquete(db, niveaux=3)
    chef = membre(db, objet, "principale", 1)
    gestionnaire = membre(db, objet, "gestionnaire", 2, chef, droits=["gerer_membres"])
    agent = membre(db, objet, "agent", 3, gestionnaire, droits=["collecter"], code_agent="A1")
    libre = membre(db, objet, "libre", 3, gestionnaire, code_agent="L1")
    autre = membre(db, objet, "autre", 3, gestionnaire)
    for numero in range(2):
        soumission(db, objet, f"s{numero}", agent, code_agent="A1")
    return {"enquete": objet, "chef": chef, "gestionnaire": gestionnaire,
            "agent": agent, "libre": libre, "autre": autre}


def modifier(base, cible, acteur, **champs):
    return client.patch(
        url(base["enquete"], f"/membres/{base[cible].id}"),
        headers=entetes(base[acteur].user), json=champs,
    )


def codes(db, base):
    db.expire_all()
    return {nom: db.get(Membre, base[nom].id).code_agent for nom in ["agent", "libre", "autre"]}


AVANT = {"agent": "A1", "libre": "L1", "autre": None}


@pytest.mark.parametrize("cible, code", [("agent", "A9"), ("agent", None)],
                         ids=["changer", "effacer"])
def test_code_with_submissions_cannot_be_changed(db, base, cible, code):
    reponse = modifier(base, cible, "gestionnaire", code_agent=code, confirmer=True)

    assert reponse.status_code == 409
    assert reponse.json()["detail"]["soumissions_concernees"] == 2
    assert codes(db, base) == AVANT


def test_principal_must_confirm(db, base):
    refus = modifier(base, "agent", "chef", code_agent="A9")
    assert refus.status_code == 409
    assert refus.json()["detail"]["soumissions_concernees"] == 2
    assert codes(db, base) == AVANT

    accepte = modifier(base, "agent", "chef", code_agent="A9", confirmer=True)

    assert accepte.status_code == 200
    assert accepte.json()["soumissions_concernees"] == 2
    assert codes(db, base)["agent"] == "A9"


def test_code_cannot_be_given_to_someone_else_without_the_principal(db, base):
    assert modifier(base, "autre", "gestionnaire", code_agent="A1",
                    confirmer=True).status_code == 409
    assert modifier(base, "autre", "chef", code_agent="A1").status_code == 409
    assert codes(db, base) == AVANT

    accepte = modifier(base, "autre", "chef", code_agent="A1", confirmer=True)

    assert accepte.json()["soumissions_concernees"] == 2
    assert codes(db, base) == {"agent": None, "libre": "L1", "autre": "A1"}


def test_code_of_a_removed_member_can_be_taken_back_by_the_principal(db, base):
    base["agent"].retire_le = datetime.now(timezone.utc)
    db.commit()

    reponse = modifier(base, "autre", "chef", code_agent="A1", confirmer=True)

    assert reponse.status_code == 200
    assert codes(db, base)["autre"] == "A1"


@pytest.mark.parametrize("code", ["L2", None])
def test_code_without_submissions_changes_freely(db, base, code):
    reponse = modifier(base, "libre", "gestionnaire", code_agent=code)

    assert reponse.status_code == 200
    assert reponse.json()["soumissions_concernees"] is None
    assert codes(db, base)["libre"] == code


def test_held_code_without_submissions_stays_reserved(base):
    assert modifier(base, "autre", "chef", code_agent="L1", confirmer=True).status_code == 409


def test_orphan_code_can_be_given_to_link_its_submissions(db, base):
    ligne = soumission(db, base["enquete"], "orpheline", code_agent="Z1")

    assert modifier(base, "autre", "gestionnaire", code_agent="Z1").status_code == 200
    db.refresh(ligne)
    assert ligne.membre_id == base["autre"].id


def test_returning_member_cannot_drop_a_used_code(db, base):
    base["agent"].retire_le = datetime.now(timezone.utc)
    db.commit()
    donnees = {
        "username": "agent", "niveau_id": niveau(db, base["enquete"], 3).id, "code_agent": "A9",
    }
    adresse = url(base["enquete"], "/membres")

    refus = client.post(adresse, headers=entetes(base["gestionnaire"].user), json=donnees)
    accepte = client.post(
        adresse, headers=entetes(base["chef"].user), json={**donnees, "confirmer": True}
    )

    assert (refus.status_code, accepte.status_code) == (409, 201)
    assert accepte.json()["soumissions_concernees"] == 2
