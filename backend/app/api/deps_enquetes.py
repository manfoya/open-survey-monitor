# backend/app/api/deps_enquetes.py
"""Vérifications communes à toutes les routes /enquetes/{enquete_id}/."""

from fastapi import Depends, HTTPException, Path, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.enquetes import Droit, Enquete, Membre, nom_du_droit
from app.models.users import User

ID_MAX = 2**31 - 1


def get_non_admin(current_user: User = Depends(get_current_user)):
    if current_user.est_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Accès refusé.")
    return current_user


def get_membre(
    request: Request,
    enquete_id: int = Path(..., le=ID_MAX),
    db: Session = Depends(get_db),
    user: User = Depends(get_non_admin),
) -> Membre:
    """
    Le membre connecté dans cette enquête. 404 s'il n'en est pas membre, pour ne
    pas révéler que l'enquête existe.
    """
    if request.method != "GET":
        # Verrou posé avant de lire le membre : ses droits ne changent plus pendant la requête.
        db.query(Enquete.id).filter(Enquete.id == enquete_id).with_for_update().first()
    membre = (
        db.query(Membre)
        .filter(
            Membre.enquete_id == enquete_id,
            Membre.user_id == user.id,
            Membre.retire_le.is_(None),
        )
        .first()
    )
    if not membre:
        raise HTTPException(status_code=404, detail="Enquête introuvable")
    return membre


def exiger_droit(droit: Droit):
    def verifier(membre: Membre = Depends(get_membre)) -> Membre:
        if membre.niveau.position != 1 and droit.value not in membre.niveau.droits:
            raise HTTPException(status_code=403, detail=f"Il vous faut le droit {nom_du_droit(droit)}.")
        return membre

    return verifier


def exiger_responsable(membre: Membre = Depends(get_membre)) -> Membre:
    if membre.niveau.position != 1:
        raise HTTPException(status_code=403, detail="Réservé au responsable principal.")
    return membre
