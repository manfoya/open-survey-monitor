# backend/app/api/v1/messages_enquetes.py
"""Messages d'une enquête : envoi et lecture."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps_enquetes import exiger_droit, get_membre
from app.core.database import get_db
from app.models.enquetes import Droit, Membre
from app.models.messages_enquetes import MessageEnquete
from app.schemas.messages_enquetes import MessageIn, MessageOut, PageMessages
from app.services import messages_enquetes

router = APIRouter()


def _sortie(message: MessageEnquete, moi: Membre) -> MessageOut:
    return MessageOut(
        id=message.id, expediteur_id=message.expediteur_id,
        expediteur=message.expediteur.user.username, cible=message.cible,
        cible_id=message.cible_id, cible_nom=message.cible_nom, titre=message.titre,
        contenu=message.contenu, envoye_le=message.envoye_le,
        envoye_par_moi=message.expediteur_id == moi.id,
    )


@router.get("/{enquete_id}/messages", response_model=PageMessages)
def lister_messages(
    page: int = Query(1, ge=1, le=1_000_000),
    taille: int = Query(50, ge=1, le=200),
    membre: Membre = Depends(get_membre),
    db: Session = Depends(get_db),
):
    total, elements = messages_enquetes.lister(db, membre, page, taille)
    return PageMessages(
        total=total, page=page, taille=taille,
        elements=[_sortie(m, membre) for m in elements],
    )


@router.post("/{enquete_id}/messages", response_model=MessageOut, status_code=201)
def envoyer_message(
    donnees: MessageIn,
    membre: Membre = Depends(exiger_droit(Droit.envoyer_messages)),
    db: Session = Depends(get_db),
):
    message = messages_enquetes.envoyer(db, membre, **donnees.model_dump())
    db.commit()
    return _sortie(message, membre)
