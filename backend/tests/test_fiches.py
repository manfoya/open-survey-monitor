"""Détail d'une soumission : réponses avec leurs libellés."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.connecteurs import VariableSource
from app.main import app
from app.models.donnees import VariableEnquete
from app.services.variables import choisir_importantes, enregistrer_variables, lister_variables
from tests.fabriques import enquete, entetes, membre, soumission, url, variable
from tests.test_migration import alembic

client = TestClient(app)

OUI_NON = [("1", "Oui"), ("2", "Non")]
QUESTIONNAIRE = [
    VariableSource("q1", "Accord", "liste", OUI_NON),
    VariableSource("age", "Âge", "nombre"),
    VariableSource("biens", "Biens", "choix_multiple", [("A", "Radio"), ("B", "Vélo")]),
    VariableSource("sexes", "Sexe", "liste", [("01", "Homme"), ("02", "Femme")], repetee=True),
    VariableSource("langues", "Langues", "choix_multiple", [("F", "Fon")], repetee=True),
    VariableSource("vide", "Sans réponse"),
]
REPONSES = {
    "q1": 1, "age": "030", "biens": ["B", "Z"], "sexes": [2, None, "01"],
    "langues": [["F"], None, ["X", "F"]],
}


@pytest.fixture
def base(db):
    objet = enquete(db)
    chef = membre(db, objet, "principale.fictive", 1)
    agent = membre(db, objet, "agent.fictif", 2, chef, droits=["collecter"], code_agent="A1")
    enregistrer_variables(db, objet, QUESTIONNAIRE)
    db.commit()
    ligne = soumission(db, objet, "s1", agent, reponses=REPONSES)
    return objet, chef, agent, ligne


def importantes(db, objet, *noms):
    ids = {v.nom_source: v.id for v in lister_variables(db, objet.id)}
    choisir_importantes(db, objet, [ids[n] for n in noms])
    db.commit()


def detail(base, user=None):
    objet, chef, _, ligne = base
    return client.get(url(objet, f"/soumissions/{ligne.id}"), headers=entetes(user or chef.user))


def par_nom(entrees):
    return {e["nom"]: (e["valeur"], e["modalite"]) for e in entrees}


def test_every_answer_with_its_labels(base):
    fiche = detail(base).json()["fiche"]

    assert [e["nom"] for e in fiche] == ["q1", "age", "biens", "sexes", "langues"]
    assert par_nom(fiche) == {
        "q1": (1, "Oui"),
        "age": ("030", None),
        "biens": (["B", "Z"], ["Vélo", None]),
        "sexes": ([2, None, "01"], ["Femme", None, "Homme"]),
        "langues": ([["F"], None, ["X", "F"]], [["Fon"], None, [None, "Fon"]]),
    }
    assert fiche[3] == {
        "nom": "sexes", "libelle": "Sexe", "type": "liste", "repetee": True, "disparue": False,
        "valeur": [2, None, "01"], "modalite": ["Femme", None, "Homme"],
    }


def test_no_important_variable_by_default(base):
    assert detail(base).json()["importantes"] == []


def test_important_ones_in_the_chosen_order_even_without_answer(db, base):
    importantes(db, base[0], "vide", "age")

    corps = detail(base).json()

    assert [e["nom"] for e in corps["importantes"]] == ["vide", "age"]
    assert par_nom(corps["importantes"])["vide"] == (None, None)
    assert corps["reponses"] == REPONSES


def test_exact_code_wins_over_the_numeric_one(db, base):
    enregistrer_variables(db, base[0], [VariableSource("q1", "Q", "liste", [
        ("1", "Ancien"), ("01", "Nouveau"),
    ])])
    base[3].reponses = {"q1": "01"}
    db.commit()

    assert par_nom(detail(base).json()["fiche"])["q1"] == ("01", "Nouveau")


def test_order_follows_the_last_import(db, base):
    nouvelle = [QUESTIONNAIRE[1], VariableSource("ajoutee", "Ajoutée au milieu"), QUESTIONNAIRE[0]]
    enregistrer_variables(db, base[0], nouvelle)
    base[3].reponses = {**REPONSES, "ajoutee": "x"}
    db.commit()

    fiche = detail(base).json()["fiche"]

    # Les disparues ensuite, dans leur ancien ordre.
    assert [e["nom"] for e in fiche] == ["age", "ajoutee", "q1", "biens", "sexes", "langues"]
    assert [e["disparue"] for e in fiche] == [False, False, False, True, True, True]


def test_a_gone_variable_is_hidden_from_the_important_ones(db, base):
    importantes(db, base[0], "biens", "q1")
    enregistrer_variables(db, base[0], QUESTIONNAIRE[:2])
    db.commit()

    corps = detail(base).json()

    assert [e["nom"] for e in corps["importantes"]] == ["q1"]
    assert corps["fiche"][-1]["disparue"] is True


def test_labels_only_for_who_can_read_the_submission(db, base):
    objet, chef, agent = base[0], base[1], base[2]
    collegue = membre(db, objet, "collegue.fictif", 2, chef)

    assert detail(base, agent.user).json()["fiche"][0]["libelle"] == "Accord"
    assert detail(base, collegue.user).status_code == 404
    assert client.get(url(objet, "/variables"), headers=entetes(agent.user)).status_code == 403


def test_lists_are_not_made_heavier(base):
    objet, chef = base[0], base[1]

    element = client.get(url(objet, "/soumissions"), headers=entetes(chef.user)).json()["elements"][0]

    assert not {"importantes", "fiche"} & set(element)


def test_migration_orders_existing_variables_by_id(db, database):
    objet = enquete(db)
    for nom in ["b", "a"]:
        variable(db, objet, nom)
    db.close()

    try:
        alembic("downgrade", "c4a8e2f6b915")
    finally:
        alembic("upgrade", "head")

    with database.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM variables WHERE ordre = id")).scalar() == 2
    assert [v.nom_source for v in db.query(VariableEnquete).order_by(VariableEnquete.ordre)] == [
        "b", "a"
    ]
