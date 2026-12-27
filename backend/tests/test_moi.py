"""Qui est connecté."""

from fastapi.testclient import TestClient

from app.main import app
from tests.fabriques import admin, compte, entetes

client = TestClient(app)


def test_tells_who_is_logged_in_without_the_password(db):
    for user, est_admin in [(admin(db), True), (compte(db, "personne.fictive"), False)]:
        corps = client.get("/api/v1/auth/moi", headers=entetes(user)).json()

        assert corps == {
            "id": user.id, "username": user.username, "est_admin": est_admin, "est_actif": True
        }


def test_refused_without_a_valid_session(db):
    user = compte(db, "personne.fictive")
    jeton = entetes(user)
    user.est_actif = False
    db.commit()

    assert client.get("/api/v1/auth/moi", headers=jeton).status_code == 401
    assert client.get("/api/v1/auth/moi").status_code == 401
