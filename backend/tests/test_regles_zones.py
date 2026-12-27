from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.donnees import Soumission, StatutSoumission, Validite
from app.models.enquetes import StatutEnquete
from tests.fabriques import enquete, entetes, membre, soumission, url

client = TestClient(app)


@pytest.fixture
def base(db):
    """principale > chef_a (gerer_zones) > agent_a, et principale > chef_b > agent_b."""
    objet = enquete(db, niveaux=3)
    principale = membre(db, objet, "principale.fictive", 1)
    chef_a = membre(db, objet, "chef_a", 2, principale, droits=["gerer_zones"])
    chef_b = membre(db, objet, "chef_b", 2, principale)
    agent_a = membre(db, objet, "agent_a", 3, chef_a, droits=["collecter"], code_agent="A1")
    agent_b = membre(db, objet, "agent_b", 3, chef_b)
    ligne = soumission(
        db, objet, "s1", agent_a, code_agent="A1", statut=StatutSoumission.complet,
        latitude=6.37, longitude=2.42, date_entretien=date(2026, 1, 5),
    )
    return {"enquete": objet, "principale": principale, "chef_a": chef_a, "chef_b": chef_b,
            "agent_a": agent_a, "agent_b": agent_b, "soumission": ligne.id}


def appeler(base, qui, methode, suite, **corps):
    options = {"json": corps} if corps else {}
    return client.request(
        methode, url(base["enquete"], suite), headers=entetes(base[qui].user), **options
    )


def validite(db, base):
    db.expire_all()
    return db.get(Soumission, base["soumission"]).validite


def nouvelle_zone(base, qui="principale", latitude=6.37, rayon=100):
    return appeler(base, qui, "POST", "/zones", nom="Zone fictive", latitude=latitude,
                   longitude=2.42, rayon_metres=rayon).json()["id"]


def affecter(base, qui, cible, zone_id, **dates):
    return appeler(base, qui, "POST", "/affectations", zone_id=zone_id,
                   membre_id=base[cible].id, **dates)


def test_rules_are_listed_inactive_by_default(base):
    regles = appeler(base, "principale", "GET", "/regles").json()

    assert [r["type"] for r in regles] == [
        "duree_minimale", "heures_travail", "jours_interdits", "gps", "max_par_jour",
        "doublon",
    ]
    assert not any(r["active"] for r in regles)


def test_changing_a_rule_recomputes_validity(db, base):
    appeler(base, "principale", "PUT", "/regles/gps", active=True)
    assert validite(db, base) == Validite.a_evaluer

    appeler(base, "principale", "PUT", "/regles/gps", active=False)

    assert validite(db, base) == Validite.valide


@pytest.mark.parametrize("type_regle, parametres", [
    ("duree_minimale", {"minutes": 0}),
    ("duree_minimale", {}),
    ("duree_minimale", {"minutes": 5, "autre": 1}),
    ("heures_travail", {"debut": "18:00", "fin": "08:00"}),
    ("heures_travail", {"debut": "8h", "fin": "18:00"}),
    ("jours_interdits", {"jours_semaine": [8]}),
    ("jours_interdits", {}),
    ("max_par_jour", {"maximum": 0}),
])
def test_bad_parameters_are_refused(base, type_regle, parametres):
    reponse = appeler(base, "principale", "PUT", f"/regles/{type_regle}",
                      active=True, parametres=parametres)

    assert reponse.status_code == 422


def test_parameters_are_kept_when_a_rule_is_switched_off(base):
    appeler(base, "principale", "PUT", "/regles/duree_minimale", active=True,
            parametres={"minutes": 12})

    reponse = appeler(base, "principale", "PUT", "/regles/duree_minimale", active=False)

    assert reponse.json() == {"type": "duree_minimale", "active": False,
                              "parametres": {"minutes": 12}}


@pytest.mark.parametrize("suite", ["/regles", "/zones", "/affectations"])
def test_routes_require_their_right(base, suite):
    assert appeler(base, "agent_b", "GET", suite).status_code == 403


def test_zones_and_assignments_recompute_validity(db, base):
    appeler(base, "principale", "PUT", "/regles/gps", active=True)
    zone_id = nouvelle_zone(base)
    assert validite(db, base) == Validite.a_evaluer

    affectation = affecter(base, "chef_a", "agent_a", zone_id).json()
    assert validite(db, base) == Validite.valide

    appeler(base, "chef_a", "PATCH", f"/zones/{zone_id}", latitude=7.0)
    assert validite(db, base) == Validite.invalide

    appeler(base, "chef_a", "PATCH", f"/affectations/{affectation['id']}", est_active=False)
    assert validite(db, base) == Validite.a_evaluer


def test_ending_an_assignment_keeps_the_past(db, base):
    appeler(base, "principale", "PUT", "/regles/gps", active=True)
    affectation = affecter(base, "chef_a", "agent_a", nouvelle_zone(base)).json()

    appeler(base, "chef_a", "PATCH", f"/affectations/{affectation['id']}",
            date_fin="2026-01-05")

    assert validite(db, base) == Validite.valide


def test_chief_change_recomputes_the_inherited_zone(db, base):
    appeler(base, "principale", "PUT", "/regles/gps", active=True)
    affecter(base, "principale", "chef_a", nouvelle_zone(base))
    assert validite(db, base) == Validite.valide

    reponse = appeler(base, "principale", "PATCH", f"/membres/{base['agent_a'].id}",
                      chef_id=base["chef_b"].id)

    assert reponse.status_code == 200
    assert validite(db, base) == Validite.a_evaluer


@pytest.mark.parametrize("cible, code", [
    ("agent_a", 201), ("agent_b", 404), ("chef_a", 404), ("principale", 404),
])
def test_zone_manager_only_assigns_people_below(base, cible, code):
    assert affecter(base, "chef_a", cible, nouvelle_zone(base)).status_code == code


def test_principal_can_assign_themselves(base):
    assert affecter(base, "principale", "principale", nouvelle_zone(base)).status_code == 201


def test_zone_used_outside_the_team_cannot_be_changed_by_it(base):
    zone_id = nouvelle_zone(base)
    affecter(base, "principale", "agent_b", zone_id)

    assert appeler(base, "chef_a", "PATCH", f"/zones/{zone_id}",
                   rayon_metres=5).status_code == 403
    assert appeler(base, "principale", "DELETE", f"/zones/{zone_id}").status_code == 409
    libre = nouvelle_zone(base)
    assert appeler(base, "chef_a", "DELETE", f"/zones/{libre}").status_code == 204


def test_assignment_cannot_end_before_it_starts(base):
    reponse = affecter(base, "chef_a", "agent_a", nouvelle_zone(base),
                       date_debut="2026-01-05", date_fin="2026-01-04")

    assert reponse.status_code == 400


def test_zone_of_another_survey_is_unknown(db, base):
    autre = enquete(db, nom="Autre")
    chef = membre(db, autre, "autre_chef", 1)
    etrangere = client.post(
        url(autre, "/zones"), headers=entetes(chef.user),
        json={"nom": "Ailleurs", "latitude": 0, "longitude": 0, "rayon_metres": 5},
    ).json()["id"]

    assert affecter(base, "principale", "agent_a", etrangere).status_code == 404


def test_finished_survey_is_read_only(db, base):
    zone_id = nouvelle_zone(base)
    base["enquete"].statut = StatutEnquete.terminee
    db.commit()

    assert appeler(base, "principale", "PUT", "/regles/gps", active=True).status_code == 409
    assert appeler(base, "principale", "PATCH", f"/zones/{zone_id}",
                   rayon_metres=5).status_code == 409
    assert affecter(base, "principale", "agent_a", zone_id).status_code == 409
    assert appeler(base, "principale", "GET", "/zones").status_code == 200
