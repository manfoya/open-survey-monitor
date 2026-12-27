"""Hiérarchies à 2 et 5 niveaux, et étanchéité entre deux enquêtes."""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.fabriques import (
    ADMIN_URL, MOT_DE_PASSE, admin, compte, enquete, entetes, membre, niveau, url,
)

client = TestClient(app)


@pytest.mark.parametrize("taille", [2, 5])
def test_full_hierarchy_through_the_api(db, taille):
    """Tout passe par l'API, de la création de l'enquête à son activation."""
    moi = entetes(admin(db))
    personnes = [compte(db, f"niveau{n}") for n in range(1, taille + 1)]
    cree = client.post(ADMIN_URL, headers=moi, json={"nom": "Fictive", "type_source": "cspro"})
    enquete_url = f"{ADMIN_URL}/{cree.json()['id']}"
    ids = [client.get(f"{enquete_url}/niveaux", headers=moi).json()[0]["id"]]
    for position in range(2, taille + 1):
        reponse = client.post(
            f"{enquete_url}/niveaux", headers=moi,
            json={"nom": f"N{position}", "droits": ["gerer_membres"]},
        )
        ids.append(reponse.json()["id"])
    client.put(f"{enquete_url}/responsable", headers=moi, json={"username": "niveau1"})
    assert client.patch(enquete_url, headers=moi, json={"statut": "active"}).status_code == 200

    # Chacun ajoute la personne placée juste sous lui.
    membres_url = f"/api/v1/enquetes/{cree.json()['id']}/membres"
    for position in range(2, taille + 1):
        reponse = client.post(
            membres_url, headers=entetes(personnes[position - 2]),
            json={"username": f"niveau{position}", "niveau_id": ids[position - 1]},
        )
        assert reponse.status_code == 201

    for rang, personne in enumerate(personnes):
        visibles = client.get(membres_url, headers=entetes(personne)).json()
        assert {m["username"] for m in visibles} == {p.username for p in personnes[rang:]}
    assert client.post("/api/v1/auth/login",
                       data={"username": "niveau1", "password": MOT_DE_PASSE}).status_code == 200


@pytest.fixture
def deux(db):
    donnees = {}
    for nom in ["a", "b"]:
        objet = enquete(db, nom=f"Enquête fictive {nom}")
        chef = membre(db, objet, f"chef.{nom}", 1)
        agent = membre(db, objet, f"agent.{nom}", 2, chef)
        donnees[nom] = {"enquete": objet, "chef": chef, "agent": agent}
    return donnees


@pytest.mark.parametrize("suite", ["", "/moi", "/niveaux", "/membres"])
def test_nothing_of_the_other_survey_can_be_read(deux, suite):
    headers = entetes(deux["a"]["chef"].user)

    assert client.get(url(deux["b"]["enquete"], suite), headers=headers).status_code == 404
    assert ".b" not in client.get(url(deux["a"]["enquete"], suite), headers=headers).text


def test_ids_of_the_other_survey_are_useless(db, deux):
    a, b = deux["a"], deux["b"]
    headers = entetes(a["chef"].user)
    niveau_b = niveau(db, b["enquete"], 2).id
    niveau_a = niveau(db, a["enquete"], 2).id
    compte(db, "recrue")
    membres_a = url(a["enquete"], "/membres")

    essais = {
        "modifier un membre": client.patch(
            f"{membres_a}/{b['agent'].id}", headers=headers, json={"code_agent": None}),
        "retirer un membre": client.delete(f"{membres_a}/{b['agent'].id}", headers=headers),
        "niveau": client.post(
            membres_a, headers=headers, json={"username": "recrue", "niveau_id": niveau_b}),
        "chef": client.post(
            membres_a, headers=headers,
            json={"username": "recrue", "niveau_id": niveau_a, "chef_id": b["chef"].id}),
        "supprimer un niveau": client.delete(
            url(a["enquete"], f"/niveaux/{niveau_b}"), headers=headers),
    }

    assert {nom: r.status_code for nom, r in essais.items()} == {
        "modifier un membre": 404, "retirer un membre": 404, "niveau": 404,
        "chef": 400, "supprimer un niveau": 404,
    }
