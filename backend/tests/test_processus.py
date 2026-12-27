import subprocess
import sys
import time

import pytest

from app.models.donnees import EtatSynchro, OrigineSynchro, Synchro
from app import worker
from app.worker import prendre_verrou, traiter_une_demande
from tests.conftest import BACKEND_DIR
from tests.source_fictive import enquete_prete, soumissions, source, ligne  # noqa: F401


def demande(db, objet, etat=EtatSynchro.en_attente):
    synchro = Synchro(enquete_id=objet.id, origine=OrigineSynchro.manuelle, etat=etat)
    db.add(synchro)
    db.commit()
    return synchro


def attendre(db, synchro, etat):
    for _ in range(100):
        db.refresh(synchro)
        if synchro.etat == etat:
            return
        time.sleep(0.2)
    pytest.fail(f"état {synchro.etat} au lieu de {etat}")


def lancer_processus():
    return subprocess.Popen(
        [sys.executable, "-m", "app.worker"], cwd=BACKEND_DIR,
        stderr=subprocess.PIPE, text=True,
    )


def test_a_waiting_request_is_processed(db, source):
    objet = enquete_prete(db)[0]
    source.lignes = [ligne("s1")]
    synchro = demande(db, objet)

    assert traiter_une_demande() is True
    assert traiter_une_demande() is False

    db.refresh(synchro)
    assert synchro.etat == EtatSynchro.reussie
    assert set(soumissions(db, objet)) == {"s1"}


def test_the_lock_is_exclusive_until_released(database):
    premier = prendre_verrou()
    try:
        assert premier is not None
        assert prendre_verrou() is None
    finally:
        premier.invalidate()

    second = prendre_verrou()
    assert second is not None
    second.invalidate()


def test_second_process_stops_and_restart_fails_interrupted_sync(db, source):
    objet = enquete_prete(db)[0]
    interrompue = demande(db, objet, EtatSynchro.en_cours)
    premier = lancer_processus()
    try:
        # Au démarrage, la synchro restée en cours passe en échec.
        attendre(db, interrompue, EtatSynchro.echec)

        second = lancer_processus()
        _, sortie = second.communicate(timeout=30)
        assert second.returncode == 1
        assert "tourne déjà" in sortie
        assert premier.poll() is None
    finally:
        premier.terminate()
        premier.communicate(timeout=30)
    assert premier.returncode == 0


def test_unexpected_error_does_not_leave_a_sync_running(db, source, monkeypatch):
    objet = enquete_prete(db)[0]
    synchro = demande(db, objet)

    def panne(*args):
        raise ConnectionError("panne simulée")

    # La panne échappe au traitement de la synchro, comme une base injoignable.
    monkeypatch.setattr(worker, "executer", panne)
    with pytest.raises(ConnectionError):
        worker.un_tour()
    db.refresh(synchro)
    assert synchro.etat == EtatSynchro.en_cours

    assert worker.un_tour() is False

    db.refresh(synchro)
    assert synchro.etat == EtatSynchro.echec and "interrompue" in synchro.erreur
