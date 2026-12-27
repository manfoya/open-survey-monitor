"""Les décisions proposées à l'affichage, comparées à ce que l'enregistrement accepte."""

import pytest

from app.models.enquetes import StatutEnquete
from tests.test_evaluations import (  # noqa: F401
    TOUT, base, client, decider, droits, lire, source,
)

FICHES = ["bonne", "courte", "sans_heure"]
QUI = ["principale", "chef", "sous_chef", "agent"]


def actions(base, qui, fiche):
    detail = lire(base, qui, fiche)
    return {a["decision"]: a["motif_obligatoire"] for a in detail.get("actions", [])}


def test_actions_follow_the_rights(db, base):
    assert actions(base, "chef", "bonne") == {"rejetee": True}
    assert actions(base, "chef", "courte") == {"validee": True, "rejetee": True}
    assert actions(base, "chef", "sans_heure") == {"validee": False, "rejetee": True}
    assert actions(base, "agent", "sans_heure") == {}

    droits(db, base, "chef", ["evaluer_soumissions"])
    assert actions(base, "chef", "bonne") == {}
    assert actions(base, "chef", "courte") == {"rejetee": True}


@pytest.mark.parametrize("liste", [TOUT, ["evaluer_soumissions"], ["rejeter_valides"], []])
def test_a_listed_action_is_accepted_and_an_unlisted_one_is_refused(db, base, liste):
    droits(db, base, "sous_chef", liste)
    for fiche in FICHES:
        for decision in ["validee", "rejetee"]:
            permis = actions(base, "sous_chef", fiche)
            refusee = decider(base, "sous_chef", fiche, decision, "Motif fictif.")
            # Ce qui s'applique déjà n'est pas reproposé, mais reste accepté.
            if decision in permis:
                assert refusee.status_code == 201, (fiche, decision, refusee.json())
            elif refusee.status_code == 201:
                assert lire(base, "sous_chef", fiche)["decisions"][-2]["decision"] == decision


def test_an_applied_decision_is_not_offered_again_and_a_superior_keeps_the_last_word(base):
    assert decider(base, "chef", "sans_heure", "validee").status_code == 201

    assert actions(base, "chef", "sans_heure") == {"rejetee": True}
    assert actions(base, "sous_chef", "sans_heure") == {}
    assert actions(base, "principale", "sans_heure") == {"rejetee": True}


def test_a_finished_survey_offers_nothing_and_the_server_refuses(db, base):
    objet = db.merge(base["enquete"])
    objet.statut = StatutEnquete.terminee
    db.commit()

    assert actions(base, "principale", "sans_heure") == {}
    assert decider(base, "principale", "sans_heure", "validee").status_code == 409
