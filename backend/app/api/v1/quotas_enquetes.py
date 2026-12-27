# backend/app/api/v1/quotas_enquetes.py
"""Quotas d'une enquête et objectifs de ses membres."""

from typing import List

from fastapi import APIRouter, Depends, Path
from sqlalchemy.orm import Session

from app.api.deps_enquetes import ID_MAX, exiger_droit, get_membre
from app.core.database import get_db
from app.models.enquetes import Droit, Membre
from app.schemas.quotas_enquetes import (
    ObjectifIn, QuotaIn, QuotaOut, QuotaUpdate, VariableDeQuota,
)
from app.services import quotas_enquetes as quotas

router = APIRouter()

responsable_des_quotas = exiger_droit(Droit.gerer_quotas)


@router.get("/{enquete_id}/quotas", response_model=List[QuotaOut])
def lister_quotas(membre: Membre = Depends(get_membre), db: Session = Depends(get_db)):
    return quotas.lister(db, membre)


@router.get("/{enquete_id}/quotas/variables", response_model=List[VariableDeQuota])
def lister_variables_de_quota(
    membre: Membre = Depends(responsable_des_quotas), db: Session = Depends(get_db)
):
    """Sans gerer_regles : seulement ce qu'il faut pour écrire une condition."""
    return quotas.variables_de_quota(db, membre.enquete_id)


@router.post("/{enquete_id}/quotas", response_model=QuotaOut, status_code=201)
def creer_quota(
    donnees: QuotaIn,
    membre: Membre = Depends(responsable_des_quotas),
    db: Session = Depends(get_db),
):
    quota_id = quotas.creer(db, membre, donnees.description, donnees.definition).id
    db.commit()
    return quotas.lister(db, membre, quota_id)[0]


@router.patch("/{enquete_id}/quotas/{quota_id}", response_model=QuotaOut)
def modifier_quota(
    donnees: QuotaUpdate,
    quota_id: int = Path(..., le=ID_MAX),
    membre: Membre = Depends(responsable_des_quotas),
    db: Session = Depends(get_db),
):
    quotas.modifier(db, membre, quota_id, donnees.model_dump(exclude_unset=True))
    db.commit()
    return quotas.lister(db, membre, quota_id)[0]


@router.put("/{enquete_id}/quotas/{quota_id}/objectifs/{membre_id}", response_model=QuotaOut)
def fixer_objectif(
    donnees: ObjectifIn,
    quota_id: int = Path(..., le=ID_MAX),
    membre_id: int = Path(..., le=ID_MAX),
    membre: Membre = Depends(responsable_des_quotas),
    db: Session = Depends(get_db),
):
    quotas.fixer_objectif(db, membre, quota_id, membre_id, donnees.cible)
    db.commit()
    return quotas.lister(db, membre, quota_id)[0]


@router.delete("/{enquete_id}/quotas/{quota_id}/objectifs/{membre_id}", status_code=204)
def supprimer_objectif(
    quota_id: int = Path(..., le=ID_MAX),
    membre_id: int = Path(..., le=ID_MAX),
    membre: Membre = Depends(responsable_des_quotas),
    db: Session = Depends(get_db),
):
    quotas.supprimer_objectif(db, membre, quota_id, membre_id)
    db.commit()
