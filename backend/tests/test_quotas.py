"""Quotas : droits, hiérarchie, comptage à la demande et isolation des enquêtes."""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.controles import Regle
from app.models.donnees import VariableEnquete
from app.models.enquetes import Membre, StatutEnquete
from app.models.quotas_enquetes import ObjectifQuota
from app.services.controles import recalculer
from tests import fabriques
from tests.fabriques import admin, entetes, url

client = TestClient(app)

QUOTAS = ["gerer_quotas", "evaluer_soumissions", "rejeter_valides"]


def condition(valeur="2", champ="sexe"):
    return {"combinator": "and",
            "rules": [{"field": champ, "operator": "equals", "value": valeur}]}


def monter(db, nom="Enquête fictive"):
    """
    principale > chef > agent ; chef > ancien (retiré) ; principale > voisin > autre.
    Seuls les niveaux 2 gèrent les quotas ; les chefs n'ont pas le droit collecter.
    """
    objet = fabriques.enquete(db, niveaux=3, nom=nom, statut=StatutEnquete.active)
    prefixe = f"{objet.id}."
    principale = fabriques.membre(db, objet, prefixe + "principale", 1)
    chef = fabriques.membre(db, objet, prefixe + "chef", 2, principale, droits=QUOTAS)
    voisin = fabriques.membre(db, objet, prefixe + "voisin", 2, principale)
    agent = fabriques.membre(db, objet, prefixe + "agent", 3, chef, droits=["collecter"])
    ancien = fabriques.membre(db, objet, prefixe + "ancien", 3, chef)
    autre = fabriques.membre(db, objet, prefixe + "autre", 3, voisin)
    ancien.retire_le = "2026-01-10T00:00:00Z"
    db.add(VariableEnquete(enquete_id=objet.id, nom_source="sexe", libelle="Sexe", type="liste"))
    db.commit()
    return {"enquete": objet, "principale": principale, "chef": chef, "voisin": voisin,
            "agent": agent, "ancien": ancien, "autre": autre, "numero": 0}


@pytest.fixture
def base(db):
    return monter(db)


def appeler(base, qui, methode, suite="", **corps):
    options = {"json": corps} if corps else {}
    return client.request(
        methode, url(base["enquete"], f"/quotas{suite}"),
        headers=entetes(base[qui].user), **options,
    )


def creer(base, qui="principale", **champs):
    donnees = {"description": "Femmes fictives", "definition": condition(), **champs}
    return appeler(base, qui, "POST", **donnees)


def fixer(base, quota, qui, cible_de, cible=10):
    return appeler(base, qui, "PUT", f"/{quota}/objectifs/{base[cible_de].id}", cible=cible)


def lire(base, qui="principale"):
    return appeler(base, qui, "GET").json()


def objectifs(base, qui="principale"):
    """{nom: (realises, a_evaluer)} du premier quota."""
    return {
        o["username"].split(".")[1]: (o["realises"], o["a_evaluer"])
        for o in lire(base, qui)[0]["objectifs"]
    }


def fiches(db, base, qui, nombre, validite="valide", sexe="2", **champs):
    ajoutees = []
    for _ in range(nombre):
        base["numero"] += 1
        ajoutees.append(fabriques.soumission(
            db, base["enquete"], f"s{base['numero']}", base[qui] if qui else None,
            statut="complet", validite=validite, reponses={"sexe": sexe}, **champs,
        ))
    return ajoutees


def test_only_the_right_creates_a_quota(base):
    assert creer(base, "agent").status_code == 403
    assert creer(base, "voisin").status_code == 201  # même niveau que le chef
    assert creer(base, "principale").status_code == 201


def test_a_bad_condition_is_refused(base):
    reponse = creer(base, definition=condition(champ="inconnue"))

    assert reponse.status_code == 422
    assert "inconnue" in reponse.json()["detail"]
    assert lire(base) == []


def test_only_valid_submissions_count_and_the_others_are_given_apart(db, base):
    creer(base)
    fiches(db, base, "agent", 3)
    fiches(db, base, "agent", 2, "a_evaluer")
    fiches(db, base, "agent", 1, "invalide")
    fiches(db, base, "agent", 1, sexe="1")                        # hors condition
    fiches(db, base, "agent", 1, supprimee_le="2026-02-01T00:00:00Z")
    fiches(db, base, "agent", 1, None)                            # partielle : sans validité

    quota = lire(base)[0]

    assert (quota["realises"], quota["a_evaluer"]) == (3, 2)


def test_a_member_cumulates_the_people_below_including_removed_ones(db, base):
    quota = creer(base).json()["id"]
    for qui in ["principale", "chef", "voisin", "agent", "autre"]:
        assert fixer(base, quota, "principale", qui).status_code == 200
    fiches(db, base, "chef", 1)
    fiches(db, base, "agent", 2)
    fiches(db, base, "ancien", 4)
    fiches(db, base, "autre", 8)
    fiches(db, base, None, 16)                                    # sans membre
    fiches(db, base, "agent", 1, "a_evaluer")

    assert objectifs(base) == {
        "principale": (31, 1), "chef": (7, 1), "voisin": (8, 0), "agent": (2, 1),
        "autre": (8, 0),
    }
    assert lire(base)[0]["realises"] == 31


def test_everyone_sees_their_own_objectives_and_those_of_their_teams(db, base):
    quota = creer(base).json()["id"]
    for qui in ["principale", "chef", "voisin", "agent", "autre"]:
        fixer(base, quota, "principale", qui)
    fiches(db, base, "agent", 2)
    fiches(db, base, "autre", 8)
    fiches(db, base, None, 16)

    assert set(objectifs(base, "chef")) == {"chef", "agent"}
    assert set(objectifs(base, "agent")) == {"agent"}
    assert lire(base, "chef")[0]["realises"] == 2
    assert lire(base, "voisin")[0]["realises"] == 8


def test_targets_are_set_below_oneself(base):
    quota = creer(base).json()["id"]

    assert fixer(base, quota, "chef", "agent").status_code == 200
    assert fixer(base, quota, "chef", "chef").status_code == 403
    assert fixer(base, quota, "chef", "autre").status_code == 404
    assert fixer(base, quota, "chef", "principale").status_code == 404
    assert fixer(base, quota, "agent", "agent").status_code == 403
    assert fixer(base, quota, "principale", "principale").status_code == 200


def test_a_removed_member_gets_no_new_target_but_an_existing_one_stays(db, base):
    quota = creer(base).json()["id"]
    assert fixer(base, quota, "chef", "ancien").status_code == 409

    fixer(base, quota, "chef", "agent", 5)
    base["agent"].retire_le = "2026-02-01T00:00:00Z"
    db.commit()

    assert fixer(base, quota, "chef", "agent", 0).status_code == 200
    objectif = lire(base, "chef")[0]["objectifs"][0]
    assert (objectif["retire"], objectif["cible"], objectif["taux"]) == (True, 0, None)


def test_exceeding_a_target_is_shown_as_it_is(db, base):
    quota = creer(base).json()["id"]
    fixer(base, quota, "principale", "agent", 2)
    fiches(db, base, "agent", 3)

    assert lire(base)[0]["objectifs"][0]["taux"] == 150.0


@pytest.mark.parametrize("cible", [-1, "beaucoup", None])
def test_a_target_is_a_positive_number(base, cible):
    quota = creer(base).json()["id"]

    assert fixer(base, quota, "principale", "agent", cible).status_code == 422


def test_a_quota_is_changed_only_if_all_its_targets_are_below(base):
    quota = creer(base, "chef").json()["id"]
    fixer(base, quota, "principale", "agent")
    renommer = {"description": "Renommé"}

    assert appeler(base, "chef", "PATCH", f"/{quota}", **renommer).status_code == 200
    # Un objectif pour soi-même n'est pas « sous soi ».
    fixer(base, quota, "principale", "chef")
    assert appeler(base, "chef", "PATCH", f"/{quota}", **renommer).status_code == 403
    assert appeler(base, "chef", "PATCH", f"/{quota}", est_actif=False).status_code == 403
    assert appeler(base, "agent", "PATCH", f"/{quota}", **renommer).status_code == 403
    reponse = appeler(base, "principale", "PATCH", f"/{quota}", est_actif=False)
    assert (reponse.status_code, reponse.json()["est_actif"]) == (200, False)


def test_a_quota_is_never_deleted(base):
    quota = creer(base).json()["id"]

    assert appeler(base, "principale", "DELETE", f"/{quota}").status_code in (404, 405)


def test_changing_the_condition_changes_the_count(db, base):
    quota = creer(base).json()["id"]
    fiches(db, base, "agent", 2)
    fiches(db, base, "agent", 5, sexe="1")

    reponse = appeler(base, "principale", "PATCH", f"/{quota}", definition=condition("01"))

    assert reponse.json()["realises"] == 5


def test_disappeared_variable_is_reported_and_the_count_goes_on(db, base):
    creer(base)
    fiches(db, base, "agent", 2)
    db.query(VariableEnquete).update({"absente_de_la_source": True})
    db.commit()

    quota = lire(base)[0]

    assert quota["realises"] == 2
    assert quota["signalements"] == ["La variable « sexe » a disparu de la source."]


def test_two_surveys_are_never_mixed(db, base):
    autre = monter(db, "Autre enquête fictive")
    mien, sien = creer(base).json()["id"], creer(autre).json()["id"]
    fiches(db, base, "agent", 2)
    fiches(db, autre, "agent", 7)

    assert [(q["id"], q["realises"]) for q in lire(base)] == [(mien, 2)]
    assert appeler(base, "principale", "PATCH", f"/{sien}", est_actif=False).status_code == 404
    assert fixer(base, sien, "principale", "agent").status_code == 404
    etranger = f"/{mien}/objectifs/{autre['agent'].id}"
    assert appeler(base, "principale", "PUT", etranger, cible=1).status_code == 404
    assert client.get(url(autre["enquete"], "/quotas"),
                      headers=entetes(base["principale"].user)).status_code == 404


def test_the_admin_sees_nothing(db, base):
    reponse = client.get(url(base["enquete"], "/quotas"), headers=entetes(admin(db)))

    assert reponse.status_code == 403


def test_a_finished_survey_is_read_only(db, base):
    quota = creer(base).json()["id"]
    base["enquete"].statut = StatutEnquete.terminee
    db.commit()

    assert creer(base).status_code == 409
    assert appeler(base, "principale", "PATCH", f"/{quota}", est_actif=False).status_code == 409
    assert fixer(base, quota, "principale", "agent").status_code == 409
    assert len(lire(base)) == 1


def test_a_validated_then_rejected_submission(db, base):
    """Le compte suit la dernière décision, sans compteur à corriger."""
    creer(base)
    fiche, = fiches(db, base, "agent", 1, None)
    # Sans heure de début ni de fin, la durée est à évaluer.
    db.add(Regle(enquete_id=base["enquete"].id, type="duree_minimale", active=True,
                 parametres={"minutes": 5}))
    db.commit()
    recalculer(db, base["enquete"].id)
    db.commit()
    adresse = url(base["enquete"], f"/soumissions/{fiche.id}")

    def decider(decision, motif):
        chef = entetes(base["chef"].user)
        version = client.get(adresse, headers=chef).json()["version"]
        reponse = client.post(f"{adresse}/decisions", headers=chef, json={
            "decision": decision, "motif": motif, "version": version,
        })
        assert reponse.status_code == 201, reponse.text
        quota = lire(base)[0]
        return quota["realises"], quota["a_evaluer"]

    assert (lire(base)[0]["realises"], lire(base)[0]["a_evaluer"]) == (0, 1)
    assert decider("validee", "vue") == (1, 0)
    assert decider("rejetee", "inventée") == (0, 0)


def test_a_quota_is_changed_by_its_creator_someone_above_or_the_first_level(db, base):
    base["sous_chef"] = base["agent"]
    base["agent"].niveau.droits = ["collecter", "gerer_quotas"]
    db.commit()
    du_chef = creer(base, "chef").json()
    du_sous_chef = creer(base, "sous_chef").json()["id"]
    assert du_chef["createur_id"] == base["chef"].id

    def renommer(qui, quota):
        return appeler(base, qui, "PATCH", f"/{quota}", description="Renommé").status_code

    assert renommer("chef", du_chef["id"]) == 200
    assert renommer("principale", du_chef["id"]) == 200
    assert renommer("voisin", du_chef["id"]) == 403          # même niveau, autre branche
    assert renommer("sous_chef", du_chef["id"]) == 403       # placé en dessous
    assert renommer("chef", du_sous_chef) == 200             # au-dessus du créateur
    assert renommer("voisin", du_sous_chef) == 403


def test_a_quota_of_the_first_level_is_not_changed_from_below(base):
    quota = creer(base, "principale").json()["id"]

    assert appeler(base, "chef", "PATCH", f"/{quota}", est_actif=False).status_code == 403


def supprimer(base, quota, qui, cible_de):
    return appeler(base, qui, "DELETE", f"/{quota}/objectifs/{base[cible_de].id}")


def test_a_target_is_deleted_by_those_who_can_set_it(db, base):
    quota = creer(base, "chef").json()["id"]
    for qui in ["principale", "chef", "agent", "autre"]:
        fixer(base, quota, "principale", qui)
    # Objectif fixé avant le retrait du membre.
    db.add(ObjectifQuota(enquete_id=base["enquete"].id, quota_id=quota,
                         membre_id=base["ancien"].id, cible=3))
    db.commit()

    assert supprimer(base, quota, "chef", "chef").status_code == 403
    assert supprimer(base, quota, "chef", "autre").status_code == 404
    assert supprimer(base, quota, "agent", "agent").status_code == 403
    assert supprimer(base, quota, "chef", "agent").status_code == 204
    assert supprimer(base, quota, "chef", "agent").status_code == 404
    assert supprimer(base, quota, "chef", "ancien").status_code == 204   # membre retiré
    assert set(objectifs(base)) == {"principale", "chef", "autre"}


def test_deleting_a_target_lets_the_creator_change_the_quota_again(base):
    quota = creer(base, "chef").json()["id"]
    fixer(base, quota, "principale", "autre")
    assert appeler(base, "chef", "PATCH", f"/{quota}", est_actif=False).status_code == 403

    assert supprimer(base, quota, "principale", "autre").status_code == 204

    assert appeler(base, "chef", "PATCH", f"/{quota}", est_actif=False).status_code == 200


def test_targets_of_a_finished_survey_are_kept(db, base):
    quota = creer(base).json()["id"]
    fixer(base, quota, "principale", "agent")
    base["enquete"].statut = StatutEnquete.terminee
    db.commit()

    assert supprimer(base, quota, "principale", "agent").status_code == 409


def test_the_first_level_target_counts_the_whole_survey(db, base):
    """Le responsable remplacé et ses anciens subordonnés comptent aussi."""
    quota = creer(base).json()["id"]
    fiches(db, base, "principale", 1)
    fiches(db, base, "ancien", 2)
    fiches(db, base, None, 4)
    nouvelle = fabriques.compte(db, "nouvelle.principale")
    reponse = client.put(
        f"{fabriques.ADMIN_URL}/{base['enquete'].id}/responsable",
        headers=entetes(admin(db)), json={"username": nouvelle.username},
    )
    assert reponse.status_code == 200, reponse.text
    base["nouvelle"] = db.query(Membre).filter_by(user_id=nouvelle.id).one()

    assert fixer(base, quota, "nouvelle", "nouvelle").status_code == 200

    objectif, = lire(base, "nouvelle")[0]["objectifs"]
    assert objectif["realises"] == 7


def test_variables_for_a_quota_without_the_right_to_set_rules(db, base):
    db.add(VariableEnquete(
        enquete_id=base["enquete"].id, nom_source="liste", libelle="Membres", type="nombre",
        repetee=True,
    ))
    db.commit()

    reponse = appeler(base, "chef", "GET", "/variables")

    assert reponse.status_code == 200
    assert [(v["nom_source"], v["libelle"]) for v in reponse.json()] == [("sexe", "Sexe")]
    assert "in_list" in reponse.json()[0]["operateurs"]
    assert "greater_than" not in reponse.json()[0]["operateurs"]
    assert appeler(base, "agent", "GET", "/variables").status_code == 403


def test_each_quota_says_who_may_change_it(base):
    creer(base, "principale")
    du_chef = creer(base, "chef", description="Du chef").json()

    assert [q["modifiable"] for q in lire(base, "principale")] == [True, True]
    assert [q["modifiable"] for q in lire(base, "chef")] == [False, True]
    assert [q["modifiable"] for q in lire(base, "agent")] == [False, False]
    # Un objectif hors de sa portée.
    fixer(base, du_chef["id"], "principale", "autre")
    assert [q["modifiable"] for q in lire(base, "chef")] == [False, False]
