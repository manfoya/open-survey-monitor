"""Règle doublon : ce qu'on montre de la première, et les variables ignorées."""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.controles import recalculer
from app.services.enquetes import verrouiller_enquete
from app.models.controles import Regle
from tests import fabriques
from tests.fabriques import entetes, url

client = TestClient(app)

VOIR = ["voir_details_controles"]


@pytest.fixture
def base(db):
    """principale > (chef > agent), (voisin > autre). La copie est chez le voisin."""
    objet = fabriques.enquete(db, niveaux=3, statut="active")
    principale = fabriques.membre(db, objet, "principale.fictive", 1)
    chef = fabriques.membre(db, objet, "chef.fictif", 2, principale, droits=VOIR)
    voisin = fabriques.membre(db, objet, "voisin.fictif", 2, principale)
    agent = fabriques.membre(db, objet, "agent.fictif", 3, chef)
    autre = fabriques.membre(db, objet, "autre.fictif", 3, voisin)
    premiere = fabriques.soumission(db, objet, "premiere", agent, statut="complet",
                                    reponses={"q1": "oui", "uuid": "a"})
    copie = fabriques.soumission(db, objet, "copie", autre, statut="complet",
                                 reponses={"q1": "oui", "uuid": "a"})
    return {"enquete": objet, "principale": principale, "chef": chef, "voisin": voisin,
            "premiere": premiere.id, "copie": copie.id}


def activer(db, base):
    objet = base["enquete"]
    db.add(Regle(enquete_id=objet.id, type="doublon", active=True, parametres={}))
    db.commit()
    verrouiller_enquete(db, objet.id)
    recalculer(db, objet.id)
    db.commit()


def lire(base, qui):
    detail = client.get(url(base["enquete"], f"/soumissions/{base['copie']}"),
                        headers=entetes(base[qui].user)).json()
    liste = client.get(url(base["enquete"], "/soumissions"),
                       headers=entetes(base[qui].user)).json()["elements"]
    assert [e["controles"] for e in liste if e["id"] == base["copie"]] == [detail["controles"]]
    return detail


def test_first_submission_is_named_only_to_who_can_see_it(db, base):
    activer(db, base)

    montree = lire(base, "principale")["controles"]
    assert montree[0]["valeur"] == {"soumission_id": base["premiere"], "id_source": "premiere"}

    # Le voisin voit les raisons, mais pas la première, qui est dans une autre équipe.
    cachee = lire(base, "voisin")["controles"]
    assert cachee == [{"type_regle": "doublon", "resultat": "a_evaluer", "valeur": None}]


def test_without_the_right_nothing_of_the_reason_is_shown(db, base):
    activer(db, base)
    base["voisin"].niveau.droits = []
    db.commit()

    fiche = lire(base, "voisin")

    assert (fiche["validite"], fiche["controles"]) == ("a_evaluer", None)
