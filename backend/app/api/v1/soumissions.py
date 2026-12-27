# backend/app/api/v1/soumissions.py
"""Soumissions d'une enquête : listes, nombres et décisions."""

from typing import Optional

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.api.deps_enquetes import ID_MAX, exiger_droit, get_membre
from app.core.database import get_db
from app.models.donnees import Soumission, StatutSoumission, Validite
from app.models.enquetes import Droit, Membre
from app.schemas.soumissions import (
    DecisionIn, DecisionOut, Nombres, PageSoumissions, SoumissionBase, SoumissionDetail,
    SoumissionOut,
)
from app.services import evaluations

router = APIRouter()

PAGE = Query(1, ge=1, le=1_000_000)
TAILLE = Query(50, ge=1, le=200)


def _sortie(soumission: Soumission, membre: Membre) -> SoumissionOut:
    """La raison d'une validité n'est montrée qu'avec voir_details_controles."""
    detail = evaluations.a_le_droit(membre, Droit.voir_details_controles)
    return SoumissionOut(
        **SoumissionBase.model_validate(soumission).model_dump(),
        controles=soumission.controles if detail else None,
        version=evaluations.version(soumission),
    )


def _page(membre: Membre, page: int, taille: int, resultat) -> PageSoumissions:
    total, elements = resultat
    return PageSoumissions(
        total=total, page=page, taille=taille, elements=[_sortie(s, membre) for s in elements]
    )


def _detail(db: Session, soumission: Soumission, membre: Membre) -> SoumissionDetail:
    detail = evaluations.a_le_droit(membre, Droit.voir_details_controles)
    return SoumissionDetail(
        **_sortie(soumission, membre).model_dump(),
        decisions=[
            DecisionOut(
                id=d.id, membre_id=d.membre_id, username=d.membre.user.username,
                decision=d.decision, decide_le=d.decide_le,
                motif=d.motif if detail else None,
                problemes=d.problemes if detail else None,
            )
            for d in evaluations.decisions(db, soumission.id)
        ],
    )


@router.get("/{enquete_id}/soumissions", response_model=PageSoumissions)
def lister_soumissions(
    page: int = PAGE,
    taille: int = TAILLE,
    statut: Optional[StatutSoumission] = None,
    validite: Optional[Validite] = None,
    inclure_supprimees: bool = False,
    membre: Membre = Depends(get_membre),
    db: Session = Depends(get_db),
):
    resultat = evaluations.lister(db, membre, page, taille, statut, validite, inclure_supprimees)
    return _page(membre, page, taille, resultat)


@router.get("/{enquete_id}/soumissions/a-evaluer", response_model=PageSoumissions)
def lister_a_evaluer(
    page: int = PAGE,
    taille: int = TAILLE,
    membre: Membre = Depends(exiger_droit(Droit.evaluer_soumissions)),
    db: Session = Depends(get_db),
):
    return _page(membre, page, taille, evaluations.a_evaluer(db, membre, page, taille))


@router.get("/{enquete_id}/soumissions/nombres", response_model=Nombres)
def compter(membre: Membre = Depends(get_membre), db: Session = Depends(get_db)):
    return evaluations.nombres(db, membre)


@router.get("/{enquete_id}/soumissions/{soumission_id}", response_model=SoumissionDetail)
def lire_soumission(
    soumission_id: int = Path(..., le=ID_MAX),
    membre: Membre = Depends(get_membre),
    db: Session = Depends(get_db),
):
    return _detail(db, evaluations.lire(db, membre, soumission_id), membre)


@router.post(
    "/{enquete_id}/soumissions/{soumission_id}/decisions",
    response_model=SoumissionDetail, status_code=201,
)
def decider(
    donnees: DecisionIn,
    soumission_id: int = Path(..., le=ID_MAX),
    membre: Membre = Depends(get_membre),
    db: Session = Depends(get_db),
):
    soumission = evaluations.decider(
        db, membre, soumission_id, donnees.decision, donnees.version, donnees.motif or None
    )
    db.commit()
    return _detail(db, soumission, membre)
