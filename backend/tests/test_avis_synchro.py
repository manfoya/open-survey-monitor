"""Les avis de synchro : un échec, un retard."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.donnees import EtatSynchro, OrigineSynchro, Synchro
from app.models.enquetes import Membre, StatutEnquete
from tests import fabriques

client = TestClient(app)


@pytest.fixture
def base(db):
    objet = fabriques.enquete(db, statut=StatutEnquete.active)
    objet.synchro_intervalle_minutes = 60
    db.commit()
    return {
        "objet": objet,
        "chef": fabriques.entetes(fabriques.membre(db, objet, "chef", 1).user),
        "admin": fabriques.entetes(fabriques.admin(db)),
    }


def synchro(db, objet, etat, il_y_a):
    moment = datetime.now(timezone.utc) - timedelta(minutes=il_y_a)
    fini = etat in (EtatSynchro.reussie, EtatSynchro.echec)
    db.add(Synchro(
        enquete_id=objet.id, origine=OrigineSynchro.planifiee, etat=etat,
        demandee_le=moment, fin=moment if fini else None,
    ))
    db.commit()


def lire(base):
    """Le même avis pour le responsable et dans la liste de l'admin."""
    responsable = client.get(
        fabriques.url(base["objet"], "/synchros/avis"), headers=base["chef"]
    ).json()
    liste = client.get("/api/v1/admin/enquetes", headers=base["admin"]).json()
    assert liste[0]["avis_synchro"] == responsable
    return responsable["echec"], responsable["retard"]


def test_planned_and_never_asked_for(db, base):
    assert lire(base) == (False, "aucune")


@pytest.mark.parametrize("il_y_a, attendu", [(5, None), (110, None), (130, "retard")])
def test_late_after_more_than_two_intervals(db, base, il_y_a, attendu):
    synchro(db, base["objet"], EtatSynchro.reussie, il_y_a)

    assert lire(base) == (False, attendu)


@pytest.mark.parametrize("il_y_a, attendu", [(5, None), (130, "retard")])
def test_a_demand_never_treated(db, base, il_y_a, attendu):
    synchro(db, base["objet"], EtatSynchro.en_attente, il_y_a)

    assert lire(base) == (False, attendu)


def test_a_recent_failure_is_shown(db, base):
    synchro(db, base["objet"], EtatSynchro.reussie, 30)
    synchro(db, base["objet"], EtatSynchro.echec, 1)

    assert lire(base) == (True, None)


def test_an_old_failure_is_both_failed_and_late(db, base):
    synchro(db, base["objet"], EtatSynchro.echec, 500)

    assert lire(base) == (True, "retard")


def test_a_success_clears_the_failure_and_a_pending_demand_does_not(db, base):
    synchro(db, base["objet"], EtatSynchro.echec, 30)
    synchro(db, base["objet"], EtatSynchro.en_attente, 0)
    assert lire(base) == (True, None)

    db.query(Synchro).filter(Synchro.etat == EtatSynchro.en_attente).update(
        {Synchro.etat: EtatSynchro.reussie, Synchro.fin: datetime.now(timezone.utc)}
    )
    db.commit()
    assert lire(base) == (False, None)


@pytest.mark.parametrize("champ, valeur", [
    ("synchro_intervalle_minutes", None), ("statut", StatutEnquete.terminee),
])
def test_never_late_without_a_planned_sync(db, base, champ, valeur):
    setattr(base["objet"], champ, valeur)
    db.commit()

    assert lire(base) == (False, None)


def test_the_right_on_the_rules_is_required(db, base):
    chef = db.query(Membre).one()
    agent = fabriques.membre(db, base["objet"], "agent", 2, chef)

    reponse = client.get(
        fabriques.url(base["objet"], "/synchros/avis"), headers=fabriques.entetes(agent.user)
    )

    assert reponse.status_code == 403
