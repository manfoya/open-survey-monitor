"""Filtres de la liste des fiches, nom de l'agent et zones du jour."""

from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.controles import AffectationZone, ZoneEnquete
from tests.fabriques import enquete, entetes, membre, soumission, url

client = TestClient(app)


def zone(db, objet, nom, membre_, **periode):
    ligne = ZoneEnquete(enquete_id=objet.id, nom=nom, latitude=6, longitude=2, rayon_metres=100)
    db.add(ligne)
    db.flush()
    db.add(AffectationZone(enquete_id=objet.id, zone_id=ligne.id, membre_id=membre_.id, **periode))
    db.commit()


@pytest.fixture
def base(db):
    """principale > chef > agent, et principale > autre."""
    objet = enquete(db, niveaux=3)
    principale = membre(db, objet, "principale", 1)
    chef = membre(db, objet, "chef", 2, principale, droits=["evaluer_soumissions"])
    agent = membre(db, objet, "agent", 3, chef)
    autre = membre(db, objet, "autre", 2, principale)

    def fiche(nom, auteur, jour=None, **champs):
        soumission(
            db, objet, nom, auteur, date_entretien=jour and date(2026, 1, jour),
            statut="complet", validite="a_evaluer", **champs,
        )

    fiche("chef1", chef, 1)
    fiche("agent2", agent, 2)
    fiche("agent3", agent, 3)
    fiche("autre2", autre, 2)
    fiche("sans_date", agent)
    fiche("sans_membre", None, 2)
    # Le 4 janvier à 00:30 à Porto-Novo.
    fiche("debut_seul", agent, debut=datetime(2026, 1, 3, 23, 30, tzinfo=timezone.utc))
    return {"objet": objet, "principale": principale, "chef": chef, "agent": agent,
            "autre": autre}


def lire(base, qui="principale", suite="", **parametres):
    return client.get(
        url(base["objet"], f"/soumissions{suite}"),
        headers=entetes(base[qui].user), params=parametres,
    )


def noms(reponse):
    return {e["id_source"] for e in reponse.json()["elements"]}


def test_dates_are_inclusive_and_use_the_interview_day(base):
    assert noms(lire(base, du="2026-01-02", au="2026-01-03")) == {
        "agent2", "agent3", "autre2", "sans_membre"
    }
    assert noms(lire(base, du="2026-01-04")) == {"debut_seul"}
    assert noms(lire(base, au="2026-01-01")) == {"chef1"}
    assert lire(base, du="2026-01-03", au="2026-01-02").status_code == 400


def test_member_alone_or_with_the_team(base):
    chef = base["chef"].id

    assert noms(lire(base, membre_id=chef)) == {"chef1"}
    assert noms(lire(base, membre_id=chef, avec_equipe=True)) == {
        "chef1", "agent2", "agent3", "sans_date", "debut_seul"
    }


def test_a_member_one_cannot_see_is_not_found(base):
    for identifiant in [base["autre"].id, base["principale"].id, 999999]:
        assert lire(base, "chef", membre_id=identifiant).status_code == 404
    assert noms(lire(base, "chef", membre_id=base["agent"].id, au="2026-01-02")) == {"agent2"}


def test_counts_and_to_evaluate_accept_the_same_filters(base):
    parametres = {"membre_id": base["agent"].id, "du": "2026-01-02", "au": "2026-01-03"}

    assert lire(base, suite="/nombres", **parametres).json()["a_evaluer"] == 2
    assert noms(lire(base, "chef", suite="/a-evaluer", **parametres)) == {"agent2", "agent3"}


def test_each_sheet_has_the_agent_and_the_zones_of_that_day(db, base):
    objet = base["objet"]
    zone(db, objet, "Du chef", base["chef"])
    zone(db, objet, "Le 3", base["agent"], date_debut=date(2026, 1, 3), date_fin=date(2026, 1, 3))

    fiches = {e["id_source"]: e for e in lire(base).json()["elements"]}
    zones = {nom: [z["nom"] for z in f["zones"]] for nom, f in fiches.items()}

    assert zones == {
        "chef1": ["Du chef"], "agent2": ["Du chef"], "agent3": ["Le 3"],
        "debut_seul": ["Du chef"], "autre2": [], "sans_date": [], "sans_membre": [],
    }
    assert (fiches["agent2"]["agent"], fiches["sans_membre"]["agent"]) == ("agent", None)


def test_only_the_detail_gives_the_answers(base):
    element = lire(base).json()["elements"][0]
    detail = lire(base, suite=f"/{element['id']}").json()

    assert "reponses" not in element
    assert detail["reponses"] == {} and detail["agent"] == "chef"
