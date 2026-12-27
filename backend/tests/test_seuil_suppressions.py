import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.donnees import EtatSynchro, Synchro
from app.services.synchro import executer, prendre_en_charge
from tests.fabriques import entetes, url
from tests.source_fictive import (  # noqa: F401
    enquete_prete, ligne, soumissions, source, synchroniser,
)

client = TestClient(app)


def preparer(db, source, presentes):
    objet, chef, agent = enquete_prete(db)
    source.lignes = [ligne(f"s{i}") for i in range(presentes)]
    synchroniser(db, objet)
    return objet, chef, agent


def supprimees(db, objet):
    return sum(s.supprimee_le is not None for s in soumissions(db, objet).values())


# Les deux seuils sont nécessaires : au moins 10, et plus de 10 %.
@pytest.mark.parametrize("presentes, disparues, refus", [
    (20, 9, False),    # 45 % mais moins de 10
    (100, 10, False),  # 10 mais exactement 10 %
    (99, 10, True),    # 10 et un peu plus de 10 %
    (100, 11, True),
    (200, 20, False),
    (200, 21, True),
])
def test_both_thresholds(db, source, presentes, disparues, refus):
    objet = preparer(db, source, presentes)[0]
    source.lignes = source.lignes[disparues:]

    synchro = synchroniser(db, objet)

    assert (synchro.etat == EtatSynchro.echec) is refus
    assert supprimees(db, objet) == (0 if refus else disparues)
    if refus:
        assert f"{disparues} soumissions sur {presentes}" in synchro.erreur
        assert synchro.suppressions_refusees == disparues


def test_refused_sync_changes_nothing_else(db, source):
    objet = preparer(db, source, 30)[0]
    source.lignes = [ligne("s29", q1="modifiée"), ligne("nouvelle")]

    synchroniser(db, objet)

    lignes = soumissions(db, objet)
    assert "nouvelle" not in lignes
    assert lignes["s29"].reponses["q1"] == "oui"


def relancer(db, objet, chef, **corps):
    reponse = client.post(url(objet, "/synchros"), headers=entetes(chef.user), json=corps)
    assert reponse.status_code == 201
    executer(db, prendre_en_charge(db))
    db.expire_all()
    return db.get(Synchro, reponse.json()["id"])


@pytest.mark.parametrize("acceptees, etat", [
    (None, EtatSynchro.echec), (14, EtatSynchro.echec), (15, EtatSynchro.reussie),
])
def test_deletions_are_accepted_explicitly_and_up_to_that_number(db, source, acceptees, etat):
    objet, chef, _ = preparer(db, source, 30)
    source.lignes = source.lignes[15:]

    synchro = relancer(db, objet, chef, suppressions_acceptees=acceptees)

    assert synchro.etat == etat
    assert supprimees(db, objet) == (15 if etat == EtatSynchro.reussie else 0)


def test_acceptance_is_for_one_sync_only(db, source):
    objet, chef, _ = preparer(db, source, 40)
    source.lignes = source.lignes[15:]
    relancer(db, objet, chef, suppressions_acceptees=15)

    source.lignes = source.lignes[12:]

    assert synchroniser(db, objet).etat == EtatSynchro.echec


def test_accepting_requires_the_right_to_manage_rules(db, source):
    objet, _, agent = preparer(db, source, 1)

    reponse = client.post(url(objet, "/synchros"), headers=entetes(agent.user),
                          json={"suppressions_acceptees": 15})

    assert reponse.status_code == 403
