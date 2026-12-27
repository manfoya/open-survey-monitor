import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.enquetes import Enquete, Membre, Niveau, TypeSource
from app.models.users import RoleEnum, User
from tests.fabriques import compte, entetes

client = TestClient(app)

ROUTES = [
    "/api/v1/users/", "/api/v1/users/all", "/api/v1/users/code/X1", "/api/v1/users/1",
    "/api/v1/maps/zones/", "/api/v1/settings/", "/api/v1/variables/",
    "/api/v1/variables/builder-config", "/api/v1/quotas/", "/api/v1/dictionary/",
    "/api/v1/stats/dashboard", "/api/v1/messages/", "/api/v1/surveys/",
]


@pytest.fixture
def directeur(db):
    return compte(db, "directeur.fictif", role=RoleEnum.directeur)


@pytest.mark.parametrize("champs", [{"est_admin": True}, {}], ids=["admin", "sans-role"])
@pytest.mark.parametrize("route", ROUTES)
def test_old_routes_are_refused(db, champs, route):
    user = compte(db, "compte.fictif", **champs)

    assert client.get(route, headers=entetes(user)).status_code == 403


@pytest.mark.parametrize("champs", [{"est_admin": True}, {}], ids=["admin", "sans-role"])
def test_me_stays_available(db, champs):
    user = compte(db, "compte.fictif", **champs)

    assert client.get("/api/v1/users/me", headers=entetes(user)).status_code == 200


@pytest.mark.parametrize("route", ["/api/v1/users/", "/api/v1/variables/", "/api/v1/settings/"])
def test_old_routes_stay_open_to_accounts_with_a_role(directeur, route):
    assert client.get(route, headers=entetes(directeur)).status_code == 200


def test_old_user_routes_hide_accounts_without_role(db, directeur):
    admin = compte(db, "admin.fictif", est_admin=True)
    headers = entetes(directeur)

    for route in ["/api/v1/users/", "/api/v1/users/all"]:
        assert admin.username not in client.get(route, headers=headers).text
    url = f"/api/v1/users/{admin.id}"
    assert client.get(url, headers=headers).status_code == 404
    assert client.put(url, headers=headers, json={"password": "Autre-mot-de-passe-1"}).status_code == 404
    assert client.delete(url, headers=headers).status_code == 404


def test_old_delete_refuses_a_survey_member(db, directeur):
    agent = compte(db, "agent.fictif", role=RoleEnum.agent)
    enquete = Enquete(nom="Enquête fictive", type_source=TypeSource.cspro)
    db.add(enquete)
    db.flush()
    niveau = Niveau(enquete_id=enquete.id, position=1, nom="Haut")
    db.add(niveau)
    db.flush()
    db.add(Membre(user_id=agent.id, enquete_id=enquete.id, niveau_id=niveau.id))
    db.commit()

    response = client.delete(f"/api/v1/users/{agent.id}", headers=entetes(directeur))

    assert response.status_code == 400
    assert db.query(User).filter(User.id == agent.id).count() == 1
