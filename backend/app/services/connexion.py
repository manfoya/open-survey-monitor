# backend/app/services/connexion.py
"""
Ralentit les essais ratés. Un appareil qui a déjà réussi à se connecter à un compte a
son propre compteur : les essais d'un inconnu ne le bloquent pas.
"""

import hashlib
import hmac
import math
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.security import SECRET_KEY
from app.models.admin import EssaiConnexion

ESSAIS_LIBRES = 5
ATTENTE_MAX_SECONDES = 60
OUBLI = timedelta(minutes=15)
CONSERVATION = timedelta(days=1)


def _sceau(alea: str, identifiant: str) -> str:
    message = f"appareil:{alea}:{identifiant}".encode()
    return hmac.new(SECRET_KEY.encode(), message, hashlib.sha256).hexdigest()


def nouvel_appareil(identifiant: str) -> str:
    alea = secrets.token_hex(16)
    return f"{alea}.{_sceau(alea, identifiant)}"


def appareil_reconnu(identifiant: str, appareil: str) -> bool:
    alea, _, sceau = (appareil or "").partition(".")
    return bool(sceau) and hmac.compare_digest(
        sceau.encode(), _sceau(alea, identifiant).encode()
    )


def cle(identifiant: str, appareil: str) -> str:
    reconnu = appareil if appareil_reconnu(identifiant, appareil) else ""
    texte = f"{identifiant}\n{reconnu}".encode("utf-8", "surrogatepass")
    return hashlib.sha256(texte).hexdigest()


def reserver_essai(db: Session, cle_essai: str) -> int:
    """
    Compte l'essai comme raté avant de vérifier le mot de passe, pour que des essais
    simultanés ne passent pas tous. Rend les secondes à attendre, 0 si l'essai est permis.
    Un essai refusé n'allonge pas l'attente.
    """
    maintenant = datetime.now(timezone.utc)
    db.query(EssaiConnexion).filter(EssaiConnexion.dernier_le < maintenant - CONSERVATION).delete()
    db.execute(
        insert(EssaiConnexion)
        .values(cle=cle_essai, echecs=0, dernier_le=maintenant)
        .on_conflict_do_nothing()
    )
    essai = db.query(EssaiConnexion).filter_by(cle=cle_essai).with_for_update().one()
    if essai.attendre_jusqu_a and essai.attendre_jusqu_a > maintenant:
        attente = math.ceil((essai.attendre_jusqu_a - maintenant).total_seconds())
        db.commit()
        return attente

    if maintenant - essai.dernier_le > OUBLI:
        essai.echecs = 0
    essai.echecs += 1
    essai.dernier_le = maintenant
    if essai.echecs >= ESSAIS_LIBRES:
        secondes = min(2 ** min(essai.echecs - ESSAIS_LIBRES + 1, 16), ATTENTE_MAX_SECONDES)
        essai.attendre_jusqu_a = maintenant + timedelta(seconds=secondes)
    db.commit()
    return 0


def oublier(db: Session, cle_essai: str):
    db.query(EssaiConnexion).filter_by(cle=cle_essai).delete()
    db.commit()
