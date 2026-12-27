import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.enquetes import Membre, StatutEnquete
from app.services import enquetes as regles
from tests.fabriques import ADMIN_URL, admin, compte, enquete, entetes, membre, niveau

client = TestClient(app)


@pytest.fixture
def moi(db):
    return admin(db)


def nommer(moi, objet, username):
    return client.put(
        f"{ADMIN_URL}/{objet.id}/responsable", headers=entetes(moi), json={"username": username}
    )


def etat(db, objet):
    """{identifiant: (position, identifiant du chef, retiré)}"""
    db.expire_all()
    lignes = db.query(Membre).filter_by(enquete_id=objet.id).all()
    noms = {m.id: m.user.username for m in lignes}
    return {
        noms[m.id]: (m.niveau.position, noms.get(m.chef_id), m.retire_le is not None)
        for m in lignes
    }


def test_admin_names_the_first_principal(db, moi):
    objet = enquete(db)
    compte(db, "principale.fictive")

    reponse = nommer(moi, objet, "principale.fictive")

    assert reponse.json()["responsable"]["username"] == "principale.fictive"
    assert etat(db, objet) == {"principale.fictive": (1, None, False)}


@pytest.mark.parametrize("champs", [{"est_admin": True}, {"est_actif": False}, None],
                         ids=["admin", "inactif", "inconnu"])
def test_unusable_account_cannot_be_principal(db, moi, champs):
    objet = enquete(db)
    if champs is not None:
        compte(db, "cible.fictive", **champs)

    assert nommer(moi, objet, "cible.fictive").status_code == 400
    assert etat(db, objet) == {}


def test_replacement_keeps_the_old_row_and_moves_the_team(db, moi):
    objet = enquete(db, niveaux=3, statut=StatutEnquete.active)
    ancienne = membre(db, objet, "ancienne", 1)
    chef = membre(db, objet, "chef", 2, chef=ancienne)
    membre(db, objet, "agent", 3, chef=chef)
    compte(db, "nouvelle")

    assert nommer(moi, objet, "nouvelle").status_code == 200

    assert etat(db, objet) == {
        "ancienne": (1, None, True),
        "nouvelle": (1, None, False),
        "chef": (2, "nouvelle", False),
        "agent": (3, "chef", False),
    }


def test_promoted_member_keeps_their_subordinates(db, moi):
    objet = enquete(db, niveaux=3)
    ancienne = membre(db, objet, "ancienne", 1)
    promue = membre(db, objet, "promue", 2, chef=ancienne)
    membre(db, objet, "voisin", 2, chef=ancienne)
    membre(db, objet, "agent", 3, chef=promue)

    assert nommer(moi, objet, "promue").status_code == 200

    assert etat(db, objet) == {
        "ancienne": (1, None, True),
        "promue": (1, None, False),
        "voisin": (2, "promue", False),
        "agent": (3, "promue", False),
    }


def test_former_principal_can_come_back(db, moi):
    objet = enquete(db)
    membre(db, objet, "premiere", 1)
    compte(db, "seconde")
    nommer(moi, objet, "seconde")

    assert nommer(moi, objet, "premiere").status_code == 200

    assert etat(db, objet) == {"premiere": (1, None, False), "seconde": (1, None, True)}


def test_failed_replacement_changes_nothing(db, moi, monkeypatch):
    objet = enquete(db)
    ancienne = membre(db, objet, "ancienne", 1)
    membre(db, objet, "agent", 2, chef=ancienne)
    compte(db, "nouvelle")
    avant = etat(db, objet)
    reels = regles.membres_actifs

    def panne(*args):
        raise RuntimeError("panne simulée")

    # La panne survient après le retrait de l'ancienne et l'ajout de la nouvelle.
    monkeypatch.setattr(regles, "membres_actifs", panne)
    with pytest.raises(RuntimeError):
        nommer(moi, objet, "nouvelle")
    monkeypatch.setattr(regles, "membres_actifs", reels)

    assert etat(db, objet) == avant


@pytest.mark.parametrize("multi, code", [(True, 200), (False, 409)])
def test_principal_of_two_surveys(db, moi, multi, code):
    objet, autre = enquete(db), enquete(db)
    for chacune in [objet, autre]:
        niveau(db, chacune, 1).multi_enquetes = multi
    db.commit()
    membre(db, autre, "principale.fictive", 1)

    assert nommer(moi, objet, "principale.fictive").status_code == code


def test_finished_survey_keeps_its_principal(db, moi):
    objet = enquete(db, statut=StatutEnquete.terminee)
    compte(db, "nouvelle")

    assert nommer(moi, objet, "nouvelle").status_code == 409
