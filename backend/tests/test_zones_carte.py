"""Les zones montrées sur la carte, sans le droit de les gérer."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.controles import AffectationZone, ZoneEnquete
from tests.fabriques import admin, enquete, entetes, membre, url

client = TestClient(app)


def zone(db, objet, nom, membre_=None, **periode):
    ligne = ZoneEnquete(enquete_id=objet.id, nom=nom, latitude=6, longitude=2, rayon_metres=100)
    db.add(ligne)
    db.flush()
    if membre_:
        db.add(AffectationZone(
            enquete_id=objet.id, zone_id=ligne.id, membre_id=membre_.id, **periode
        ))
    db.commit()


@pytest.fixture
def base(db):
    """principale > chef > agent, principale > autre."""
    objet = enquete(db, niveaux=3)
    principale = membre(db, objet, "principale", 1)
    chef = membre(db, objet, "chef", 2, principale)
    agent = membre(db, objet, "agent", 3, chef)
    autre = membre(db, objet, "autre", 2, principale)
    zone(db, objet, "Du chef", chef)
    zone(db, objet, "D'un autre", autre)
    zone(db, objet, "Sans personne")
    zone(db, objet, "Annulée", agent, est_active=False)
    return {"objet": objet, "principale": principale, "chef": chef, "agent": agent,
            "autre": autre}


def noms(base, qui, **parametres):
    reponse = client.get(
        url(base["objet"], "/zones-carte"), headers=entetes(base[qui].user), params=parametres
    )
    assert reponse.status_code == 200
    return {z["nom"] for z in reponse.json()}


def test_each_one_sees_the_zones_of_its_scope_inherited_included(base):
    assert noms(base, "chef") == {"Du chef"}
    assert noms(base, "agent") == {"Du chef"}
    assert noms(base, "autre") == {"D'un autre"}
    assert noms(base, "principale") == {"Du chef", "D'un autre", "Sans personne", "Annulée"}


def test_the_period_decides_between_own_and_inherited_zones(db, base):
    zone(db, base["objet"], "En janvier", base["agent"],
         date_debut=date(2026, 1, 1), date_fin=date(2026, 1, 31))

    assert noms(base, "agent", du="2026-01-05", au="2026-01-10") == {"En janvier"}
    assert noms(base, "agent", du="2026-02-01", au="2026-02-10") == {"Du chef"}
    assert noms(base, "agent", du="2026-01-31", au="2026-02-01") == {"En janvier", "Du chef"}
    assert noms(base, "agent") == {"En janvier", "Du chef"}


def test_neither_the_admin_nor_an_outsider(db, base):
    chemin = url(base["objet"], "/zones-carte")
    ailleurs = enquete(db, nom="Autre")
    etranger = membre(db, ailleurs, "etranger", 1)

    assert client.get(chemin, headers=entetes(admin(db))).status_code == 403
    assert client.get(chemin, headers=entetes(etranger.user)).status_code == 404
