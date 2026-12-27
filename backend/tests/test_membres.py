import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.enquetes import Membre, StatutEnquete
from tests.fabriques import compte, enquete, entetes, membre, niveau, url

client = TestClient(app)
GERER = ["gerer_membres"]


@pytest.fixture
def base(db):
    """
    principale (1)
    ├── gestionnaire (2, gerer_membres) ── agent (3, collecter)
    └── voisin (2) ── autre_agent (3)
    """
    objet = enquete(db, niveaux=3)
    principale = membre(db, objet, "principale", 1)
    gestionnaire = membre(db, objet, "gestionnaire", 2, principale, droits=GERER)
    voisin = membre(db, objet, "voisin", 2, principale)
    agent = membre(db, objet, "agent", 3, gestionnaire, droits=["collecter"], code_agent="A1")
    autre_agent = membre(db, objet, "autre_agent", 3, voisin)
    compte(db, "recrue")
    return {
        "enquete": objet, "principale": principale, "gestionnaire": gestionnaire,
        "voisin": voisin, "agent": agent, "autre_agent": autre_agent,
    }


def ajouter(db, base, acteur="gestionnaire", position=3, username="recrue", **champs):
    objet = base["enquete"]
    donnees = {"username": username, "niveau_id": niveau(db, objet, position).id, **champs}
    return client.post(url(objet, "/membres"), headers=entetes(base[acteur].user), json=donnees)


def modifier(base, cible, acteur="gestionnaire", **champs):
    return client.patch(
        url(base["enquete"], f"/membres/{base[cible].id}"),
        headers=entetes(base[acteur].user), json=champs,
    )


def retirer(base, cible, acteur="gestionnaire"):
    return client.delete(
        url(base["enquete"], f"/membres/{base[cible].id}"), headers=entetes(base[acteur].user)
    )


def visibles(base, acteur):
    reponse = client.get(url(base["enquete"], "/membres"), headers=entetes(base[acteur].user))
    return {m["username"] for m in reponse.json()}


@pytest.mark.parametrize("acteur, attendus", [
    ("principale", {"principale", "gestionnaire", "voisin", "agent", "autre_agent"}),
    ("gestionnaire", {"gestionnaire", "agent"}),
    ("agent", {"agent"}),
])
def test_each_member_sees_their_team_only(base, acteur, attendus):
    assert visibles(base, acteur) == attendus


def test_manager_adds_a_member_under_themselves(db, base):
    reponse = ajouter(db, base, code_agent="R1")

    assert reponse.status_code == 201
    assert reponse.json()["chef_id"] == base["gestionnaire"].id
    assert reponse.json()["code_agent"] == "R1"


def test_without_the_right_nothing_can_be_managed(db, base):
    niveau(db, base["enquete"], 2).droits = []
    db.commit()

    assert ajouter(db, base).status_code == 403
    assert modifier(base, "agent", code_agent=None).status_code == 403
    assert retirer(base, "agent").status_code == 403


def test_manager_acts_only_below_themselves(base):
    for cible in ["principale", "voisin", "autre_agent", "gestionnaire"]:
        assert modifier(base, cible, code_agent=None).status_code == 404
        assert retirer(base, cible).status_code == 404


@pytest.mark.parametrize("position", [1, 2])
def test_manager_cannot_give_an_equal_or_higher_level(db, base, position):
    assert ajouter(db, base, position=position).status_code == 403
    niveau_id = niveau(db, base["enquete"], position).id
    assert modifier(base, "agent", niveau_id=niveau_id).status_code == 403


@pytest.mark.parametrize("chef", ["voisin", "principale"])
def test_manager_cannot_place_someone_under_another_team(db, base, chef):
    assert ajouter(db, base, chef_id=base[chef].id).status_code == 400
    assert modifier(base, "agent", chef_id=base[chef].id).status_code == 400


def test_manager_of_the_same_level_is_refused(db, base):
    reponse = ajouter(db, base, acteur="principale", chef_id=base["agent"].id)

    assert reponse.status_code == 400


def test_principal_moves_a_member_to_another_team(base):
    reponse = modifier(base, "agent", acteur="principale", chef_id=base["voisin"].id)

    assert reponse.json()["chef_id"] == base["voisin"].id


def test_level_cannot_drop_to_that_of_subordinates(db, base):
    niveau_id = niveau(db, base["enquete"], 3).id

    reponse = modifier(base, "gestionnaire", acteur="principale", niveau_id=niveau_id,
                       chef_id=base["voisin"].id)

    assert reponse.status_code == 409


@pytest.mark.parametrize("champs", [{"est_admin": True}, {"est_actif": False}],
                         ids=["admin", "inactif"])
def test_unusable_accounts_give_the_same_answer(db, base, champs):
    compte(db, "cible", **champs)

    reponse = ajouter(db, base, username="cible")

    assert reponse.status_code == 400
    assert reponse.json()["detail"] == "Compte introuvable ou non autorisé."


def test_unknown_account_says_to_ask_the_admin(db, base):
    reponse = ajouter(db, base, username="personne")

    assert reponse.status_code == 400
    assert reponse.json()["detail"] == (
        "Aucun compte avec cet identifiant. Demandez à l'administrateur de le créer."
    )


def test_same_person_cannot_be_added_twice(db, base):
    assert ajouter(db, base, username="autre_agent").status_code == 409


@pytest.mark.parametrize("position, code_agent, statut", [(3, "A1", 409), (3, "R1", 201)])
def test_agent_code_is_reserved(db, base, position, code_agent, statut):
    assert ajouter(db, base, position=position, code_agent=code_agent).status_code == statut


def test_agent_code_requires_the_collect_right(db, base):
    assert ajouter(db, base, acteur="principale", position=2, code_agent="R1").status_code == 400


def test_member_with_subordinates_cannot_be_removed(base):
    assert retirer(base, "gestionnaire", acteur="principale").status_code == 409
    assert retirer(base, "agent").status_code == 204
    assert retirer(base, "gestionnaire", acteur="principale").status_code == 204


def test_removed_member_keeps_row_and_code(db, base):
    assert retirer(base, "agent").status_code == 204

    db.expire_all()
    ligne = db.get(Membre, base["agent"].id)
    assert ligne.retire_le is not None and ligne.code_agent == "A1"
    assert "agent" not in visibles(base, "principale")
    headers = entetes(base["agent"].user)
    assert client.get(url(base["enquete"]), headers=headers).status_code == 404
    assert ajouter(db, base, code_agent="A1").status_code == 409


def test_returning_member_reuses_the_same_row(db, base):
    retirer(base, "agent")

    reponse = ajouter(db, base, username="agent")

    assert reponse.status_code == 201
    assert reponse.json()["id"] == base["agent"].id
    assert reponse.json()["code_agent"] == "A1"
    assert db.query(Membre).filter_by(user_id=base["agent"].user_id).count() == 1


@pytest.mark.parametrize("multi, statut", [(True, 201), (False, 409)])
def test_multi_surveys_when_adding(db, base, multi, statut):
    autre = enquete(db)
    niveau(db, autre, 1).multi_enquetes = multi
    niveau(db, base["enquete"], 3).multi_enquetes = multi
    db.commit()
    membre(db, autre, "recrue", 1)

    assert ajouter(db, base).status_code == statut


@pytest.mark.parametrize("multi, statut", [(True, 200), (False, 409)])
def test_multi_surveys_when_changing_level(db, base, multi, statut):
    autre = enquete(db)
    niveau(db, autre, 1).multi_enquetes = True
    niveau(db, base["enquete"], 3).multi_enquetes = True
    cible = niveau(db, base["enquete"], 2)
    cible.multi_enquetes = multi
    db.commit()
    membre(db, autre, "autre_agent", 1)

    reponse = modifier(base, "autre_agent", acteur="principale", niveau_id=cible.id,
                       chef_id=base["principale"].id)

    assert reponse.status_code == statut


@pytest.mark.parametrize("ailleurs", ["retire", "terminee"])
def test_removed_or_finished_participations_do_not_count(db, base, ailleurs):
    autre = enquete(db)
    premier = membre(db, autre, "chef.ailleurs", 1)
    ligne = membre(db, autre, "recrue", 2, premier)
    if ailleurs == "retire":
        retrait = client.delete(url(autre, f"/membres/{ligne.id}"), headers=entetes(premier.user))
        assert retrait.status_code == 204
    else:
        autre.statut = StatutEnquete.terminee
        db.commit()

    assert ajouter(db, base).status_code == 201


def test_finished_survey_members_are_read_only(db, base):
    base["enquete"].statut = StatutEnquete.terminee
    db.commit()

    assert ajouter(db, base).status_code == 409
    assert modifier(base, "agent", code_agent=None).status_code == 409
    assert retirer(base, "agent").status_code == 409
    assert visibles(base, "gestionnaire") == {"gestionnaire", "agent"}
