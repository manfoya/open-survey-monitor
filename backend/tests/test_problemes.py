"""Les problèmes en français simple et la distance à la zone."""

from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.controles import AffectationZone, Regle, ZoneEnquete
from app.services.controles import recalculer
from tests.fabriques import enquete, entetes, membre, soumission, url

client = TestClient(app)
JOUR = date(2026, 1, 5)
# 09:00 à Porto-Novo.
DEBUT = datetime(2026, 1, 5, 8, 0, tzinfo=timezone.utc)
TECHNIQUES = ["duree_minimale", "heures_travail", "jours_interdits", "max_par_jour", "echoue"]


@pytest.fixture
def base(db):
    objet = enquete(db, niveaux=3)
    principale = membre(db, objet, "principale", 1)
    chef = membre(db, objet, "chef", 2, principale, droits=["voir_details_controles"])
    agent = membre(db, objet, "agent", 3, chef, droits=["collecter"])
    zone = ZoneEnquete(
        enquete_id=objet.id, nom="Fictive", latitude=6.0, longitude=2.0, rayon_metres=500
    )
    db.add(zone)
    db.flush()
    db.add(AffectationZone(enquete_id=objet.id, zone_id=zone.id, membre_id=chef.id))
    for type_regle, parametres in [
        ("duree_minimale", {"minutes": 15}), ("gps", {}), ("max_par_jour", {"maximum": 2}),
        ("doublon", {}),
    ]:
        db.add(Regle(enquete_id=objet.id, type=type_regle, active=True, parametres=parametres))

    def fiche(nom, heure, minutes, latitude=6.0, **champs):
        debut = DEBUT + timedelta(hours=heure)
        return soumission(
            db, objet, nom, agent, statut="complet", date_entretien=JOUR, debut=debut,
            fin=None if minutes is None else debut + timedelta(minutes=minutes),
            latitude=latitude, longitude=None if latitude is None else 2.0,
            reponses=champs.pop("reponses", {"N": nom}), **champs,
        ).id

    ids = {
        "courte": fiche("courte", 0, 6, reponses={"N": 1}),
        # Environ 5,7 km au nord du centre, soit 5,2 km du bord.
        "loin": fiche("loin", 1, 30, latitude=6.05126),
        "sans_gps": fiche("sans_gps", 2, 30, latitude=None),
        "sans_fin": fiche("sans_fin", 3, None),
        "copie": fiche("copie", 4, 30, reponses={"N": 1}),
    }
    recalculer(db, objet.id)
    db.commit()
    return {"objet": objet, "principale": principale, "chef": chef, "agent": agent, "ids": ids}


def lire(base, fiche, qui="chef"):
    return client.get(
        url(base["objet"], f"/soumissions/{base['ids'][fiche]}"),
        headers=entetes(base[qui].user),
    ).json()


def phrases(base, fiche):
    return {(p["titre"], p["detail"]) for p in lire(base, fiche)["problemes"]}


def test_problems_are_written_in_plain_french(base):
    assert phrases(base, "courte") == {("Durée trop courte", "6 minutes, minimum 15.")}
    assert phrases(base, "loin") == {("Hors zone", "À 5,2 km de la zone Fictive.")}
    assert ("Aucune position reçue", "") in phrases(base, "sans_gps")
    assert ("3e fiche du jour", "Maximum : 2 par jour.") in phrases(base, "sans_gps")
    assert ("Heure de fin absente", "") in phrases(base, "sans_fin")
    assert ("Doublon", f"Mêmes réponses que la fiche {base['ids']['courte']:04d}.") in phrases(
        base, "copie"
    )
    for fiche in base["ids"]:
        texte = str(lire(base, fiche)["problemes"])
        assert not any(nom in texte for nom in TECHNIQUES)


def test_the_sheet_says_its_distance_to_the_zone(base):
    assert lire(base, "loin")["position"] == {
        "texte": "À 5,2 km de la zone Fictive.", "sur_la_carte": True
    }
    assert lire(base, "courte")["position"]["texte"] == "Dans la zone Fictive."
    assert lire(base, "sans_gps")["position"] == {
        "texte": "Aucune position reçue.", "sur_la_carte": False
    }


def test_nothing_without_the_right_to_see_the_details(base):
    detail = lire(base, "loin", "agent")

    assert (detail["problemes"], detail["position"], detail["controles"]) == (None, None, None)
    liste = client.get(url(base["objet"], "/soumissions"), headers=entetes(base["agent"].user))
    assert {e["problemes"] for e in liste.json()["elements"]} == {None}


def test_sheets_without_member_can_be_listed_alone(db, base):
    soumission(db, base["objet"], "inconnue", code_agent="999")

    def noms(qui):
        reponse = client.get(
            url(base["objet"], "/soumissions"), headers=entetes(base[qui].user),
            params={"sans_membre": True},
        )
        return {e["id_source"] for e in reponse.json()["elements"]}

    assert noms("principale") == {"inconnue"}
    assert noms("chef") == set()


def test_the_list_filters_by_state_and_can_start_with_the_latest(db, base):
    soumission(db, base["objet"], "partielle", base["agent"], statut="partiel")

    def lire_liste(**parametres):
        reponse = client.get(
            url(base["objet"], "/soumissions"), headers=entetes(base["chef"].user),
            params=parametres,
        )
        return [e["id_source"] for e in reponse.json()["elements"]]

    assert lire_liste(etat="partiel") == ["partielle"]
    assert lire_liste(recentes=True)[0] == "partielle"
    assert lire_liste()[0] == "courte"


def test_the_agents_of_the_filter_follow_the_hierarchy_and_keep_the_removed(db, base):
    objet = base["objet"]
    autre = membre(db, objet, "autre", 2, base["principale"])
    ancien = membre(db, objet, "ancien", 3, base["chef"])
    parti = membre(db, objet, "parti", 3, base["chef"])
    soumission(db, objet, "ancienne", ancien)
    ancien.retire_le = parti.retire_le = DEBUT
    db.commit()

    def agents(qui):
        reponse = client.get(url(objet, "/soumissions/agents"), headers=entetes(qui.user))
        return {a["agent"]: (a["retire"], a["a_une_equipe"]) for a in reponse.json()}

    assert agents(base["chef"]) == {
        "chef": (False, True), "agent": (False, False), "ancien": (True, False)
    }
    assert "autre" in agents(base["principale"])
    assert set(agents(autre)) == {"autre"}
