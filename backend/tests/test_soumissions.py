from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.fabriques import admin, compte, enquete, entetes, membre, soumission, url

client = TestClient(app)


@pytest.fixture
def base(db):
    """principale > chef_a > agent_a, et principale > chef_b > agent_b."""
    objet = enquete(db, niveaux=3)
    principale = membre(db, objet, "principale", 1)
    chef_a = membre(db, objet, "chef_a", 2, principale)
    chef_b = membre(db, objet, "chef_b", 2, principale)
    agent_a = membre(db, objet, "agent_a", 3, chef_a)
    agent_b = membre(db, objet, "agent_b", 3, chef_b)
    for nom, auteur in [("chef_a", chef_a), ("agent_a", agent_a), ("agent_b", agent_b)]:
        soumission(db, objet, nom, auteur)
    soumission(db, objet, "sans_membre", code_agent="INCONNU")
    return {"enquete": objet, "principale": principale, "chef_a": chef_a,
            "chef_b": chef_b, "agent_a": agent_a, "agent_b": agent_b}


def lire(base, qui, **parametres):
    return client.get(
        url(base["enquete"], "/soumissions"), headers=entetes(base[qui].user), params=parametres
    )


def ids(base, qui, **parametres):
    return {e["id_source"] for e in lire(base, qui, **parametres).json()["elements"]}


@pytest.mark.parametrize("qui, attendues", [
    ("principale", {"chef_a", "agent_a", "agent_b", "sans_membre"}),
    ("chef_a", {"chef_a", "agent_a"}),
    ("chef_b", {"agent_b"}),
    ("agent_a", {"agent_a"}),
])
def test_visibility_follows_the_hierarchy(base, qui, attendues):
    assert ids(base, qui) == attendues


def test_submissions_of_a_removed_member_stay_visible_above(db, base):
    base["agent_a"].retire_le = datetime.now(timezone.utc)
    db.commit()

    assert ids(base, "chef_a") == {"chef_a", "agent_a"}
    assert ids(base, "chef_b") == {"agent_b"}


def test_list_is_paginated(base):
    premiere = lire(base, "principale", taille=3).json()
    seconde = lire(base, "principale", taille=3, page=2).json()

    assert (premiere["total"], len(premiere["elements"]), len(seconde["elements"])) == (4, 3, 1)
    assert lire(base, "principale", taille=201).status_code == 422


def test_deleted_submissions_are_hidden_unless_asked(db, base):
    soumission(db, base["enquete"], "supprimee", base["agent_a"],
               supprimee_le=datetime.now(timezone.utc))

    assert "supprimee" not in ids(base, "chef_a")
    assert "supprimee" in ids(base, "chef_a", inclure_supprimees=True)


def test_admin_and_outsiders_see_no_submission(db, base):
    adresse = url(base["enquete"], "/soumissions")

    assert client.get(adresse, headers=entetes(admin(db))).status_code == 403
    assert client.get(adresse, headers=entetes(compte(db, "personne"))).status_code == 404


def test_another_survey_is_never_mixed_in(db, base):
    autre = enquete(db, nom="Autre")
    chef = membre(db, autre, "autre_chef", 1)
    etrangere = soumission(db, autre, "agent_a", chef, reponses={"q": "autre"})

    elements = lire(base, "principale").json()["elements"]

    assert len(elements) == 4 and etrangere.id not in [e["id"] for e in elements]
    assert client.get(url(autre, "/soumissions"),
                      headers=entetes(base["principale"].user)).status_code == 404
