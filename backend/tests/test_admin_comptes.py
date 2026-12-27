import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.fabriques import MOT_DE_PASSE, admin, compte, entetes

client = TestClient(app)
URL = "/api/v1/admin/comptes"


@pytest.fixture
def moi(db):
    return admin(db)


def test_admin_creates_and_lists_accounts(moi):
    reponse = client.post(
        URL, headers=entetes(moi), json={"username": "personne.fictive", "password": MOT_DE_PASSE}
    )

    assert reponse.status_code == 201
    assert reponse.json()["est_admin"] is False
    assert "password" not in reponse.text
    liste = client.get(URL, headers=entetes(moi)).json()
    assert [c["username"] for c in liste] == ["admin.fictif", "personne.fictive"]


def test_duplicate_username_is_refused(moi):
    donnees = {"username": moi.username, "password": MOT_DE_PASSE}

    assert client.post(URL, headers=entetes(moi), json=donnees).status_code == 409


def test_admin_routes_are_refused_to_others(db):
    personne = compte(db, "personne.fictive")

    assert client.get(URL, headers=entetes(personne)).status_code == 403
    assert client.get(URL).status_code == 401


def test_admin_deactivates_and_reactivates_an_account(db, moi):
    personne = compte(db, "personne.fictive")
    url = f"{URL}/{personne.id}"

    for est_actif in [False, True]:
        reponse = client.patch(url, headers=entetes(moi), json={"est_actif": est_actif})
        assert reponse.json()["est_actif"] is est_actif


def test_another_admin_can_be_deactivated(db, moi):
    autre = admin(db, "autre.admin.fictif")

    reponse = client.patch(f"{URL}/{autre.id}", headers=entetes(moi), json={"est_actif": False})

    assert reponse.status_code == 200


def test_last_active_admin_cannot_deactivate_itself(db, moi):
    compte(db, "admin.inactif", est_admin=True, est_actif=False)

    reponse = client.patch(f"{URL}/{moi.id}", headers=entetes(moi), json={"est_actif": False})

    assert reponse.status_code == 409
