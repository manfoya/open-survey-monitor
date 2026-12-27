"""Tableau des fiches par agent et par jour."""

from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.fabriques import enquete, entetes, membre, soumission, url

client = TestClient(app)


@pytest.fixture
def base(db):
    """principale > chef > (agent, inactif, ancien), et principale > autre."""
    objet = enquete(db, niveaux=3)
    principale = membre(db, objet, "principale", 1)
    chef = membre(db, objet, "chef", 2, principale, droits=[])
    agent = membre(db, objet, "agent", 3, chef, droits=["collecter"])
    membre(db, objet, "inactif", 3, chef)
    ancien = membre(db, objet, "ancien", 3, chef)
    autre = membre(db, objet, "autre", 2, principale)
    ancien.retire_le = datetime.now(timezone.utc)
    db.commit()
    nombre = iter(range(100))

    def fiche(auteur, jour, **champs):
        soumission(
            db, objet, f"f{next(nombre)}", auteur,
            date_entretien=jour and date(2026, 1, jour), **champs,
        )

    fiche(agent, 1, validite="a_evaluer")
    fiche(agent, 1, statut="partiel")
    fiche(agent, 3)
    fiche(agent, 9)
    fiche(agent, 1, supprimee_le=datetime.now(timezone.utc))
    fiche(chef, 2)
    fiche(autre, 2)
    fiche(None, 2, validite="a_evaluer")
    fiche(agent, None)
    fiche(None, None, validite="a_evaluer")
    return {"objet": objet, "principale": principale, "chef": chef, "agent": agent,
            "ancien": ancien, "fiche": fiche}


def lire(base, qui="principale", du="2026-01-01", au="2026-01-03"):
    return client.get(
        url(base["objet"], "/soumissions/agents-par-jour"),
        headers=entetes(base[qui].user), params={"du": du, "au": au},
    )


def totaux(bilan):
    return (bilan["total"], bilan["a_evaluer"], [j["total"] for j in bilan["jours"]])


def membres(reponse):
    return {m["agent"]: totaux(m) for m in reponse.json()["membres"]}


def test_every_day_for_every_member_with_zeros(base):
    reponse = lire(base)

    assert membres(reponse) == {
        "agent": (3, 1, [2, 0, 1]), "autre": (1, 0, [0, 1, 0]), "chef": (1, 0, [0, 1, 0]),
        "inactif": (0, 0, [0, 0, 0]),
    }
    corps = reponse.json()
    assert totaux(corps) == (5, 1, [2, 2, 1])
    assert totaux(corps["sans_membre"]) == (1, 1, [0, 1, 0])
    assert corps["sans_date"] == {"total": 2, "a_evaluer": 1}
    assert [j["jour"] for j in corps["jours"]] == ["2026-01-01", "2026-01-02", "2026-01-03"]


def test_only_oneself_and_below(base):
    reponse = lire(base, "chef")

    # Le chef ne collecte pas, mais il a une fiche.
    assert set(membres(reponse)) == {"agent", "chef", "inactif"}
    assert totaux(reponse.json()) == (4, 1, [2, 1, 1])
    assert reponse.json()["sans_membre"] is None
    assert reponse.json()["sans_date"] == {"total": 1, "a_evaluer": 0}


def test_the_first_level_appears_only_with_sheets(base):
    assert "principale" not in membres(lire(base))

    base["fiche"](base["principale"], 2)

    assert membres(lire(base))["principale"] == (1, 0, [0, 1, 0])


def test_a_removed_member_appears_only_with_sheets(base):
    assert "ancien" not in membres(lire(base))

    base["fiche"](base["ancien"], 3)

    ligne = next(m for m in lire(base).json()["membres"] if m["agent"] == "ancien")
    assert (ligne["retire"], ligne["total"]) == (True, 1)


def test_at_most_31_days(base):
    assert lire(base, du="2026-01-01", au="2026-01-31").status_code == 200
    assert lire(base, du="2026-01-01", au="2026-02-01").status_code == 400
    assert lire(base, du="2026-01-02", au="2026-01-01").status_code == 400
    assert lire(base, du="2026-01-01", au="").status_code == 422
