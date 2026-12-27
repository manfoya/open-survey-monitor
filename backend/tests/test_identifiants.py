import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.users import User
from tests.fabriques import MOT_DE_PASSE, admin, compte, entetes

client = TestClient(app)
URL = "/api/v1/admin/comptes"
LOGIN = "/api/v1/auth/login"


def creer(moi, identifiant):
    return client.post(
        URL, headers=entetes(moi), json={"username": identifiant, "password": MOT_DE_PASSE}
    )


@pytest.mark.parametrize("identifiant", [
    "ab", "a" * 31, "1agent", ".agent", "agent fictif", "agént", "agent@fictif", "\u212Agent",
])
def test_an_identifier_outside_the_rule_is_refused(db, identifiant):
    reponse = creer(admin(db), identifiant)

    assert reponse.status_code == 422
    assert "en commençant par une lettre" in reponse.json()["detail"][0]["msg"]


def test_identifiers_are_stored_in_lowercase_and_login_ignores_case(db):
    moi = admin(db)

    assert creer(moi, "Agent.Fictif-1_A").json()["username"] == "agent.fictif-1_a"
    assert creer(moi, "AGENT.FICTIF-1_A").status_code == 409

    reponse = client.post(LOGIN, data={"username": "AGENT.fictif-1_a", "password": MOT_DE_PASSE})
    assert reponse.status_code == 200


def test_an_older_identifier_outside_the_rule_still_works(db):
    compte(db, "é x")

    reponse = client.post(LOGIN, data={"username": "É X", "password": MOT_DE_PASSE})

    assert reponse.status_code == 200
    assert db.query(User).one().username == "é x"
