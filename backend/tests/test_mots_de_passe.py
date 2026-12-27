import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.users import RoleEnum, User
from scripts.initial_data import init_db
from tests.fabriques import admin, compte, entetes

client = TestClient(app)

# "é" occupe 2 octets en UTF-8.
ACCEPTES = ["a" * 8, "a" * 72, "é" * 36]
REFUSES = ["a" * 7, "a" * 73, "é" * 37, " " * 8]


def codes(db, password, numero):
    """Codes des quatre routes qui créent un mot de passe."""
    moi = db.query(User).filter_by(username="admin.fictif").first() or admin(db)
    chef = db.query(User).filter_by(username="directeur").first() or compte(
        db, "directeur", role=RoleEnum.directeur)
    cible = compte(db, f"cible{numero}", role=RoleEnum.agent)
    return [
        client.post("/api/v1/admin/comptes", headers=entetes(moi),
                    json={"username": f"admin{numero}", "password": password}).status_code,
        client.patch(f"/api/v1/admin/comptes/{cible.id}", headers=entetes(moi),
                     json={"password": password}).status_code,
        client.post("/api/v1/users/", headers=entetes(chef),
                    json={"username": f"ancien{numero}", "password": password}).status_code,
        client.put(f"/api/v1/users/{cible.id}", headers=entetes(chef),
                   json={"password": password}).status_code,
    ]


def test_valid_passwords_are_accepted_everywhere(db):
    for numero, password in enumerate(ACCEPTES):
        assert codes(db, password, numero) == [201, 200, 200, 200]


def test_invalid_passwords_are_refused_everywhere(db):
    for numero, password in enumerate(REFUSES):
        assert codes(db, password, numero) == [422, 422, 422, 422]


def test_empty_password_in_old_update_changes_nothing(db):
    chef = compte(db, "directeur", role=RoleEnum.directeur)
    cible = compte(db, "cible", role=RoleEnum.agent)
    avant = cible.password_hash

    reponse = client.put(f"/api/v1/users/{cible.id}", headers=entetes(chef), json={"password": ""})

    db.refresh(cible)
    assert (reponse.status_code, cible.password_hash) == (200, avant)


@pytest.mark.parametrize("password", ["a" * 7, "a" * 73])
def test_first_admin_password_follows_the_same_rules(db, first_user_env, monkeypatch, password):
    monkeypatch.setenv("FIRST_USER_PASSWORD", password)

    with pytest.raises(SystemExit, match="FIRST_USER_PASSWORD est refusé") as erreur:
        init_db(db)

    assert password not in str(erreur.value)
    assert db.query(User).count() == 0


def test_refused_password_is_not_echoed(db):
    moi = admin(db)
    secret = "court77"

    reponse = client.post("/api/v1/admin/comptes", headers=entetes(moi),
                          json={"username": "personne", "password": secret})

    assert reponse.status_code == 422
    assert secret not in reponse.text
