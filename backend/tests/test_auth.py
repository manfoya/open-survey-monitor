import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.users import User
from scripts.initial_data import init_db

LOGIN_URL = "/api/v1/auth/login"


@pytest.fixture
def client(db, first_user_env):
    init_db(db)
    return TestClient(app)


def test_login_returns_a_usable_token(client, first_user_env):
    response = client.post(LOGIN_URL, data=first_user_env)

    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"

    token = response.json()["access_token"]
    me = client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["username"] == first_user_env["username"]
    assert me.json()["est_admin"] is True
    assert me.json()["role"] is None


@pytest.mark.parametrize(
    "credentials",
    [
        {"username": "directrice.fictive", "password": "mauvais-mot-de-passe"},
        {"username": "personne.inconnue", "password": "Mot-de-passe-fictif-1"},
        # Ancien compte par défaut
        {"username": "admin", "password": "admin123"},
    ],
)
def test_login_is_refused(client, credentials):
    response = client.post(LOGIN_URL, data=credentials)

    assert response.status_code == 401


def test_inactive_account_cannot_log_in(client, db, first_user_env):
    db.query(User).update({User.est_actif: False})
    db.commit()

    assert client.post(LOGIN_URL, data=first_user_env).status_code == 401


def test_token_of_a_deactivated_account_is_refused(client, db, first_user_env):
    token = client.post(LOGIN_URL, data=first_user_env).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/v1/users/me", headers=headers).status_code == 200

    db.query(User).update({User.est_actif: False})
    db.commit()

    assert client.get("/api/v1/users/me", headers=headers).status_code == 401
