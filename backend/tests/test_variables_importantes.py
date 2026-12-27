"""Variables affichées en premier sur une fiche."""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.enquetes import StatutEnquete
from app.services.evaluations import version
from app.services.variables import enregistrer_variables
from tests.fabriques import enquete, entetes, membre, soumission, url, variable

client = TestClient(app)


@pytest.fixture
def base(db):
    objet = enquete(db)
    chef = membre(db, objet, "principale.fictive", 1)
    champs = [variable(db, objet, nom) for nom in ["age", "sexe", "nom"]]
    return objet, chef, champs


def lire(base, user=None):
    objet, chef, _ = base
    return client.get(url(objet, "/variables-importantes"), headers=entetes(user or chef.user))


def choisir(base, identifiants, user=None):
    objet, chef, _ = base
    return client.put(
        url(objet, "/variables-importantes"),
        headers=entetes(user or chef.user), json={"variables": identifiants},
    )


def noms(reponse):
    return [v["nom_source"] for v in reponse.json()]


def test_empty_by_default(base):
    assert lire(base).json() == []


def test_put_replaces_the_ordered_list(base):
    age, sexe, nom = (v.id for v in base[2])

    assert noms(choisir(base, [nom, age])) == ["nom", "age"]
    assert noms(choisir(base, [sexe, nom])) == ["sexe", "nom"]
    assert noms(lire(base)) == ["sexe", "nom"]
    assert noms(choisir(base, [])) == []


def test_refuses_duplicates_and_variables_of_another_survey(db, base):
    age = base[2][0].id
    autre = variable(db, enquete(db, nom="Autre enquête fictive"), "age")
    choisir(base, [age])

    assert choisir(base, [age, age]).status_code == 400
    assert choisir(base, [autre.id]).status_code == 400
    assert choisir(base, [0]).status_code == 422
    assert choisir(base, [2**40]).status_code == 422
    assert noms(lire(base)) == ["age"]


def test_reading_and_changing_require_the_right(db, base):
    objet, chef = base[0], base[1]
    agent = membre(db, objet, "agent.fictif", 2, chef, droits=["evaluer_soumissions"])

    assert lire(base, agent.user).status_code == 403
    assert choisir(base, [], agent.user).status_code == 403


def test_a_finished_survey_is_read_only(db, base):
    age = base[2][0].id
    choisir(base, [age])
    base[0].statut = StatutEnquete.terminee
    db.commit()

    assert choisir(base, []).status_code == 409
    assert noms(lire(base)) == ["age"]


def test_a_variable_gone_from_the_source_stays_in_the_list(db, base):
    choisir(base, [base[2][0].id])

    enregistrer_variables(db, base[0], [])
    db.commit()

    assert [(v["nom_source"], v["absente_de_la_source"]) for v in lire(base).json()] == [
        ("age", True)
    ]


def test_the_choice_changes_neither_validity_nor_version(db, base):
    ligne = soumission(db, base[0], "s1", reponses={"age": 3}, statut="complet", validite="valide")
    avant = version(ligne)

    assert choisir(base, [base[2][0].id]).status_code == 200

    db.refresh(ligne)
    assert (ligne.validite.value, version(ligne)) == ("valide", avant)
