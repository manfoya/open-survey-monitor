# backend/app/worker.py
"""
Processus de synchro, séparé de l'API : python -m app.worker

Un verrou PostgreSQL garantit qu'un seul tourne. Il est libéré par la base dès que
la connexion du processus se ferme, même après un arrêt brutal.
"""

import logging
import signal
import sys
import time

from sqlalchemy import text

from app.core.database import SessionLocal, engine
# Tous les modèles, pour que SQLAlchemy résolve leurs relations.
from app.models import (  # noqa: F401
    controles, dictionary, donnees, enquetes, message, quotas, settings, survey, users, zones,
    quotas_enquetes,
)
from app.services.synchro import executer, marquer_interrompues, planifier, prendre_en_charge

logger = logging.getLogger("synchro")

CLE_VERROU = 827_301_544
PAUSE_SECONDES = 5


def prendre_verrou():
    """Connexion qui détient le verrou, ou None si un autre processus l'a déjà."""
    connexion = engine.connect().execution_options(isolation_level="AUTOCOMMIT")
    if connexion.execute(text("SELECT pg_try_advisory_lock(:cle)"), {"cle": CLE_VERROU}).scalar():
        return connexion
    connexion.close()
    return None


def traiter_une_demande() -> bool:
    with SessionLocal() as db:
        planifier(db)
        synchro_id = prendre_en_charge(db)
        if synchro_id is None:
            return False
        logger.info("Synchro %s en cours", synchro_id)
        executer(db, synchro_id)
        logger.info("Synchro %s terminée", synchro_id)
        return True


def un_tour() -> bool:
    """
    Le verrou garantit qu'on est seul et les demandes sont traitées une à une : entre
    deux tours, une synchro encore en_cours a été abandonnée par une erreur ou un arrêt.
    """
    with SessionLocal() as db:
        marquer_interrompues(db)
    return traiter_une_demande()


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # Sans cela, le processus n°1 d'un conteneur ignore la demande d'arrêt.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

    verrou = prendre_verrou()
    if not verrou:
        logger.error("Un autre processus de synchro tourne déjà : arrêt.")
        return 1
    logger.info("Processus de synchro démarré")

    while True:
        # Si cette connexion est perdue, le verrou aussi : l'erreur arrête le processus.
        verrou.execute(text("SELECT 1"))
        travail = False
        try:
            travail = un_tour()
        except Exception as erreur:
            # Le type seul : un message pourrait contenir des données.
            logger.error("Erreur du processus : %s", type(erreur).__name__)
        if not travail:
            time.sleep(PAUSE_SECONDES)


if __name__ == "__main__":
    sys.exit(main())
