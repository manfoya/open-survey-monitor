"""Chaque règle : réussi, échoué, à évaluer, avec ses limites exactes."""

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from app.models.controles import (
    AffectationZone, Controle, Decision, Evaluation, Regle, ZoneEnquete,
)
from app.models.donnees import Soumission, StatutSoumission, Validite
from app.services.controles import distance_metres, empreinte, recalculer
from tests.fabriques import enquete, membre, soumission

FUSEAU = ZoneInfo("Africa/Porto-Novo")  # UTC+1
LUNDI = date(2026, 1, 5)


def moment(heure, minute=0, seconde=0, jour=LUNDI):
    return datetime(jour.year, jour.month, jour.day, heure, minute, seconde, tzinfo=FUSEAU)


@pytest.fixture
def base(db):
    """principale > chef > agent (code A1)."""
    objet = enquete(db, niveaux=3)
    principale = membre(db, objet, "principale.fictive", 1)
    chef = membre(db, objet, "chef.fictif", 2, principale)
    agent = membre(db, objet, "agent.fictif", 3, chef, code_agent="A1")
    return {"enquete": objet, "principale": principale, "chef": chef, "agent": agent}


def regle(db, base, type_regle, **parametres):
    db.add(Regle(enquete_id=base["enquete"].id, type=type_regle, active=True,
                 parametres=parametres))
    db.commit()


def fiche(db, base, id_source="s1", **champs):
    valeurs = {
        "statut": StatutSoumission.complet, "code_agent": "A1", "date_entretien": LUNDI,
        "debut": moment(9), "fin": moment(10),
    }
    membre_choisi = champs.pop("membre", base["agent"])
    return soumission(db, base["enquete"], id_source, membre_choisi, **{**valeurs, **champs})


def calculer(db, base):
    recalculer(db, base["enquete"].id)
    db.commit()
    db.expire_all()


def resultat(db, ligne):
    controle = db.query(Controle).filter_by(soumission_id=ligne.id).one()
    return controle.resultat.value


@pytest.mark.parametrize("champs, attendu", [
    ({"fin": moment(9, 30)}, "reussi"),                 # exactement le minimum
    ({"fin": moment(9, 29, 59)}, "echoue"),
    ({"fin": moment(9)}, "echoue"),                     # durée nulle
    ({"fin": moment(8, 59)}, "a_evaluer"),              # fin avant début
    ({"fin": None}, "a_evaluer"),
    ({"debut": None}, "a_evaluer"),
])
def test_minimum_duration(db, base, champs, attendu):
    regle(db, base, "duree_minimale", minutes=30)
    ligne = fiche(db, base, **champs)

    calculer(db, base)

    assert resultat(db, ligne) == attendu


@pytest.mark.parametrize("champs, attendu", [
    ({"debut": moment(8), "fin": moment(18)}, "reussi"),
    ({"debut": moment(8), "fin": moment(18, 0, 59)}, "reussi"),     # à la minute
    ({"debut": moment(7, 59, 59), "fin": moment(9)}, "echoue"),
    ({"debut": moment(9), "fin": moment(18, 1)}, "echoue"),
    ({"debut": moment(9), "fin": moment(9, jour=date(2026, 1, 6))}, "echoue"),
    ({"debut": moment(10), "fin": moment(9)}, "a_evaluer"),
    ({"fin": None}, "a_evaluer"),
])
def test_working_hours(db, base, champs, attendu):
    regle(db, base, "heures_travail", debut="08:00", fin="18:00")
    ligne = fiche(db, base, **champs)

    calculer(db, base)

    assert resultat(db, ligne) == attendu


def test_working_hours_use_the_survey_timezone(db, base):
    regle(db, base, "heures_travail", debut="08:00", fin="18:00")
    # 07:30 UTC, soit 08:30 à Porto-Novo.
    ligne = fiche(db, base, debut=datetime(2026, 1, 5, 7, 30, tzinfo=timezone.utc))

    calculer(db, base)

    assert resultat(db, ligne) == "reussi"


@pytest.mark.parametrize("champs, attendu", [
    ({}, "echoue"),                                                  # un lundi
    ({"date_entretien": date(2026, 1, 6), "debut": None, "fin": None}, "reussi"),
    ({"date_entretien": date(2026, 1, 1)}, "echoue"),                # date fériée
    ({"date_entretien": None, "debut": None, "fin": None}, "a_evaluer"),
    ({"date_entretien": date(2026, 1, 6), "fin": moment(8)}, "a_evaluer"),
    # Sans date d'entretien : le jour du début, ici lundi 00:30 et dimanche 23 h UTC.
    ({"date_entretien": None, "debut": moment(0, 30), "fin": None}, "echoue"),
    ({"date_entretien": None, "debut": moment(23, 59, jour=date(2026, 1, 6)), "fin": None},
     "reussi"),
])
def test_forbidden_days(db, base, champs, attendu):
    regle(db, base, "jours_interdits", jours_semaine=[1], dates=["2026-01-01"])
    ligne = fiche(db, base, **champs)

    calculer(db, base)

    assert resultat(db, ligne) == attendu


CENTRE = (6.37, 2.42)
POINT = (6.375, 2.42)
ECART = distance_metres(*CENTRE, *POINT)  # environ 556 m


def zone(db, base, qui, rayon, latitude=CENTRE[0], **dates):
    ligne = ZoneEnquete(enquete_id=base["enquete"].id, nom="Zone fictive",
                        latitude=latitude, longitude=CENTRE[1], rayon_metres=rayon)
    db.add(ligne)
    db.flush()
    db.add(AffectationZone(enquete_id=base["enquete"].id, zone_id=ligne.id,
                           membre_id=base[qui].id, **dates))
    db.commit()


def au_point(db, base, **champs):
    return fiche(db, base, latitude=POINT[0], longitude=POINT[1], **champs)


@pytest.mark.parametrize("rayon, attendu", [(ECART, "reussi"), (ECART - 1, "echoue")])
def test_gps_radius_is_included(db, base, rayon, attendu):
    regle(db, base, "gps")
    zone(db, base, "agent", rayon)
    ligne = au_point(db, base)

    calculer(db, base)

    assert resultat(db, ligne) == attendu


def test_one_zone_among_several_is_enough(db, base):
    regle(db, base, "gps")
    zone(db, base, "agent", 10, latitude=7.0)
    zone(db, base, "agent", ECART)
    ligne = au_point(db, base)

    calculer(db, base)

    assert resultat(db, ligne) == "reussi"


@pytest.mark.parametrize("sans", ["gps", "zone", "membre", "jour"])
def test_gps_needs_position_zone_member_and_day(db, base, sans):
    regle(db, base, "gps")
    if sans != "zone":
        zone(db, base, "agent", ECART)
    champs = {
        "gps": {"latitude": None, "longitude": None},
        "membre": {"membre": None},
        "jour": {"date_entretien": None, "debut": None, "fin": None},
    }.get(sans, {})
    ligne = fiche(db, base, **{"latitude": POINT[0], "longitude": POINT[1], **champs})

    calculer(db, base)

    assert resultat(db, ligne) == "a_evaluer"


@pytest.mark.parametrize("zones, attendu", [
    ([("chef", ECART)], "reussi"),                       # héritée du chef
    ([("principale", ECART)], "reussi"),                 # héritée de plus haut
    ([("chef", 10), ("principale", ECART)], "echoue"),   # le plus proche l'emporte
    ([("agent", 10), ("chef", ECART)], "echoue"),
])
def test_zone_of_the_member_else_of_the_closest_chief(db, base, zones, attendu):
    regle(db, base, "gps")
    for qui, rayon in zones:
        zone(db, base, qui, rayon)
    ligne = au_point(db, base)

    calculer(db, base)

    assert resultat(db, ligne) == attendu


@pytest.mark.parametrize("affectation, attendu", [
    ({"date_debut": LUNDI, "date_fin": LUNDI}, "reussi"),
    ({"date_debut": date(2026, 1, 6)}, "a_evaluer"),
    ({"date_fin": date(2026, 1, 4)}, "a_evaluer"),
    ({"est_active": False}, "a_evaluer"),
])
def test_assignment_must_be_active_on_the_interview_day(db, base, affectation, attendu):
    regle(db, base, "gps")
    zone(db, base, "agent", ECART, **affectation)
    ligne = au_point(db, base)

    calculer(db, base)

    assert resultat(db, ligne) == attendu


def resultats_par_id(db):
    return {
        s.id_source: c.resultat.value
        for c, s in db.query(Controle, Soumission).join(Soumission)
    }


def test_maximum_of_20_with_30_sent(db, base):
    regle(db, base, "max_par_jour", maximum=20)
    for numero in range(30):
        fiche(db, base, f"s{numero:02}", debut=moment(8, numero), fin=moment(17))

    calculer(db, base)

    resultats = resultats_par_id(db)
    assert [i for i, r in sorted(resultats.items()) if r == "reussi"] == [
        f"s{numero:02}" for numero in range(20)
    ]
    assert list(resultats.values()).count("a_evaluer") == 10


def test_order_is_start_time_then_source_id(db, base):
    regle(db, base, "max_par_jour", maximum=2)
    fiche(db, base, "b", debut=moment(9))
    fiche(db, base, "a", debut=moment(9))
    fiche(db, base, "z", debut=moment(8))
    fiche(db, base, "sans_heure", debut=None)

    calculer(db, base)

    assert resultats_par_id(db) == {
        "z": "reussi", "a": "reussi", "b": "a_evaluer", "sans_heure": "a_evaluer",
    }


def test_maximum_counts_complete_present_submissions_per_day_and_agent(db, base):
    regle(db, base, "max_par_jour", maximum=1)
    fiche(db, base, "lundi")
    fiche(db, base, "mardi", date_entretien=date(2026, 1, 6))
    fiche(db, base, "autre_agent", membre=base["chef"], code_agent=None)
    fiche(db, base, "partielle", statut=StatutSoumission.partiel, debut=moment(7))
    fiche(db, base, "supprimee", debut=moment(7), supprimee_le=moment(12))
    fiche(db, base, "sans_agent", membre=None, code_agent=None)

    calculer(db, base)

    assert resultats_par_id(db) == {
        "lundi": "reussi", "mardi": "reussi", "autre_agent": "reussi",
        "sans_agent": "a_evaluer",
    }


@pytest.mark.parametrize("fin, validite", [
    (moment(10), Validite.valide),
    (moment(9, 1), Validite.invalide),
    (None, Validite.a_evaluer),
])
def test_validity_follows_the_active_rules(db, base, fin, validite):
    regle(db, base, "duree_minimale", minutes=30)
    ligne = fiche(db, base, fin=fin)

    calculer(db, base)

    assert db.get(Soumission, ligne.id).validite == validite


def test_one_failure_wins_over_a_doubt(db, base):
    regle(db, base, "duree_minimale", minutes=90)
    regle(db, base, "gps")
    ligne = fiche(db, base)

    calculer(db, base)

    assert db.get(Soumission, ligne.id).validite == Validite.invalide


@pytest.mark.parametrize("champs", [
    {"statut": StatutSoumission.partiel},
    {"statut": StatutSoumission.refus},
    {"statut": None},
    {"supprimee_le": moment(12)},
])
def test_only_complete_present_submissions_have_a_validity(db, base, champs):
    regle(db, base, "duree_minimale", minutes=30)
    ligne = fiche(db, base, **champs)

    calculer(db, base)

    assert db.get(Soumission, ligne.id).validite is None
    assert db.query(Controle).count() == 0


def test_without_active_rule_a_complete_submission_is_valid(db, base):
    ligne = fiche(db, base, debut=None)
    db.add(Regle(enquete_id=base["enquete"].id, type="gps", active=False))
    db.commit()

    calculer(db, base)

    assert db.get(Soumission, ligne.id).validite == Validite.valide
    assert db.query(Controle).count() == 0


def test_a_submission_decided_by_hand_keeps_its_rank(db, base):
    regle(db, base, "max_par_jour", maximum=2)
    fiches = [fiche(db, base, f"s{n}", debut=moment(8, n)) for n in range(3)]
    calculer(db, base)
    db.add(Evaluation(
        soumission_id=fiches[0].id, membre_id=base["chef"].id, decision=Decision.rejetee,
        motif="fictif", problemes=[], reponses_empreinte=empreinte({}),
    ))
    db.add(Evaluation(
        soumission_id=fiches[2].id, membre_id=base["chef"].id, decision=Decision.validee,
        problemes=[["max_par_jour", "a_evaluer"]], reponses_empreinte=empreinte({}),
    ))
    db.commit()

    calculer(db, base)

    # La rejetée garde son rang : la troisième ne « remonte » pas.
    assert resultats_par_id(db) == {"s0": "reussi", "s1": "reussi", "s2": "a_evaluer"}
    assert [db.get(Soumission, f.id).validite for f in fiches] == [
        Validite.invalide, Validite.valide, Validite.valide,
    ]


def doublons(db):
    return {
        s.id_source: (c.resultat.value, c.valeur and c.valeur["id_source"])
        for c, s in db.query(Controle, Soumission).join(Soumission)
    }


REPONSES = {"q1": "oui", "q2": "2"}


def test_the_first_received_passes_and_the_copies_are_to_evaluate(db, base):
    regle(db, base, "doublon")
    # L'ordre est celui de réception, pas de l'identifiant de la source ni de l'heure.
    premiere = fiche(db, base, "z", reponses=REPONSES, debut=moment(9))
    fiche(db, base, "a", reponses=dict(reversed(REPONSES.items())), debut=moment(8),
          membre=base["chef"])
    fiche(db, base, "b", reponses=REPONSES)
    fiche(db, base, "differente", reponses={**REPONSES, "q2": "3"})
    fiche(db, base, "plus_longue", reponses={**REPONSES, "q3": ""})

    calculer(db, base)

    assert doublons(db) == {
        "z": ("reussi", None), "a": ("a_evaluer", "z"), "b": ("a_evaluer", "z"),
        "differente": ("reussi", None), "plus_longue": ("reussi", None),
    }
    valeur = db.query(Controle).join(Soumission).filter(Soumission.id_source == "a").one().valeur
    assert valeur == {"soumission_id": premiere.id, "id_source": "z"}


@pytest.mark.parametrize("champs", [
    {"statut": StatutSoumission.partiel}, {"supprimee_le": moment(12)},
])
def test_only_complete_present_submissions_can_be_duplicated(db, base, champs):
    regle(db, base, "doublon")
    fiche(db, base, "ecartee", reponses=REPONSES, **champs)
    fiche(db, base, "gardee", reponses=REPONSES)

    calculer(db, base)

    assert doublons(db) == {"gardee": ("reussi", None)}


def test_duplicates_are_looked_for_inside_one_survey(db, base):
    regle(db, base, "doublon")
    autre = enquete(db, nom="Autre enquête fictive")
    soumission(db, autre, "ailleurs", statut=StatutSoumission.complet, reponses=REPONSES)
    fiche(db, base, "ici", reponses=REPONSES)

    calculer(db, base)

    assert doublons(db) == {"ici": ("reussi", None)}


def test_copy_of_a_rejected_submission_is_to_evaluate(db, base):
    regle(db, base, "doublon")
    premiere = fiche(db, base, "premiere", reponses=REPONSES)
    copie = fiche(db, base, "copie", reponses=REPONSES)
    db.add(Evaluation(
        soumission_id=premiere.id, membre_id=base["chef"].id, decision=Decision.rejetee,
        motif="fictif", problemes=[], reponses_empreinte=empreinte(REPONSES),
    ))
    db.commit()

    calculer(db, base)

    assert doublons(db)["copie"] == ("a_evaluer", "premiere")
    assert db.get(Soumission, premiere.id).validite == Validite.invalide
    assert db.get(Soumission, copie.id).validite == Validite.a_evaluer


def test_duplicate_rule_is_inactive_by_default(db, base):
    fiche(db, base, "premiere", reponses=REPONSES)
    fiche(db, base, "copie", reponses=REPONSES)

    calculer(db, base)

    assert db.query(Controle).count() == 0
