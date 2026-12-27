"""La page Équipe : la liste des personnes visibles et ce qu'un changement recalcule."""

from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.controles import AffectationZone, ZoneEnquete
from app.models.enquetes import StatutEnquete
from tests.fabriques import admin, enquete, entetes, membre, soumission, url

client = TestClient(app)


@pytest.fixture
def base(db):
    """principale > chef > agent, principale > voisin."""
    objet = enquete(db, niveaux=3, statut=StatutEnquete.active)
    principale = membre(db, objet, "principale", 1)
    chef = membre(db, objet, "chef", 2, principale, droits=["gerer_membres"])
    agent = membre(db, objet, "agent", 3, chef, droits=["collecter"], code_agent="007")
    voisin = membre(db, objet, "voisin", 2, principale)
    zone = ZoneEnquete(
        enquete_id=objet.id, nom="Quartier", latitude=6, longitude=2, rayon_metres=100
    )
    db.add(zone)
    db.flush()
    db.add(AffectationZone(enquete_id=objet.id, zone_id=zone.id, membre_id=chef.id))
    db.add(AffectationZone(
        enquete_id=objet.id, zone_id=zone.id, membre_id=voisin.id, date_fin=date(2000, 1, 1)
    ))
    db.commit()
    soumission(db, objet, "a", agent)
    soumission(db, objet, "b", agent)
    soumission(db, objet, "supprimee", agent, supprimee_le=datetime.now(timezone.utc))
    soumission(db, objet, "sans")
    return {"objet": objet, "principale": principale, "chef": chef, "agent": agent,
            "voisin": voisin}


def lire(base, qui, suite="/equipe"):
    return client.get(url(base["objet"], suite), headers=entetes(base[qui].user))


def test_visible_people_with_level_chief_code_zone_and_sheets(base):
    lignes = lire(base, "chef").json()

    assert [(m["username"], m["chef"], m["code_agent"], m["fiches"]) for m in lignes] == [
        # Le chef du chef n'est pas visible.
        ("chef", None, None, 0), ("agent", "chef", "007", 2),
    ]
    # La zone est héritée du chef.
    assert [[z["nom"] for z in m["zones"]] for m in lignes] == [["Quartier"], ["Quartier"]]


def test_an_ended_assignment_is_not_todays_zone(base):
    lignes = {m["username"]: m for m in lire(base, "principale").json()}

    assert lignes["voisin"]["zones"] == []
    assert lignes["voisin"]["chef"] == "principale"


@pytest.mark.parametrize("qui", ["agent"])
def test_the_list_needs_the_right_to_manage_members(base, qui):
    assert lire(base, qui).status_code == 403
    assert lire(base, qui, "/fiches-concernees").status_code == 403


def test_recalculated_sheets_cover_the_whole_survey(base):
    assert lire(base, "chef", "/fiches-concernees").json() == {"fiches": 3}


def test_an_admin_sees_neither(db, base):
    compte = admin(db)
    for suite in ["/equipe", "/fiches-concernees"]:
        assert client.get(url(base["objet"], suite), headers=entetes(compte)).status_code == 403


def test_zones_say_what_one_may_do_with_them(db, base):
    lignes = lire(base, "principale", "/zones").json()

    assert [(z["nom"], z["modifiable"], z["utilisee"]) for z in lignes] == [("Quartier", True, True)]
    niveau_chef = base["chef"].niveau
    niveau_chef.droits = ["gerer_zones"]
    db.commit()
    # La zone sert aussi au voisin, qui n'est pas placé sous le chef.
    assert [z["modifiable"] for z in lire(base, "chef", "/zones").json()] == [False]
