# backend/app/services/messages_enquetes.py
"""
Messages d'une enquête. On écrit aux personnes placées sous soi, le niveau 1 à tous.
Les destinataires sont figés à l'envoi.
"""

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.enquetes import Membre
from app.models.messages_enquetes import CibleMessage, DestinataireMessage, MessageEnquete
from app.services.enquetes import descendants, lire_niveau, membres_actifs, verifier_modifiable


def _destinataires(db: Session, moi: Membre, cible, niveau_id, membre_id):
    """(membres, identifiant de la cible, nom de la cible)"""
    enquete_id = moi.enquete_id
    actifs = membres_actifs(db, enquete_id)
    if moi.niveau.position != 1:
        tous = db.query(Membre).filter(Membre.enquete_id == enquete_id).all()
        sous = descendants(tous, moi.id)
        actifs = [m for m in actifs if m.id in sous]
    actifs = [m for m in actifs if m.id != moi.id]

    if cible == CibleMessage.tous:
        return actifs, None, None
    if cible == CibleMessage.niveau:
        niveau = lire_niveau(db, enquete_id, niveau_id)
        if moi.niveau.position != 1 and niveau.position <= moi.niveau.position:
            raise HTTPException(status_code=403, detail="Ce niveau n'est pas placé sous vous.")
        return [m for m in actifs if m.niveau_id == niveau.id], niveau.id, niveau.nom
    choisi = [m for m in actifs if m.id == membre_id]
    if not choisi:
        raise HTTPException(status_code=404, detail="Membre introuvable")
    return choisi, membre_id, choisi[0].user.username


def envoyer(
    db: Session, moi: Membre, cible, titre: str, contenu: str, niveau_id=None, membre_id=None
) -> MessageEnquete:
    """L'appelant doit avoir verrouillé l'enquête."""
    verifier_modifiable(moi.enquete)
    destinataires, cible_id, cible_nom = _destinataires(db, moi, cible, niveau_id, membre_id)
    if not destinataires:
        raise HTTPException(status_code=400, detail="Personne à qui écrire.")
    message = MessageEnquete(
        enquete_id=moi.enquete_id, expediteur_id=moi.id, cible=cible,
        cible_id=cible_id, cible_nom=cible_nom,
        titre=titre, contenu=contenu,
    )
    db.add(message)
    db.flush()
    db.add_all(
        DestinataireMessage(message_id=message.id, membre_id=m.id, enquete_id=moi.enquete_id)
        for m in destinataires
    )
    db.flush()
    return message


def lister(db: Session, moi: Membre, page: int, taille: int):
    """Ceux que j'ai reçus et ceux que j'ai envoyés, les plus récents d'abord."""
    recus = select(DestinataireMessage.message_id).where(DestinataireMessage.membre_id == moi.id)
    requete = db.query(MessageEnquete).filter(
        MessageEnquete.enquete_id == moi.enquete_id,
        or_(MessageEnquete.expediteur_id == moi.id, MessageEnquete.id.in_(recus)),
    )
    total = requete.count()
    elements = (
        requete.options(joinedload(MessageEnquete.expediteur).joinedload(Membre.user))
        .order_by(MessageEnquete.id.desc()).offset((page - 1) * taille).limit(taille).all()
    )
    return total, elements
