"""Nombre de soumissions par jour d'entretien et par validité."""

from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests import fabriques
from tests.fabriques import admin, entetes, url

client = TestClient(app)


@pytest.fixture
def base(db):
    """principale > chef > agent ; une autre enquête à côté. Fuseau : UTC+1."""
    objet = fabriques.enquete(db, niveaux=3, statut="active")
    principale = fabriques.membre(db, objet, "principale.fictive", 1)
    chef = fabriques.membre(db, objet, "chef.fictif", 2, principale)
    agent = fabriques.membre(db, objet, "agent.fictif", 3, chef)
    autre = fabriques.enquete(db, nom="Autre enquête fictive")
    lundi, mardi = date(2026, 1, 5), date(2026, 1, 6)
    fiches = [
        (agent, "valide", {"date_entretien": lundi}),
        (agent, "invalide", {"date_entretien": lundi}),
        (chef, "a_evaluer", {"date_entretien": mardi}),
        # Sans date d'entretien : 23 h 30 UTC le lundi, soit mardi à Porto-Novo.
        (agent, "valide", {"debut": datetime(2026, 1, 5, 23, 30, tzinfo=timezone.utc)}),
        (agent, "valide", {}),
        (principale, "valide", {"date_entretien": lundi}),
        (None, "a_evaluer", {}),
        (agent, None, {"date_entretien": lundi}),                       # partielle
        (agent, "valide", {"date_entretien": lundi,
                           "supprimee_le": datetime(2026, 2, 1, tzinfo=timezone.utc)}),
    ]
    for numero, (qui, validite, champs) in enumerate(fiches):
        fabriques.soumission(db, objet, f"s{numero}", qui, validite=validite, **champs)
    fabriques.soumission(db, autre, "ailleurs", validite="valide", date_entretien=lundi)
    return {"enquete": objet, "principale": principale, "chef": chef, "agent": agent}


def lire(base, user):
    return client.get(url(base["enquete"], "/soumissions/par-jour"), headers=entetes(user))


def resume(nombres):
    return (nombres["valides"], nombres["invalides"], nombres["a_evaluer"])


@pytest.mark.parametrize("qui, jours, sans_date", [
    ("principale", [("2026-01-05", (2, 1, 0)), ("2026-01-06", (1, 0, 1))], (1, 0, 1)),
    ("chef", [("2026-01-05", (1, 1, 0)), ("2026-01-06", (1, 0, 1))], (1, 0, 0)),
    ("agent", [("2026-01-05", (1, 1, 0)), ("2026-01-06", (1, 0, 0))], (1, 0, 0)),
])
def test_counts_per_interview_day_follow_the_hierarchy(base, qui, jours, sans_date):
    reponse = lire(base, base[qui].user).json()

    assert [(j["jour"], resume(j)) for j in reponse["jours"]] == jours
    assert resume(reponse["sans_date"]) == sans_date


def test_the_admin_sees_nothing(db, base):
    assert lire(base, admin(db)).status_code == 403
