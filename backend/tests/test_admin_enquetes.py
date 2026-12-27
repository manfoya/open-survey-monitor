import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.enquetes import TOUS_LES_DROITS, StatutEnquete
from tests.fabriques import ADMIN_URL, admin, enquete, entetes, membre, niveau

client = TestClient(app)


@pytest.fixture
def moi(db):
    return admin(db)


def changer(moi, objet, statut):
    return client.patch(f"{ADMIN_URL}/{objet.id}", headers=entetes(moi), json={"statut": statut})


def test_creating_a_survey_creates_its_first_level(db, moi):
    reponse = client.post(
        ADMIN_URL, headers=entetes(moi), json={"nom": "Enquête fictive", "type_source": "kobo"}
    )

    assert reponse.status_code == 201
    corps = reponse.json()
    assert corps["statut"] == "preparation"
    assert corps["fuseau_horaire"] == "Africa/Porto-Novo"
    assert corps["responsable"] is None
    premier = niveau(db, type("E", (), {"id": corps["id"]}), 1)
    assert premier.nom == "Directeur"
    assert set(premier.droits) == set(TOUS_LES_DROITS)


@pytest.mark.parametrize("champs", [
    {"nom": "  ", "type_source": "cspro"},
    {"nom": "Fictive", "type_source": "autre"},
    {"nom": "Fictive", "type_source": "cspro", "fuseau_horaire": "Mars/Olympus"},
])
def test_invalid_survey_is_refused(moi, champs):
    assert client.post(ADMIN_URL, headers=entetes(moi), json=champs).status_code == 422


@pytest.mark.parametrize("niveaux", [2, 5])
def test_survey_is_activated_with_levels_and_principal(db, moi, niveaux):
    objet = enquete(db, niveaux=niveaux)
    membre(db, objet, "principale.fictive", 1)

    assert changer(moi, objet, "active").json()["statut"] == "active"
    assert changer(moi, objet, "terminee").json()["statut"] == "terminee"
    assert changer(moi, objet, "active").json()["statut"] == "active"


@pytest.mark.parametrize("depart", [StatutEnquete.preparation, StatutEnquete.terminee])
@pytest.mark.parametrize("niveaux, avec_responsable", [(1, True), (2, False)])
def test_activation_and_reopening_need_two_levels_and_a_principal(
    db, moi, depart, niveaux, avec_responsable
):
    objet = enquete(db, niveaux=niveaux, statut=depart)
    if avec_responsable:
        membre(db, objet, "principale.fictive", 1)

    assert changer(moi, objet, "active").status_code == 409


@pytest.mark.parametrize("depart, arrivee", [
    (StatutEnquete.active, "preparation"),
    (StatutEnquete.terminee, "preparation"),
])
def test_forbidden_status_changes(db, moi, depart, arrivee):
    objet = enquete(db, statut=depart)

    assert changer(moi, objet, arrivee).status_code == 409


@pytest.mark.parametrize("statut, code", [(StatutEnquete.active, 200), (StatutEnquete.terminee, 409)])
def test_finished_survey_is_read_only(db, moi, statut, code):
    objet = enquete(db, statut=statut)

    reponse = client.patch(f"{ADMIN_URL}/{objet.id}", headers=entetes(moi), json={"nom": "Autre"})

    assert reponse.status_code == code


@pytest.mark.parametrize("multi, code", [(True, 200), (False, 409)])
def test_reopening_checks_multi_surveys(db, moi, multi, code):
    terminee = enquete(db, statut=StatutEnquete.terminee)
    autre = enquete(db, statut=StatutEnquete.active)
    for objet in [terminee, autre]:
        niveau(db, objet, 1).multi_enquetes = multi
        membre(db, objet, "principale.fictive", 1)

    assert changer(moi, terminee, "active").status_code == code


def test_abandoned_survey_can_be_closed_and_stops_counting(db, moi):
    abandonnee = enquete(db)
    autre = enquete(db)
    membre(db, abandonnee, "principale.fictive", 1)
    compte_libre = {"username": "principale.fictive"}
    url_responsable = f"{ADMIN_URL}/{autre.id}/responsable"
    refus = client.put(url_responsable, headers=entetes(moi), json=compte_libre)

    assert changer(moi, abandonnee, "terminee").status_code == 200

    accepte = client.put(url_responsable, headers=entetes(moi), json=compte_libre)
    assert (refus.status_code, accepte.status_code) == (409, 200)


def test_reopening_an_abandoned_survey_keeps_the_checks(db, moi):
    objet = enquete(db, niveaux=1)
    changer(moi, objet, "terminee")

    assert changer(moi, objet, "active").status_code == 409


@pytest.mark.parametrize("depart", [StatutEnquete.preparation, StatutEnquete.terminee])
def test_principal_account_must_be_active_to_activate_or_reopen(db, moi, depart):
    objet = enquete(db, statut=depart)
    principale = membre(db, objet, "principale.fictive", 1)
    principale.user.est_actif = False
    db.commit()

    assert changer(moi, objet, "active").status_code == 409

    principale.user.est_actif = True
    db.commit()
    assert changer(moi, objet, "active").status_code == 200
