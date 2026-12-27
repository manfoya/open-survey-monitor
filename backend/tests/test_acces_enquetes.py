from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.fabriques import URL, admin, compte, enquete, entetes, membre, url

client = TestClient(app)
LECTURES = ["", "/moi", "/niveaux"]


@pytest.fixture
def base(db):
    objet = enquete(db)
    chef = membre(db, objet, "principale.fictive", 1)
    agent = membre(db, objet, "agent.fictif", 2, chef=chef, droits=["collecter"], code_agent="A1")
    return objet, chef, agent


@pytest.mark.parametrize("suite", LECTURES)
def test_member_reads_their_survey(base, suite):
    objet, _, agent = base

    assert client.get(url(objet, suite), headers=entetes(agent.user)).status_code == 200


def test_me_gives_level_and_rights(base):
    objet, chef, agent = base

    moi = client.get(url(objet, "/moi"), headers=entetes(agent.user)).json()

    assert moi["niveau"]["position"] == 2
    assert moi["niveau"]["droits"] == ["collecter"]
    assert (moi["chef_id"], moi["code_agent"]) == (chef.id, "A1")


@pytest.mark.parametrize("suite", LECTURES)
def test_non_member_gets_404(db, base, suite):
    objet = base[0]
    personne = compte(db, "etrangere.fictive")

    assert client.get(url(objet, suite), headers=entetes(personne)).status_code == 404


@pytest.mark.parametrize("suite", LECTURES)
def test_removed_member_gets_404(db, base, suite):
    objet, _, agent = base
    agent.retire_le = datetime.now(timezone.utc)
    db.commit()
    headers = entetes(agent.user)

    assert client.get(url(objet, suite), headers=headers).status_code == 404
    assert client.get(f"{URL}/", headers=headers).json() == []


@pytest.mark.parametrize("suite", LECTURES)
def test_admin_is_refused(db, base, suite):
    assert client.get(url(base[0], suite), headers=entetes(admin(db))).status_code == 403


def test_my_surveys_only(db, base):
    objet, _, agent = base
    enquete(db, nom="Autre enquête fictive")

    liste = client.get(f"{URL}/", headers=entetes(agent.user)).json()

    assert [e["id"] for e in liste] == [objet.id]
