"""Décisions humaines : droits, motifs, hiérarchie et durée de vie."""

import pytest
from fastapi.testclient import TestClient

from app.models.controles import Evaluation, Regle
from app.models.donnees import Validite
from app.main import app
from app.services.controles import recalculer
from app.services.enquetes import verrouiller_enquete
from tests import fabriques
from tests.fabriques import entetes, url
from tests.source_fictive import (  # noqa: F401
    FONCTIONS, NOMS, STATUTS, ligne, regler, soumissions, source, synchroniser,
)

client = TestClient(app)

TOUT = ["evaluer_soumissions", "valider_invalides", "rejeter_valides", "voir_details_controles"]


@pytest.fixture
def base(db, source):
    """principale > chef > sous_chef > agent (A1). Trois fiches : bonne, courte, sans GPS."""
    objet = fabriques.enquete(db, niveaux=4, statut="active")
    regler(db, objet)
    principale = fabriques.membre(db, objet, "principale.fictive", 1)
    chef = fabriques.membre(db, objet, "chef", 2, principale, droits=TOUT)
    sous_chef = fabriques.membre(db, objet, "sous_chef", 3, chef, droits=TOUT)
    agent = fabriques.membre(
        db, objet, "agent", 4, sous_chef, droits=["collecter"], code_agent="A1"
    )
    for nom in NOMS:
        fonction = FONCTIONS.get(nom)
        fabriques.variable(db, objet, nom, fonction,
                           valeurs_statut=STATUTS if fonction == "statut" else None)
    db.add(Regle(enquete_id=objet.id, type="duree_minimale", active=True,
                 parametres={"minutes": 60}))
    db.commit()
    source.lignes = [
        ligne("bonne"),
        ligne("courte", heure_fin="931"),
        ligne("sans_heure", heure_fin=""),
    ]
    synchroniser(db, objet)
    ids = {i: s.id for i, s in soumissions(db, objet).items()}
    return {"ids_enquete": objet.id, "enquete": objet, "principale": principale, "chef": chef,
            "sous_chef": sous_chef, "agent": agent, "ids": ids, "source": source}


def decider(base, qui, fiche, decision, motif=None, version=None):
    # Par défaut, la version à jour, lue par la principale qui voit tout.
    version = version or lire(base, "principale", fiche)["version"]
    return client.post(
        url(base["enquete"], f"/soumissions/{base['ids'][fiche]}/decisions"),
        headers=entetes(base[qui].user),
        json={"decision": decision, "motif": motif, "version": version},
    )


def lire(base, qui, fiche):
    return client.get(
        url(base["enquete"], f"/soumissions/{base['ids'][fiche]}"),
        headers=entetes(base[qui].user),
    ).json()


def validite(db, base, fiche):
    return soumissions(db, base["enquete"])[fiche].validite


def droits(db, base, qui, liste):
    niveau = db.merge(base[qui]).niveau
    niveau.droits = liste
    db.commit()


def seuil(db, base, minutes):
    regle = db.query(Regle).filter_by(type="duree_minimale").one()
    regle.parametres = {"minutes": minutes}
    recalcul(db, base)


def recalcul(db, base):
    enquete_id = base["ids_enquete"]
    verrouiller_enquete(db, enquete_id)
    recalculer(db, enquete_id)
    db.commit()


def test_starting_point(db, base):
    assert validite(db, base, "bonne") == Validite.valide
    assert validite(db, base, "courte") == Validite.invalide
    assert validite(db, base, "sans_heure") == Validite.a_evaluer


@pytest.mark.parametrize("fiche, decision, droit, attendu", [
    ("sans_heure", "validee", "evaluer_soumissions", Validite.valide),
    ("sans_heure", "rejetee", "evaluer_soumissions", Validite.invalide),
    ("courte", "validee", "valider_invalides", Validite.valide),
    ("courte", "rejetee", "evaluer_soumissions", Validite.invalide),
    ("bonne", "rejetee", "rejeter_valides", Validite.invalide),
])
def test_each_decision_needs_its_right(db, base, fiche, decision, droit, attendu):
    droits(db, base, "chef", [d for d in TOUT if d != droit])
    assert decider(base, "chef", fiche, decision, "motif").status_code == 403

    droits(db, base, "chef", [droit])

    assert decider(base, "chef", fiche, decision, "motif").status_code == 201
    assert validite(db, base, fiche) == attendu


@pytest.mark.parametrize("fiche, decision", [
    ("courte", "validee"), ("sans_heure", "rejetee"), ("bonne", "rejetee"),
])
def test_reason_is_required(base, fiche, decision):
    assert decider(base, "chef", fiche, decision).status_code == 400
    assert decider(base, "chef", fiche, decision, "   ").status_code == 400


def test_no_reason_needed_to_validate_a_doubt_but_needed_to_replace(base):
    assert decider(base, "chef", "sans_heure", "validee").status_code == 201
    assert decider(base, "chef", "sans_heure", "validee").status_code == 400


def test_a_valid_submission_needs_no_validation(base):
    assert decider(base, "chef", "bonne", "validee").status_code == 409


def test_nobody_evaluates_their_own_submissions(db, base):
    droits(db, base, "agent", ["collecter", *TOUT])

    assert decider(base, "agent", "sans_heure", "validee").status_code == 403


def test_only_people_below_are_evaluated(db, base):
    autre = fabriques.membre(db, base["enquete"], "autre_chef", 2, base["principale"])
    base["autre"] = autre

    assert decider(base, "autre", "sans_heure", "validee").status_code == 404


def test_unlinked_submission_is_for_the_first_level_only(db, base):
    fiche = fabriques.soumission(
        db, base["enquete"], "orpheline", statut="complet", code_agent="Z9"
    )
    base["ids"]["orpheline"] = fiche.id

    assert decider(base, "chef", "orpheline", "rejetee", "motif").status_code == 404
    assert decider(base, "principale", "orpheline", "rejetee", "motif").status_code == 201


def test_subordinate_cannot_replace_a_superior_decision(db, base):
    decider(base, "chef", "sans_heure", "validee")

    assert decider(base, "sous_chef", "sans_heure", "rejetee", "non").status_code == 403
    assert decider(base, "principale", "sans_heure", "rejetee", "non").status_code == 201
    assert decider(base, "chef", "sans_heure", "validee", "si").status_code == 403


def test_superior_and_author_can_replace_and_history_is_kept(db, base):
    decider(base, "sous_chef", "sans_heure", "validee")
    decider(base, "sous_chef", "sans_heure", "rejetee", "erreur")
    decider(base, "chef", "sans_heure", "validee", "vérifié")

    historique = lire(base, "chef", "sans_heure")["decisions"]

    assert [(d["username"], d["decision"]) for d in historique] == [
        ("sous_chef", "validee"), ("sous_chef", "rejetee"), ("chef", "validee"),
    ]
    assert validite(db, base, "sans_heure") == Validite.valide


def test_validation_returns_when_a_rule_is_put_back(db, base):
    decider(base, "chef", "courte", "validee", "trajet connu")
    assert validite(db, base, "courte") == Validite.valide

    # Seuil changé par erreur : le même problème, déjà accepté.
    seuil(db, base, 1000)
    assert validite(db, base, "courte") == Validite.valide
    db.query(Regle).delete()
    db.add(Regle(enquete_id=base["enquete"].id, type="gps", active=True, parametres={}))
    db.commit()
    recalcul(db, base)
    # Nouveau problème, jamais accepté.
    assert validite(db, base, "courte") == Validite.a_evaluer

    db.query(Regle).delete()
    db.add(Regle(enquete_id=base["enquete"].id, type="duree_minimale", active=True,
                 parametres={"minutes": 60}))
    db.commit()
    recalcul(db, base)

    assert validite(db, base, "courte") == Validite.valide


def test_validation_is_suspended_while_the_answers_differ(db, base):
    decider(base, "chef", "courte", "validee", "trajet connu")
    origine = list(base["source"].lignes)

    base["source"].lignes[1] = ligne("courte", heure_fin="931", q1="autre")
    synchroniser(db, base["enquete"])
    assert validite(db, base, "courte") == Validite.invalide

    base["source"].lignes = origine
    synchroniser(db, base["enquete"])
    assert validite(db, base, "courte") == Validite.valide


def test_rejection_is_final_for_the_machine(db, base):
    decider(base, "chef", "bonne", "rejetee", "fiche inventée")

    synchroniser(db, base["enquete"])
    assert validite(db, base, "bonne") == Validite.invalide
    seuil(db, base, 1)
    assert validite(db, base, "bonne") == Validite.invalide
    assert not lire(base, "chef", "bonne")["reponses_changees_depuis_rejet"]

    base["source"].lignes[0] = ligne("bonne", q1="corrigée")
    synchroniser(db, base["enquete"])

    fiche = lire(base, "chef", "bonne")
    assert (fiche["validite"], fiche["reponses_changees_depuis_rejet"]) == ("invalide", True)
    # Les contrôles restent calculés pour information.
    assert [c["resultat"] for c in fiche["controles"]] == ["reussi"]

    assert decider(base, "chef", "bonne", "validee", "erreur de ma part").status_code == 201
    fiche = lire(base, "chef", "bonne")
    assert (fiche["validite"], fiche["reponses_changees_depuis_rejet"]) == ("valide", False)


def test_partial_submission_cannot_be_evaluated(db, base):
    base["source"].lignes[0] = ligne("bonne", etat="2")
    synchroniser(db, base["enquete"])

    assert decider(base, "chef", "bonne", "rejetee", "motif").status_code == 409


def test_reasons_are_hidden_without_the_right(db, base):
    decider(base, "chef", "courte", "rejetee", "motif secret")
    droits(db, base, "sous_chef", ["evaluer_soumissions"])

    fiche = lire(base, "sous_chef", "courte")

    assert (fiche["validite"], fiche["controles"]) == ("invalide", None)
    assert [(d["decision"], d["motif"], d["problemes"]) for d in fiche["decisions"]] == [
        ("rejetee", None, None)
    ]
    liste = client.get(url(base["enquete"], "/soumissions"),
                       headers=entetes(base["sous_chef"].user)).json()
    assert {e["controles"] for e in liste["elements"]} == {None}
    assert lire(base, "chef", "courte")["decisions"][0]["motif"] == "motif secret"


def test_list_to_evaluate(db, base):
    def a_evaluer(qui):
        return client.get(url(base["enquete"], "/soumissions/a-evaluer"),
                          headers=entetes(base[qui].user))

    assert [e["id_source"] for e in a_evaluer("chef").json()["elements"]] == ["sans_heure"]
    assert a_evaluer("agent").status_code == 403
    droits(db, base, "agent", ["collecter", "evaluer_soumissions"])
    assert a_evaluer("agent").json()["total"] == 0


def test_counts_follow_the_hierarchy(db, base):
    base["source"].lignes += [
        ligne("partielle", etat="2"), ligne("refus", etat="3"), ligne("vide", etat="9"),
        ligne("orpheline", agent="Z9"),
    ]
    synchroniser(db, base["enquete"])

    def nombres(qui):
        return client.get(url(base["enquete"], "/soumissions/nombres"),
                          headers=entetes(base[qui].user)).json()

    attendus = {"valides": 1, "invalides": 1, "a_evaluer": 1, "partielles": 1, "refus": 1,
                "statuts_vides": 1}
    assert nombres("chef") == attendus
    assert nombres("principale") == {**attendus, "valides": 2}


def test_decisions_are_refused_on_a_finished_survey(db, base):
    base["enquete"] = db.merge(base["enquete"])
    base["enquete"].statut = "terminee"
    db.commit()

    assert decider(base, "chef", "sans_heure", "validee").status_code == 409
    assert db.query(Evaluation).count() == 0


def test_decision_on_changed_answers_is_refused(db, base):
    vue = lire(base, "chef", "courte")["version"]
    base["source"].lignes[1] = ligne("courte", heure_fin="931", q1="autre")
    synchroniser(db, base["enquete"])

    reponse = decider(base, "chef", "courte", "validee", "trajet connu", version=vue)

    assert reponse.status_code == 409
    assert db.query(Evaluation).count() == 0
    assert decider(base, "chef", "courte", "validee", "trajet connu").status_code == 201


def test_decision_on_changed_check_results_is_refused(db, base):
    vue = lire(base, "chef", "bonne")["version"]
    seuil(db, base, 1000)

    assert decider(base, "chef", "bonne", "rejetee", "motif", version=vue).status_code == 409
    assert db.query(Evaluation).count() == 0


def test_version_survives_a_recalculation_that_changes_nothing(db, base):
    vue = lire(base, "chef", "courte")["version"]
    synchroniser(db, base["enquete"])
    seuil(db, base, 61)

    assert decider(base, "chef", "courte", "validee", "connu", version=vue).status_code == 201


def test_version_is_the_same_without_the_right_to_see_the_reasons(db, base):
    droits(db, base, "sous_chef", ["evaluer_soumissions"])
    vue = lire(base, "sous_chef", "sans_heure")["version"]

    assert vue == lire(base, "chef", "sans_heure")["version"]
    assert decider(base, "sous_chef", "sans_heure", "validee", version=vue).status_code == 201


def test_version_is_required(base):
    reponse = client.post(
        url(base["enquete"], f"/soumissions/{base['ids']['sans_heure']}/decisions"),
        headers=entetes(base["chef"].user), json={"decision": "validee"},
    )

    assert reponse.status_code == 422


def changer_les_reponses(db, base, position, fiche, **champs):
    base["source"].lignes[position] = ligne(fiche, q1="autre", **champs)
    synchroniser(db, base["enquete"])


@pytest.mark.parametrize("decision", ["validee", "rejetee"])
def test_anyone_with_the_right_decides_again_once_validated_answers_changed(db, base, decision):
    decider(base, "chef", "courte", "validee", "trajet connu")
    assert decider(base, "sous_chef", "courte", decision, "non").status_code == 403

    changer_les_reponses(db, base, 1, "courte", heure_fin="931")

    assert decider(base, "sous_chef", "courte", decision).status_code == 400  # motif
    droits(db, base, "sous_chef", [])
    assert decider(base, "sous_chef", "courte", decision, "revu").status_code == 403
    droits(db, base, "sous_chef", TOUT)
    assert decider(base, "sous_chef", "courte", decision, "revu").status_code == 201


def test_validation_protects_again_when_the_answers_come_back(db, base):
    decider(base, "chef", "courte", "validee", "trajet connu")
    origine = list(base["source"].lignes)
    changer_les_reponses(db, base, 1, "courte", heure_fin="931")
    base["source"].lignes = origine
    synchroniser(db, base["enquete"])

    assert decider(base, "sous_chef", "courte", "rejetee", "non").status_code == 403


def test_rejection_keeps_its_protection_when_the_answers_change(db, base):
    decider(base, "chef", "bonne", "rejetee", "fiche inventée")
    changer_les_reponses(db, base, 0, "bonne")

    assert decider(base, "sous_chef", "bonne", "validee", "non").status_code == 403
    assert decider(base, "principale", "bonne", "validee", "revu").status_code == 201


def test_decision_taken_in_the_meantime_is_not_replaced_unseen(db, base):
    vue = lire(base, "principale", "sans_heure")["version"]
    decider(base, "chef", "sans_heure", "validee")

    reponse = decider(base, "principale", "sans_heure", "rejetee", "non", version=vue)

    assert reponse.status_code == 409
    assert db.query(Evaluation).count() == 1
    assert decider(base, "principale", "sans_heure", "rejetee", "non").status_code == 201


def test_list_and_detail_give_the_same_version_after_a_decision(base):
    reponse = decider(base, "chef", "sans_heure", "validee")
    liste = client.get(url(base["enquete"], "/soumissions"),
                       headers=entetes(base["chef"].user)).json()["elements"]

    versions = {e["id_source"]: e["version"] for e in liste}

    assert versions["sans_heure"] == reponse.json()["version"]
    assert versions["sans_heure"] == lire(base, "chef", "sans_heure")["version"]
