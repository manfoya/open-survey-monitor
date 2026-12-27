"""Valeurs distinctes reçues pour les variables agent et statut."""

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import valeurs_recues
from tests.fabriques import enquete, entetes, membre, soumission, url, variable

client = TestClient(app)


def recevoir(db, objet, nombre, code=None, etat=None, **champs):
    debut = len(db.identity_map)
    for n in range(nombre):
        soumission(
            db, objet, f"{code}-{etat}-{debut}-{n}", code_agent=code,
            reponses={} if etat is None else {"etat": etat}, **champs,
        )


@pytest.fixture
def base(db):
    objet = enquete(db, niveaux=3)
    chef = membre(db, objet, "principale.fictive", 1)
    superviseur = membre(
        db, objet, "superviseur.fictif", 2, chef,
        droits=["gerer_membres", "collecter"], code_agent="001",
    )
    agent = membre(db, objet, "agent.fictif", 3, superviseur, droits=["collecter"], code_agent="002")
    retire = membre(db, objet, "ancien.fictif", 3, superviseur, code_agent="003")
    retire.retire_le = datetime.now(timezone.utc)
    autre = membre(db, objet, "autre.fictif", 2, chef, code_agent="004")
    db.commit()
    variable(db, objet, "code", "agent")
    variable(db, objet, "etat", "statut")
    for code, nombre in [("001", 1), ("002", 3), ("003", 2), ("004", 5), ("7", 4)]:
        recevoir(db, objet, nombre, code)
    return objet, chef, superviseur, agent, autre


def lire(objet, quoi, moi):
    return client.get(url(objet, f"/valeurs-recues/{quoi}"), headers=entetes(moi.user))


def codes(reponse):
    return [(v["valeur"], v["fiches"], v["libre"]) for v in reponse.json()["valeurs"]]


def test_first_level_sees_every_code(base):
    reponse = lire(base[0], "agent", base[1])

    assert reponse.json()["variable"] == "code" and reponse.json()["coupee"] is False
    assert codes(reponse) == [
        ("004", 5, False), ("7", 4, True), ("002", 3, False), ("003", 2, False), ("001", 1, False),
    ]


def test_others_see_free_codes_their_own_and_those_below(base):
    # Ni le code d'un autre, ni son nombre de fiches.
    assert codes(lire(base[0], "agent", base[2])) == [
        ("7", 4, True), ("002", 3, False), ("003", 2, False), ("001", 1, False),
    ]


def test_each_route_has_its_right(db, base):
    objet, superviseur, agent = base[0], base[2], base[3]

    assert lire(objet, "agent", agent).status_code == 403
    assert lire(objet, "statut", superviseur).status_code == 403


def test_status_values_cover_the_whole_survey(db, base):
    objet = base[0]
    recevoir(db, objet, 2, "004", etat="01")
    recevoir(db, objet, 1, etat=1)
    recevoir(db, objet, 1, etat=1.0)
    recevoir(db, objet, 3, etat="REFUSED")
    recevoir(db, objet, 9, etat="supprimée", supprimee_le=datetime.now(timezone.utc))
    superviseur = base[2]
    superviseur.niveau.droits = ["gerer_regles"]
    db.commit()

    reponse = lire(objet, "statut", superviseur).json()

    assert reponse == {
        "variable": "etat", "coupee": False,
        "valeurs": [
            {"valeur": "REFUSED", "fiches": 3}, {"valeur": "01", "fiches": 2},
            {"valeur": "1", "fiches": 2},
        ],
    }


def test_at_most_500_with_a_flag(db, base, monkeypatch):
    assert valeurs_recues.VALEURS_MAX == 500
    monkeypatch.setattr(valeurs_recues, "VALEURS_MAX", 2)
    recevoir(db, base[0], 2, etat="1")
    recevoir(db, base[0], 1, etat="2")

    agents = lire(base[0], "agent", base[1])
    assert agents.json()["coupee"] is True and [c[0] for c in codes(agents)] == ["004", "7"]
    assert lire(base[0], "statut", base[1]).json()["coupee"] is False
    recevoir(db, base[0], 1, etat="3")
    assert lire(base[0], "statut", base[1]).json()["coupee"] is True


def test_deleted_submissions_are_not_counted(db, base):
    recevoir(db, base[0], 1, "999", supprimee_le=datetime.now(timezone.utc))

    assert "999" not in [c[0] for c in codes(lire(base[0], "agent", base[1]))]


def test_without_a_variable_the_list_is_empty(db):
    objet = enquete(db)
    chef = membre(db, objet, "principale.fictive", 1)

    for quoi in ["agent", "statut"]:
        assert lire(objet, quoi, chef).json() == {"variable": None, "valeurs": [], "coupee": False}
