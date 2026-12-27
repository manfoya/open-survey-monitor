from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.enquetes import StatutEnquete
from app.services.conversion import convertir
from app.services.variables import lister_variables
from tests.fabriques import enquete, entetes, membre, soumission, url, variable

client = TestClient(app)


@pytest.fixture
def base(db):
    objet = enquete(db)
    chef = membre(db, objet, "principale.fictive", 1)
    agent = membre(db, objet, "agent.fictif", 2, chef, droits=["collecter"], code_agent="A1")
    jour = variable(db, objet, "jour")
    code = variable(db, objet, "code")
    etat = variable(db, objet, "etat")
    ligne = soumission(db, objet, "s1", reponses={"jour": "03/04/2026", "code": "A1", "etat": "2"})
    return objet, chef, agent, {"jour": jour, "code": code, "etat": etat}, ligne


def regler(base, nom, user=None, **champs):
    objet, chef, _, variables, _ = base
    return client.patch(
        url(objet, f"/variables/{variables[nom].id}"),
        headers=entetes(user or chef.user), json=champs,
    )


def test_setting_a_function_or_format_converts_without_reading_the_source(db, base):
    ligne, agent = base[4], base[2]

    assert regler(base, "jour", fonction="date", format_date="%d/%m/%Y").status_code == 200
    db.refresh(ligne)
    assert ligne.date_entretien == date(2026, 4, 3)

    regler(base, "jour", format_date="%m/%d/%Y")
    regler(base, "code", fonction="agent")
    regler(base, "etat", fonction="statut", valeurs_statut={"partiel": ["2"]})
    db.refresh(ligne)
    assert ligne.date_entretien == date(2026, 3, 4)
    assert (ligne.membre_id, ligne.statut.value) == (agent.id, "partiel")

    regler(base, "jour", fonction=None)
    db.refresh(ligne)
    assert ligne.date_entretien is None
    assert ligne.reponses["jour"] == "03/04/2026"


@pytest.mark.parametrize("nom, champs, code", [
    ("jour", {"fonction": "date", "format_date": "%d/%m"}, 400),
    ("jour", {"fonction": "date", "format_date": "n'importe"}, 400),
    ("jour", {"fonction": "latitude", "format_date": "%Y"}, 400),
    ("jour", {"fonction": "autre"}, 422),
    ("etat", {"fonction": "date", "valeurs_statut": {"complet": ["1"]}}, 400),
    ("etat", {"fonction": "statut", "valeurs_statut": {"complet": ["1"], "refus": ["1"]}}, 422),
])
def test_invalid_settings_are_refused(base, nom, champs, code):
    assert regler(base, nom, **champs).status_code == code


def test_a_function_belongs_to_one_variable(base):
    assert regler(base, "jour", fonction="date").status_code == 200
    assert regler(base, "etat", fonction="date").status_code == 409


def test_settings_require_the_right_and_an_open_survey(db, base):
    objet, agent = base[0], base[2]
    assert regler(base, "jour", user=agent.user, fonction="date").status_code == 403

    objet.statut = StatutEnquete.terminee
    db.commit()
    assert regler(base, "jour", fonction="date").status_code == 409


def test_unknown_code_is_linked_when_the_member_exists(db, base):
    objet, chef = base[0], base[1]
    ligne = soumission(db, objet, "s2", code_agent="A2")
    membre(db, objet, "nouvel.agent", 2, chef)

    reponse = client.patch(
        url(objet, f"/membres/{base[2].id}"), headers=entetes(chef.user), json={"code_agent": "A2"}
    )

    assert reponse.status_code == 200
    db.refresh(ligne)
    assert ligne.membre_id == base[2].id


def test_a_repeated_variable_takes_no_function(db, base):
    base[3]["membres"] = variable(db, base[0], "membres", repetee=True)

    reponse = regler(base, "membres", fonction="agent")

    assert reponse.status_code == 400 and "répétée" in reponse.json()["detail"]


def test_a_variable_that_becomes_repeated_is_read_as_absent(db, base):
    objet = base[0]
    variable(db, objet, "agent_liste", "agent", repetee=True)

    conversion = convertir(
        {"agent_liste": ["A1", "A2"]}, lister_variables(db, objet.id), objet.fuseau_horaire
    )

    assert conversion.colonnes["code_agent"] is None
