import logging
from datetime import date, datetime, timezone

import pytest

from app.connecteurs import ErreurSource
from app.models.donnees import EtatSynchro
from app.models.enquetes import StatutEnquete
from app.services import synchro as moteur
from tests.fabriques import membre
from tests.source_fictive import (  # noqa: F401
    ADRESSE, SECRET, enquete_prete, ligne, soumissions, source, synchroniser,
)


@pytest.fixture
def base(db, source):
    objet, chef, agent = enquete_prete(db)
    source.lignes = [ligne("s1"), ligne("s2"), ligne("s3")]
    return objet, chef, agent


def resume(synchro):
    return (synchro.lues, synchro.ajoutees, synchro.modifiees, synchro.supprimees)


def test_first_sync_converts_and_links(db, base):
    objet, _, agent = base

    synchro = synchroniser(db, objet)

    assert synchro.etat == EtatSynchro.reussie and synchro.fin is not None
    assert resume(synchro) == (3, 3, 0, 0)
    s1 = soumissions(db, objet)["s1"]
    assert (s1.membre_id, s1.statut.value, s1.date_entretien) == (agent.id, "complet", date(2026, 1, 5))
    assert s1.debut == datetime(2026, 1, 5, 8, 30, tzinfo=timezone.utc)
    assert (s1.latitude, s1.longitude) == (6.37, 2.42)
    assert s1.reponses["q1"] == "oui"


def test_changes_deletions_and_reappearance(db, base, source):
    objet = base[0]
    synchroniser(db, objet)
    assert resume(synchroniser(db, objet)) == (3, 0, 0, 0)

    source.lignes = [ligne("s1", q1="non"), ligne("s2"), ligne("s4")]
    assert resume(synchroniser(db, objet)) == (3, 1, 1, 1)
    lignes = soumissions(db, objet)
    assert lignes["s3"].supprimee_le is not None
    assert lignes["s1"].reponses["q1"] == "non"

    source.lignes.append(ligne("s3"))
    assert resume(synchroniser(db, objet)) == (4, 0, 1, 0)
    assert soumissions(db, objet)["s3"].supprimee_le is None


@pytest.mark.parametrize("panne_apres", [0, 2])
def test_interrupted_reading_changes_nothing(db, base, source, panne_apres):
    objet = base[0]
    synchroniser(db, objet)
    source.lignes = [ligne("s1", q1="non"), ligne("s9"), ligne("s8"), ligne("s7")]
    source.taille_lot, source.panne_apres = 2, panne_apres

    synchro = synchroniser(db, objet)

    assert synchro.etat == EtatSynchro.echec and "coupée" in synchro.erreur
    lignes = soumissions(db, objet)
    assert set(lignes) == {"s1", "s2", "s3"}
    assert lignes["s1"].reponses["q1"] == "oui"
    assert all(s.supprimee_le is None for s in lignes.values())


def test_failure_while_writing_changes_nothing(db, base, source, monkeypatch):
    objet = base[0]
    source.variables = source.variables[:]
    reel = moteur.convertir
    appels = []

    def panne(*args):
        appels.append(1)
        if len(appels) == 3:
            raise RuntimeError("panne simulée")
        return reel(*args)

    monkeypatch.setattr(moteur, "convertir", panne)

    assert synchroniser(db, objet).etat == EtatSynchro.echec
    assert soumissions(db, objet) == {}


def test_empty_source_is_a_failure_when_data_exists(db, base, source):
    objet = base[0]
    synchroniser(db, objet)
    source.lignes = []

    synchro = synchroniser(db, objet)

    assert synchro.etat == EtatSynchro.echec and "aucune soumission" in synchro.erreur
    assert all(s.supprimee_le is None for s in soumissions(db, objet).values())


def test_empty_source_is_fine_for_a_new_survey(db, base, source):
    source.lignes = []

    assert synchroniser(db, base[0]).etat == EtatSynchro.reussie


def test_identical_repetition_is_kept_once(db, base, source):
    source.lignes = [ligne("s1"), ligne("s2"), ligne("s1")]
    source.taille_lot = 2

    synchro = synchroniser(db, base[0])

    assert synchro.etat == EtatSynchro.reussie
    assert resume(synchro) == (2, 2, 0, 0)


def test_different_repetition_fails_without_showing_answers(db, base, source):
    source.lignes = [ligne("s1", q1="réponse-privée"), ligne("s1", q1="autre-privée")]

    synchro = synchroniser(db, base[0])

    assert synchro.etat == EtatSynchro.echec
    assert "s1" in synchro.erreur and "privée" not in synchro.erreur
    assert soumissions(db, base[0]) == {}


@pytest.mark.parametrize("identifiant", ["", None])
def test_submission_without_identifier_is_a_failure(db, base, source, identifiant):
    source.lignes = [ligne(identifiant)]

    assert synchroniser(db, base[0]).etat == EtatSynchro.echec


def test_settings_problems_are_counted(db, base, source):
    source.lignes = [
        ligne("s1", etat="9"),
        ligne("s2", agent="INCONNU"),
        ligne("s3", jour="05/01/2026"),
        ligne("s4", lat="6,37"),
        ligne("s5", lat="0", lon="0", agent=""),
    ]

    synchro = synchroniser(db, base[0])

    assert synchro.etat == EtatSynchro.reussie
    assert (synchro.statuts_non_declares, synchro.codes_inconnus) == (1, 1)
    assert (synchro.dates_illisibles, synchro.gps_illisibles) == (1, 1)


def test_unknown_code_is_kept_then_linked_when_the_member_exists(db, base, source):
    objet, chef, _ = base
    source.lignes = [ligne("s1", agent="A2")]
    synchroniser(db, objet)
    s1 = soumissions(db, objet)["s1"]
    assert (s1.code_agent, s1.membre_id) == ("A2", None)

    nouveau = membre(db, objet, "nouvel.agent", 2, chef, code_agent="A2")
    synchroniser(db, objet)

    assert soumissions(db, objet)["s1"].membre_id == nouveau.id


@pytest.mark.parametrize("statut", [StatutEnquete.preparation, StatutEnquete.terminee])
def test_only_active_surveys_are_synced(db, base, statut):
    objet = base[0]
    objet.statut = statut
    db.commit()

    synchro = synchroniser(db, objet)

    assert synchro.etat == EtatSynchro.echec and "pas active" in synchro.erreur
    assert soumissions(db, objet) == {}


def test_errors_and_logs_never_show_the_source(db, base, source, caplog):
    source.erreur = ErreurSource(f"{ADRESSE} refuse {SECRET['password']}")
    assert synchroniser(db, base[0]).erreur == "*** refuse ***"

    source.erreur = RuntimeError(SECRET["password"])
    with caplog.at_level(logging.DEBUG):
        synchro = synchroniser(db, base[0])

    assert synchro.erreur == "Erreur interne (RuntimeError)."
    assert SECRET["password"] not in caplog.text


def test_two_surveys_with_the_same_source_ids(db, base, source):
    premiere = base[0]
    seconde, _, agent = enquete_prete(db, nom="Seconde")
    synchroniser(db, premiere)
    source.lignes = [ligne("s1", q1="seconde")]

    synchroniser(db, seconde)

    assert soumissions(db, seconde)["s1"].membre_id == agent.id
    assert soumissions(db, seconde)["s1"].reponses["q1"] == "seconde"
    lignes = soumissions(db, premiere)
    assert lignes["s1"].reponses["q1"] == "oui"
    assert all(s.supprimee_le is None for s in lignes.values())
