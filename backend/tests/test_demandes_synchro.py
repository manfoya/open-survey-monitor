from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.core.database import SessionLocal
from app.main import app
from app.models.donnees import EtatSynchro, OrigineSynchro, Synchro
from app.models.enquetes import StatutEnquete
from app.services.synchro import marquer_interrompues, planifier, prendre_en_charge
from tests.fabriques import ADMIN_URL, admin, entetes, url
from tests.source_fictive import enquete_prete, source, synchroniser  # noqa: F401

client = TestClient(app)


@pytest.fixture
def base(db, source):
    return enquete_prete(db)


def lancer(objet, membre):
    return client.post(url(objet, "/synchros"), headers=entetes(membre.user))


def test_button_creates_a_request(db, base):
    objet, chef, _ = base

    reponse = lancer(objet, chef)

    assert reponse.status_code == 201
    assert (reponse.json()["etat"], reponse.json()["origine"]) == ("en_attente", "manuelle")
    assert reponse.json()["lues"] == 0


def test_launching_requires_the_right_to_manage_rules(base):
    objet, _, agent = base

    assert lancer(objet, agent).status_code == 403
    assert client.get(url(objet, "/synchros"), headers=entetes(agent.user)).status_code == 403


@pytest.mark.parametrize("statut", [StatutEnquete.preparation, StatutEnquete.terminee])
def test_only_active_surveys_can_be_launched(db, base, statut):
    objet, chef, _ = base
    objet.statut = statut
    db.commit()

    assert lancer(objet, chef).status_code == 409


def test_two_simultaneous_requests_give_one_sync(db, base):
    objet, chef, _ = base
    headers = entetes(chef.user)
    adresse = url(objet, "/synchros")

    with ThreadPoolExecutor(2) as fils:
        codes = list(fils.map(lambda _: client.post(adresse, headers=headers).status_code, range(2)))

    assert sorted(codes) == [201, 409]
    assert db.query(Synchro).count() == 1


@pytest.mark.parametrize("etat", [EtatSynchro.en_attente, EtatSynchro.en_cours])
def test_database_refuses_a_second_active_sync(db, base, etat):
    objet = base[0]
    for _ in range(2):
        db.add(Synchro(enquete_id=objet.id, origine=OrigineSynchro.manuelle, etat=etat))

    with pytest.raises(IntegrityError):
        db.commit()


def test_a_request_is_taken_only_once(db, base):
    lancer(base[0], base[1])

    def prendre(_):
        with SessionLocal() as session:
            return prendre_en_charge(session)

    with ThreadPoolExecutor(2) as fils:
        pris = list(fils.map(prendre, range(2)))

    assert len([p for p in pris if p]) == 1


def test_interrupted_sync_fails_on_restart(db, base):
    lancer(base[0], base[1])
    synchro_id = prendre_en_charge(db)

    marquer_interrompues(db)

    synchro = db.get(Synchro, synchro_id)
    assert synchro.etat == EtatSynchro.echec and "interrompue" in synchro.erreur
    assert lancer(base[0], base[1]).status_code == 201


def test_waiting_request_survives_a_restart(db, base):
    lancer(base[0], base[1])

    marquer_interrompues(db)

    assert db.query(Synchro).one().etat == EtatSynchro.en_attente


def planification(objet, membre, minutes):
    return client.put(
        url(objet, "/planification"), headers=entetes(membre.user),
        json={"intervalle_minutes": minutes},
    )


@pytest.mark.parametrize("minutes, code", [(15, 200), (None, 200), (14, 422), (0, 422)])
def test_interval_is_at_least_fifteen_minutes(base, minutes, code):
    assert planification(base[0], base[1], minutes).status_code == code


def test_planning_requires_the_right(base):
    assert planification(base[0], base[2], 15).status_code == 403


def test_planning_is_disabled_by_default(db, base):
    planifier(db)

    assert db.query(Synchro).count() == 0


def test_due_sync_is_requested_once(db, base):
    objet, chef, _ = base
    planification(objet, chef, 60)

    planifier(db)
    planifier(db)

    assert db.query(Synchro).one().origine == OrigineSynchro.planifiee


@pytest.mark.parametrize("age, attendu", [(30, 1), (90, 2)])
def test_next_sync_waits_for_the_interval(db, base, age, attendu):
    objet, chef, _ = base
    planification(objet, chef, 60)
    synchro = synchroniser(db, objet)
    synchro.demandee_le = datetime.now(timezone.utc) - timedelta(minutes=age)
    db.commit()

    planifier(db)

    assert db.query(Synchro).count() == attendu


def test_inactive_surveys_are_not_planned(db, base):
    objet, chef, _ = base
    planification(objet, chef, 15)
    objet.statut = StatutEnquete.terminee
    db.commit()

    planifier(db)

    assert db.query(Synchro).count() == 0


def test_admin_sees_sync_states_only(db, base):
    objet = base[0]
    synchroniser(db, objet)
    moi = entetes(admin(db))

    reponse = client.get(f"{ADMIN_URL}/{objet.id}/synchros", headers=moi)

    assert reponse.json()[0]["etat"] == "reussie"
    assert client.get(url(objet, "/synchros"), headers=moi).status_code == 403
