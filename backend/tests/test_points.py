"""Points de la carte."""

from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import tableaux
from tests.fabriques import enquete, entetes, membre, soumission, url

client = TestClient(app)


@pytest.fixture
def base(db):
    objet = enquete(db, niveaux=3)
    principale = membre(db, objet, "principale", 1)
    chef = membre(db, objet, "chef", 2, principale)
    autre = membre(db, objet, "autre", 2, principale)
    ici = {"latitude": 6.5, "longitude": 2.5}
    soumission(db, objet, "valide", chef, statut="complet", validite="valide",
               date_entretien=date(2026, 1, 1), reponses={"q": "fictive"}, **ici)
    soumission(db, objet, "partiel", chef, statut="partiel", **ici)
    soumission(db, objet, "refus", chef, statut="refus")
    soumission(db, objet, "vide", chef, latitude=6.5)
    soumission(db, objet, "autre", autre, statut="complet", validite="a_evaluer", **ici)
    soumission(db, objet, "sans_membre", statut="complet", validite="invalide", **ici)
    soumission(db, objet, "supprimee", chef, supprimee_le=datetime.now(timezone.utc), **ici)
    return {"objet": objet, "principale": principale, "chef": chef}


def lire(base, qui="principale", **parametres):
    return client.get(
        url(base["objet"], "/soumissions/points"),
        headers=entetes(base[qui].user), params=parametres,
    )


def etats(liste):
    return [p["etat"] for p in liste]


def test_points_and_sheets_without_position(base):
    corps = lire(base).json()

    assert etats(corps["points"]) == ["valide", "partiel", "a_evaluer", "invalide"]
    assert etats(corps["sans_position"]) == ["refus", "statut_vide"]
    assert corps["coupe"] is False and corps["sans_position_coupe"] is False
    assert corps["points"][0] == {
        "id": corps["points"][0]["id"], "etat": "valide", "latitude": 6.5, "longitude": 2.5,
        "membre_id": base["chef"].id, "agent": "chef",
    }


@pytest.mark.parametrize("etat", [
    "valide", "invalide", "a_evaluer", "partiel", "refus", "statut_vide",
])
def test_filtered_by_state(base, etat):
    corps = lire(base, etat=etat).json()

    assert etats(corps["points"] + corps["sans_position"]) == [etat]


def test_visibility_and_the_list_filters(base):
    assert etats(lire(base, "chef").json()["points"]) == ["valide", "partiel"]
    assert etats(lire(base, du="2026-01-01", au="2026-01-01").json()["points"]) == ["valide"]
    assert lire(base, "chef", membre_id=base["principale"].id).status_code == 404
    assert lire(base, etat="inconnu").status_code == 422


def test_at_most_5000_with_a_flag(base, monkeypatch):
    assert tableaux.POINTS_MAX == 5000
    monkeypatch.setattr(tableaux, "POINTS_MAX", 3)

    corps = lire(base).json()

    assert (len(corps["points"]), corps["coupe"]) == (3, True)
    assert (len(corps["sans_position"]), corps["sans_position_coupe"]) == (2, False)
