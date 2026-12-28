"""Messages d'une enquête."""

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app
from app.models.enquetes import StatutEnquete
from tests.fabriques import admin, compte, enquete, entetes, membre, niveau, url
from tests.test_migration import AVANT_NETTOYAGE, alembic

client = TestClient(app)


@pytest.fixture
def base(db):
    """principale > chef_a > agent_a, et principale > chef_b > agent_b."""
    objet = enquete(db, niveaux=3)
    principale = membre(db, objet, "principale", 1)
    chef_a = membre(db, objet, "chef_a", 2, principale, droits=["envoyer_messages"])
    chef_b = membre(db, objet, "chef_b", 2, principale)
    agent_a = membre(db, objet, "agent_a", 3, chef_a)
    agent_b = membre(db, objet, "agent_b", 3, chef_b)
    return {"objet": objet, "principale": principale, "chef_a": chef_a,
            "chef_b": chef_b, "agent_a": agent_a, "agent_b": agent_b}


def envoyer(base, qui, cible="tous", titre="Titre fictif", contenu="Contenu fictif", **champs):
    return client.post(
        url(base["objet"], "/messages"), headers=entetes(base[qui].user),
        json={"cible": cible, "titre": titre, "contenu": contenu, **champs},
    )


def lire(base, qui, **parametres):
    return client.get(
        url(base["objet"], "/messages"), headers=entetes(base[qui].user), params=parametres
    )


def recus_par(base):
    qui = ["principale", "chef_a", "chef_b", "agent_a", "agent_b"]
    return {
        nom for nom in qui
        if any(not m["envoye_par_moi"] for m in lire(base, nom).json()["elements"])
    }


def test_first_level_writes_to_everyone(base):
    reponse = envoyer(base, "principale", contenu="=1+1 <b>brut</b>")

    assert reponse.status_code == 201
    assert recus_par(base) == {"chef_a", "chef_b", "agent_a", "agent_b"}
    message = lire(base, "agent_b").json()["elements"][0]
    assert message["contenu"] == "=1+1 <b>brut</b>"
    assert (message["expediteur"], message["cible"], message["envoye_par_moi"]) == (
        "principale", "tous", False
    )
    assert message["envoye_le"]
    assert lire(base, "principale").json()["elements"][0]["envoye_par_moi"] is True


def test_others_write_below_only(base):
    envoyer(base, "chef_a")

    assert recus_par(base) == {"agent_a"}


@pytest.mark.parametrize("qui, position, attendus", [
    ("principale", 2, {"chef_a", "chef_b"}),
    ("principale", 3, {"agent_a", "agent_b"}),
    ("chef_a", 3, {"agent_a"}),
])
def test_to_a_level(db, base, qui, position, attendus):
    cible = niveau(db, base["objet"], position)

    reponse = envoyer(base, qui, "niveau", niveau_id=cible.id)

    assert reponse.json()["cible_nom"] == cible.nom
    assert recus_par(base) == attendus


def test_to_one_person(base):
    reponse = envoyer(base, "chef_a", "membre", membre_id=base["agent_a"].id)

    assert reponse.json()["cible_nom"] == "agent_a"
    assert recus_par(base) == {"agent_a"}


def test_nobody_above_or_beside(db, base):
    for nom in ["principale", "chef_b", "agent_b", "chef_a"]:
        assert envoyer(base, "chef_a", "membre", membre_id=base[nom].id).status_code == 404
    for position in [1, 2]:
        cible = niveau(db, base["objet"], position).id
        assert envoyer(base, "chef_a", "niveau", niveau_id=cible).status_code == 403
    assert envoyer(base, "chef_a", "niveau", niveau_id=999999).status_code == 404
    assert lire(base, "principale").json()["total"] == 0


def test_sending_requires_the_right(db, base):
    assert envoyer(base, "agent_a").status_code == 403
    assert client.post(
        url(base["objet"], "/messages"), headers=entetes(admin(db)), json={}
    ).status_code == 403


def test_recipients_are_fixed_when_sent(db, base):
    envoyer(base, "chef_a")
    base["nouvel"] = membre(db, base["objet"], "nouvel", 3, base["chef_a"])
    base["agent_b"].chef_id = base["chef_a"].id
    db.commit()

    assert lire(base, "nouvel").json()["total"] == 0
    assert lire(base, "agent_b").json()["total"] == 0
    assert lire(base, "agent_a").json()["total"] == 1


def test_a_removed_member_has_no_access_and_receives_nothing(db, base):
    envoyer(base, "chef_a")
    base["agent_a"].retire_le = datetime.now(timezone.utc)
    db.commit()

    assert lire(base, "agent_a").status_code == 404
    # Plus personne à qui écrire.
    assert envoyer(base, "chef_a").status_code == 400


@pytest.mark.parametrize("champs", [
    {"titre": "x" * 201}, {"contenu": "x" * 2001}, {"titre": "  "}, {"contenu": "\u0000"},
    {"cible": "niveau"}, {"cible": "membre"}, {"membre_id": 1}, {"cible": "autre"},
])
def test_invalid_messages(base, champs):
    assert envoyer(base, "principale", **champs).status_code == 422


def test_length_limits_are_accepted_and_the_list_is_paginated(base):
    envoyer(base, "principale", titre="x" * 200, contenu="y" * 2000)
    envoyer(base, "principale", titre="Second")

    page = lire(base, "agent_a", taille=1).json()

    assert (page["total"], page["elements"][0]["titre"]) == (2, "Second")


def test_nothing_is_sent_in_a_finished_survey(db, base):
    envoyer(base, "principale")
    base["objet"].statut = StatutEnquete.terminee
    db.commit()

    assert envoyer(base, "principale").status_code == 409
    assert lire(base, "agent_a").json()["total"] == 1


def test_old_messages_are_kept_through_the_renaming(db, database):
    expediteur = compte(db, "ancien.expediteur").id
    db.close()
    alembic("downgrade", AVANT_NETTOYAGE)
    try:
        with database.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO ancien_messages (sender_id, title, content) "
                    "VALUES (:s, 'Ancien', 'Contenu fictif')"
                ),
                {"s": expediteur},
            )

        alembic("downgrade", "d9f1b3a7c260")
        with database.connect() as conn:
            assert conn.execute(text("SELECT title FROM messages")).scalar() == "Ancien"

        alembic("upgrade", AVANT_NETTOYAGE)
        with database.connect() as conn:
            assert conn.execute(text("SELECT title FROM ancien_messages")).scalar() == "Ancien"
    finally:
        alembic("upgrade", AVANT_NETTOYAGE)
        with database.begin() as conn:
            conn.execute(text("TRUNCATE ancien_messages"))
        alembic("upgrade", "head")
