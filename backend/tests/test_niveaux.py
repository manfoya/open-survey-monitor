from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.enquetes import TOUS_LES_DROITS, Niveau, StatutEnquete
from tests.fabriques import ADMIN_URL, admin, enquete, entetes, membre, niveau

client = TestClient(app)


@pytest.fixture
def moi(db):
    return admin(db)


def url(objet, cible=None):
    base = f"{ADMIN_URL}/{objet.id}/niveaux"
    return f"{base}/{cible.id}" if cible else base


def positions(moi, objet):
    liste = client.get(url(objet), headers=entetes(moi)).json()
    assert [n["position"] for n in liste] == list(range(1, len(liste) + 1))
    return [n["nom"] for n in liste]


def test_levels_go_up_to_five(db, moi):
    objet = enquete(db, niveaux=4)

    assert client.post(url(objet), headers=entetes(moi), json={"nom": "Cinq"}).status_code == 201
    assert client.post(url(objet), headers=entetes(moi), json={"nom": "Six"}).status_code == 409
    assert len(positions(moi, objet)) == 5


def test_inserting_and_deleting_keeps_positions_without_gap(db, moi):
    objet = enquete(db, niveaux=3)

    nouveau = client.post(url(objet), headers=entetes(moi), json={"nom": "Inséré", "position": 2})
    assert nouveau.status_code == 201
    assert positions(moi, objet) == ["Directeur", "Inséré", "Niveau 2", "Niveau 3"]

    cible = niveau(db, objet, 2)
    assert client.delete(url(objet, cible), headers=entetes(moi)).status_code == 204
    assert positions(moi, objet) == ["Directeur", "Niveau 2", "Niveau 3"]


@pytest.mark.parametrize("position", [1, 4])
def test_position_with_a_gap_or_above_the_principal_is_refused(db, moi, position):
    objet = enquete(db, niveaux=2)

    reponse = client.post(url(objet), headers=entetes(moi), json={"nom": "X", "position": position})

    assert reponse.status_code == 400


def test_level_can_be_renamed_even_with_members(db, moi):
    objet = enquete(db)
    membre(db, objet, "principale.fictive", 1)

    reponse = client.patch(
        url(objet, niveau(db, objet, 1)), headers=entetes(moi), json={"nom": "Coordination"}
    )

    assert reponse.json()["nom"] == "Coordination"


def test_first_level_keeps_all_rights_and_cannot_be_deleted(db, moi):
    premier = url(objet := enquete(db), niveau(db, objet, 1))

    tous = client.patch(premier, headers=entetes(moi), json={"droits": TOUS_LES_DROITS[::-1]})
    partiel = client.patch(premier, headers=entetes(moi), json={"droits": ["collecter"]})

    assert tous.status_code == 200
    assert partiel.status_code == 409
    assert client.delete(premier, headers=entetes(moi)).status_code == 409


@pytest.mark.parametrize("droits, code", [(["gerer_zones"], 200), (["tout"], 422)])
def test_rights_come_from_a_fixed_list(db, moi, droits, code):
    objet = enquete(db)

    reponse = client.patch(
        url(objet, niveau(db, objet, 2)), headers=entetes(moi), json={"droits": droits}
    )

    assert reponse.status_code == code


@pytest.mark.parametrize("retire", [False, True], ids=["actif", "retire"])
def test_level_with_members_cannot_be_deleted(db, moi, retire):
    objet = enquete(db, niveaux=3)
    chef = membre(db, objet, "principale.fictive", 1)
    ligne = membre(db, objet, "agent.fictif", 2, chef=chef)
    if retire:
        ligne.retire_le = datetime.now(timezone.utc)
        db.commit()

    reponse = client.delete(url(objet, niveau(db, objet, 2)), headers=entetes(moi))

    assert reponse.status_code == 409
    assert db.query(Niveau).filter_by(enquete_id=objet.id).count() == 3


@pytest.mark.parametrize("statut, code", [(StatutEnquete.preparation, 204), (StatutEnquete.active, 409)])
def test_an_activated_survey_keeps_two_levels(db, moi, statut, code):
    objet = enquete(db, niveaux=2, statut=statut)

    reponse = client.delete(url(objet, niveau(db, objet, 2)), headers=entetes(moi))

    assert reponse.status_code == code


@pytest.mark.parametrize("code_agent, code", [(None, 200), ("A1", 409)])
def test_collect_right_stays_while_codes_exist(db, moi, code_agent, code):
    objet = enquete(db)
    chef = membre(db, objet, "principale.fictive", 1)
    membre(db, objet, "agent.fictif", 2, chef=chef, droits=["collecter"], code_agent=code_agent)

    reponse = client.patch(
        url(objet, niveau(db, objet, 2)), headers=entetes(moi), json={"droits": []}
    )

    assert reponse.status_code == code


@pytest.mark.parametrize("ailleurs, code", [
    (StatutEnquete.terminee, 200), (StatutEnquete.preparation, 409), (StatutEnquete.active, 409),
])
def test_disabling_multi_surveys(db, moi, ailleurs, code):
    objet = enquete(db)
    autre = enquete(db, statut=ailleurs)
    for chacune in [objet, autre]:
        niveau(db, chacune, 1).multi_enquetes = True
        membre(db, chacune, "principale.fictive", 1)

    reponse = client.patch(
        url(objet, niveau(db, objet, 1)), headers=entetes(moi), json={"multi_enquetes": False}
    )

    assert reponse.status_code == code


def test_finished_survey_levels_are_read_only(db, moi):
    objet = enquete(db, statut=StatutEnquete.terminee)

    assert client.post(url(objet), headers=entetes(moi), json={"nom": "X"}).status_code == 409


def test_level_of_another_survey_is_not_found(db, moi):
    objet, autre = enquete(db), enquete(db)

    reponse = client.patch(
        url(objet, niveau(db, autre, 2)), headers=entetes(moi), json={"nom": "X"}
    )

    assert reponse.status_code == 404
