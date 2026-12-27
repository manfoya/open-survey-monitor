import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.enquetes import TOUS_LES_DROITS
from tests.fabriques import enquete, entetes, membre, niveau, url

client = TestClient(app)


@pytest.fixture
def base(db):
    objet = enquete(db, niveaux=3)
    chef = membre(db, objet, "principale.fictive", 1)
    second = membre(db, objet, "second.fictif", 2, chef=chef, droits=TOUS_LES_DROITS)
    return objet, chef, second


def essais(db, objet, headers):
    """Ajout, modification et suppression d'un niveau sans membre."""
    libre = niveau(db, objet, 3).id
    return [
        client.patch(url(objet, f"/niveaux/{libre}"), headers=headers,
                     json={"nom": "Terrain", "droits": ["collecter"], "multi_enquetes": True}),
        client.delete(url(objet, f"/niveaux/{libre}"), headers=headers),
        client.post(url(objet, "/niveaux"), headers=headers, json={"nom": "Nouveau"}),
    ]


def test_principal_manages_levels(db, base):
    objet, chef, _ = base

    assert [r.status_code for r in essais(db, objet, entetes(chef.user))] == [200, 204, 201]


def test_others_cannot_manage_levels_even_with_every_right(db, base):
    objet, _, second = base

    assert [r.status_code for r in essais(db, objet, entetes(second.user))] == [403, 403, 403]


def test_renaming_levels_changes_no_permission(db, base):
    objet, chef, second = base
    niveau(db, objet, 1).nom = "Enquêteur"
    niveau(db, objet, 2).nom = "Directeur"
    db.commit()
    donnees = {"nom": "Nouveau"}

    refuse = client.post(url(objet, "/niveaux"), headers=entetes(second.user), json=donnees)
    accepte = client.post(url(objet, "/niveaux"), headers=entetes(chef.user), json=donnees)

    assert (refuse.status_code, accepte.status_code) == (403, 201)
