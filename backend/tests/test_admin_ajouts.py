"""L'admin place un compte dans une enquête, à la création ou après."""

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.enquetes import Membre, StatutEnquete
from app.models.users import User
from app.services.enquetes import CODE_REFUSE
from tests import fabriques
from tests.fabriques import entetes, membre, soumission

client = TestClient(app)
COMPTES = "/api/v1/admin/comptes"


@pytest.fixture
def base(db):
    """principale > chef > agent (001). Niveau 3 : collecter."""
    admin = fabriques.admin(db)
    objet = fabriques.enquete(db, niveaux=3, statut=StatutEnquete.active)
    principale = membre(db, objet, "principale", 1)
    chef = membre(db, objet, "chef", 2, principale)
    agent = membre(db, objet, "agent", 3, chef, droits=["collecter"], code_agent="001")
    return {"admin": admin, "objet": objet, "principale": principale, "chef": chef,
            "agent": agent}


def ajout(db, base, position=3, chef="chef", **champs):
    return {
        "enquete_id": base["objet"].id,
        "niveau_id": fabriques.niveau(db, base["objet"], position).id,
        "chef_id": base[chef].id, **champs,
    }


def creer(base, ajout_=None, nom="nouveau", **champs):
    return client.post(COMPTES, headers=entetes(base["admin"]), json={
        "username": nom, "password": "Mot-de-passe-fictif-2", "ajout": ajout_, **champs,
    })


def ajouter(base, compte, ajout_):
    return client.post(
        f"{COMPTES}/{compte.id}/enquetes", headers=entetes(base["admin"]), json=ajout_
    )


def ligne(db, nom):
    return db.query(Membre).join(User).filter(User.username == nom).populate_existing().first()


def test_account_and_membership_are_created_together(db, base):
    reponse = creer(base, ajout(db, base, code_agent="002"))

    assert reponse.status_code == 201
    assert reponse.json()["enquetes"] == ["Enquête fictive"]
    nouveau = ligne(db, "nouveau")
    assert (nouveau.chef_id, nouveau.code_agent) == (base["chef"].id, "002")


def test_a_refused_membership_creates_no_account(db, base):
    assert creer(base, ajout(db, base, code_agent="001")).status_code == 409

    assert db.query(User).filter_by(username="nouveau").count() == 0


def test_an_existing_account_is_added(db, base):
    compte = fabriques.compte(db, "libre")

    assert ajouter(base, compte, ajout(db, base)).status_code == 201
    assert ligne(db, "libre").chef_id == base["chef"].id
    assert ajouter(base, compte, ajout(db, base)).status_code == 409


def test_a_reserved_code_and_a_code_with_sheets_are_refused_alike(db, base):
    soumission(db, base["objet"], "libre-mais-recu", code_agent="009")
    compte = fabriques.compte(db, "libre")

    for code in ["001", "009"]:
        reponse = ajouter(base, compte, ajout(db, base, code_agent=code))
        assert (reponse.status_code, reponse.json()["detail"]) == (409, CODE_REFUSE)
    assert ligne(db, "libre") is None


def test_a_removed_member_keeps_its_code_and_cannot_leave_one_with_sheets(db, base):
    soumission(db, base["objet"], "fiche", base["agent"], code_agent="001")
    agent = base["agent"]
    compte = agent.user
    agent.retire_le = datetime.now(timezone.utc)
    db.commit()

    refus = ajouter(base, compte, ajout(db, base, code_agent="002"))
    assert (refus.status_code, refus.json()["detail"]) == (409, CODE_REFUSE)
    assert ajouter(base, compte, ajout(db, base)).status_code == 201
    assert ligne(db, "agent").code_agent == "001"


def test_the_usual_rules_apply(db, base):
    compte = fabriques.compte(db, "libre")

    # Niveau 1 : seulement par « Nommer le responsable ».
    assert ajouter(base, compte, ajout(db, base, position=1)).status_code == 409
    # Le chef doit être plus haut.
    assert ajouter(base, compte, ajout(db, base, position=2, chef="chef")).status_code == 400
    assert ajouter(base, compte, ajout(db, base, chef="agent")).status_code == 400
    # Un code exige le droit collecter.
    assert ajouter(
        base, compte, ajout(db, base, position=2, chef="principale", code_agent="7")
    ).status_code == 400
    # Plusieurs enquêtes : l'option doit être activée dans chacune.
    autre = fabriques.enquete(db, nom="Autre")
    membre(db, autre, "libre", 1)
    assert ajouter(base, compte, ajout(db, base)).status_code == 409
    assert creer(base, ajout(db, base), nom="chef-bis", est_admin=True).status_code == 400
    assert ajouter(base, base["admin"], ajout(db, base)).status_code == 400


def test_a_survey_without_first_level_or_finished_refuses(db, base):
    sans = fabriques.enquete(db, nom="Sans responsable")
    demande = {**ajout(db, base), "enquete_id": sans.id,
               "niveau_id": fabriques.niveau(db, sans, 2).id}
    reponse = creer(base, demande)
    assert reponse.status_code == 409 and "Nommez d'abord" in reponse.json()["detail"]

    base["objet"].statut = StatutEnquete.terminee
    db.commit()
    assert creer(base, ajout(db, base)).status_code == 409
    assert db.query(User).filter_by(username="nouveau").count() == 0


def test_the_admin_sees_names_and_levels_only(db, base):
    soumission(db, base["objet"], "fiche", base["agent"], code_agent="001")
    chemin = f"/api/v1/admin/enquetes/{base['objet'].id}/membres"

    reponse = client.get(chemin, headers=entetes(base["admin"]))

    assert reponse.status_code == 200
    assert {tuple(sorted(m)) for m in reponse.json()} == {("membre_id", "niveau_id", "username")}
    assert client.get(chemin, headers=entetes(base["principale"].user)).status_code == 403
    assert ajouter(
        {**base, "admin": base["principale"].user}, base["chef"].user, ajout(db, base)
    ).status_code == 403
