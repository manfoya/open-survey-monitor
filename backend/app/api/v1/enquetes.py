# backend/app/api/v1/enquetes.py

from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps_enquetes import exiger_responsable, get_membre, get_non_admin
from app.core.database import get_db
from app.models.enquetes import Enquete, Membre
from app.models.users import User
from app.schemas.enquetes import EnqueteOut, MoiOut, NiveauCreate, NiveauOut, NiveauUpdate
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


@router.post("/{enquete_id}/niveaux", response_model=NiveauOut, status_code=201)
def ajouter_niveau(
    donnees: NiveauCreate,
    membre: Membre = Depends(exiger_responsable),
    db: Session = Depends(get_db),
):
    niveau = regles.ajouter_niveau(db, membre.enquete, **donnees.model_dump())
    db.commit()
    return niveau


@router.patch("/{enquete_id}/niveaux/{niveau_id}", response_model=NiveauOut)
def modifier_niveau(
    niveau_id: int,
    donnees: NiveauUpdate,
    membre: Membre = Depends(exiger_responsable),
    db: Session = Depends(get_db),
):
    niveau = regles.lire_niveau(db, membre.enquete_id, niveau_id)
    regles.modifier_niveau(db, membre.enquete, niveau, **donnees.model_dump())
    db.commit()
    return niveau


@router.delete("/{enquete_id}/niveaux/{niveau_id}", status_code=204)
def supprimer_niveau(
    niveau_id: int,
    membre: Membre = Depends(exiger_responsable),
    db: Session = Depends(get_db),
):
    niveau = regles.lire_niveau(db, membre.enquete_id, niveau_id)
    regles.supprimer_niveau(db, membre.enquete, niveau)
    db.commit()
