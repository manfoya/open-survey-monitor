"""Qui est connecté."""

from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.main import app
from tests.fabriques import admin, compte, enquete, entetes, membre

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


def test_the_admin_sees_the_survey_names_of_each_account(db):
    patron = admin(db)
    alpha = enquete(db, nom="Alpha fictive")
    membre(db, alpha, "personne.fictive", 1)
    beta = enquete(db, nom="Beta fictive")
    ancien = membre(db, beta, "ancien.fictif", 1)
    ancien.retire_le = datetime.now(timezone.utc)
    db.commit()

    comptes = client.get("/api/v1/admin/comptes", headers=entetes(patron)).json()

    assert {c["username"]: c["enquetes"] for c in comptes} == {
        "admin.fictif": [], "personne.fictive": ["Alpha fictive"], "ancien.fictif": [],
    }
