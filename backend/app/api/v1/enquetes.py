# backend/app/api/v1/enquetes.py

from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps_enquetes import get_membre, get_non_admin
from app.core.database import get_db
from app.models.enquetes import Enquete, Membre
from app.models.users import User
from app.schemas.enquetes import EnqueteOut, MoiOut, NiveauOut
from app.services import enquetes as regles

router = APIRouter()


@router.get("/", response_model=List[EnqueteOut])
def lister_mes_enquetes(db: Session = Depends(get_db), user: User = Depends(get_non_admin)):
    return (
        db.query(Enquete)
        .join(Membre, Membre.enquete_id == Enquete.id)
        .filter(Membre.user_id == user.id, Membre.retire_le.is_(None))
        .order_by(Enquete.id)
        .all()
    )


@router.get("/{enquete_id}", response_model=EnqueteOut)
def lire_enquete(membre: Membre = Depends(get_membre)):
    return membre.enquete


@router.get("/{enquete_id}/moi", response_model=MoiOut)
def lire_moi(membre: Membre = Depends(get_membre)):
    return MoiOut(
        membre_id=membre.id,
        niveau=NiveauOut.model_validate(membre.niveau),
        chef_id=membre.chef_id,
        code_agent=membre.code_agent,
    )


@router.get("/{enquete_id}/niveaux", response_model=List[NiveauOut])
def lister_niveaux(membre: Membre = Depends(get_membre), db: Session = Depends(get_db)):
    return regles.lister_niveaux(db, membre.enquete_id)
