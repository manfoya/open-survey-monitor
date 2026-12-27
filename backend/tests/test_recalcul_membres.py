"""Ajouter ou modifier un membre ne recalcule les contrôles que si le résultat peut changer."""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.controles import AffectationZone, Regle, ZoneEnquete
from app.models.donnees import Soumission, Validite
from app.services import enquetes as regles
from tests import fabriques
from tests.fabriques import entetes, niveau, url

client = TestClient(app)


@pytest.fixture
def recalculs(monkeypatch):
    appels = []
    reel = regles.recalculer

    def espion(db, enquete_id):
        appels.append(enquete_id)
        reel(db, enquete_id)

    monkeypatch.setattr(regles, "recalculer", espion)
    return appels


@pytest.fixture
def base(db):
    """principale > (chef, voisin) ; chef > agent (A1). Une fiche A1, une fiche Z9 sans membre."""
    objet = fabriques.enquete(db, niveaux=3)
    principale = fabriques.membre(db, objet, "principale.fictive", 1)
    chef = fabriques.membre(db, objet, "chef.fictif", 2, principale)
    voisin = fabriques.membre(db, objet, "voisin.fictif", 2, principale)
    agent = fabriques.membre(
        db, objet, "agent.fictif", 3, chef, droits=["collecter"], code_agent="A1"
    )
    fabriques.soumission(db, objet, "a1", agent, statut="complet", code_agent="A1",
                         latitude=6.37, longitude=2.42, date_entretien="2026-01-05")
    fabriques.soumission(db, objet, "z9", statut="complet", code_agent="Z9")
    fabriques.compte(db, "recrue.fictive")
    return {"enquete": objet, "principale": principale, "chef": chef, "voisin": voisin,
            "agent": agent}


def ajouter(db, base, username="recrue.fictive", **champs):
    objet = base["enquete"]
    reponse = client.post(
        url(objet, "/membres"), headers=entetes(base["principale"].user),
        json={"username": username, "niveau_id": niveau(db, objet, 3).id, **champs},
    )
    assert reponse.status_code == 201, reponse.text


def modifier(base, qui, **champs):
    reponse = client.patch(
        url(base["enquete"], f"/membres/{base[qui].id}"),
        headers=entetes(base["principale"].user), json=champs,
    )
    assert reponse.status_code == 200, reponse.text


def zone(db, base, qui):
    """Règle gps active et zone autour de la fiche, affectée à `qui`."""
    objet = base["enquete"]
    db.add(Regle(enquete_id=objet.id, type="gps", active=True, parametres={}))
    ligne = ZoneEnquete(enquete_id=objet.id, nom="Zone fictive", latitude=6.37,
                        longitude=2.42, rayon_metres=100)
    db.add(ligne)
    db.flush()
    db.add(AffectationZone(enquete_id=objet.id, zone_id=ligne.id, membre_id=base[qui].id))
    db.commit()


@pytest.mark.parametrize("champs, attendu", [
    ({}, 0),
    ({"code_agent": "B2"}, 0),   # code sans soumission
    ({"code_agent": "Z9"}, 1),   # la fiche sans membre lui revient
])
def test_adding_a_member(db, base, recalculs, champs, attendu):
    zone(db, base, "chef")

    ajouter(db, base, **champs)

    assert len(recalculs) == attendu


def test_nothing_is_recalculated_when_nothing_moves(db, base, recalculs):
    zone(db, base, "chef")

    modifier(base, "agent", code_agent="A1")
    modifier(base, "voisin", code_agent=None)

    assert recalculs == []


def test_code_change_that_moves_submissions(db, base, recalculs):
    modifier(base, "agent", code_agent="Z9", confirmer=True)

    assert len(recalculs) == 1


def test_new_chief_without_any_assignment(db, base, recalculs):
    modifier(base, "agent", chef_id=base["voisin"].id)

    assert recalculs == []


def test_new_chief_changes_the_inherited_zone(db, base, recalculs):
    zone(db, base, "chef")
    modifier(base, "agent", code_agent="A1", chef_id=base["voisin"].id)

    assert len(recalculs) == 1
    assert _validite(db, base["enquete"], "a1") == Validite.a_evaluer


def test_reactivation_under_another_chief(db, base, recalculs):
    zone(db, base, "chef")
    reponse = client.delete(
        url(base["enquete"], f"/membres/{base['agent'].id}"),
        headers=entetes(base["principale"].user),
    )
    assert reponse.status_code == 204, reponse.text

    ajouter(db, base, "agent.fictif", chef_id=base["voisin"].id)

    assert len(recalculs) == 1
    assert _validite(db, base["enquete"], "a1") == Validite.a_evaluer


def _validite(db, objet, id_source):
    db.expire_all()
    return db.query(Soumission).filter_by(enquete_id=objet.id, id_source=id_source).one().validite
