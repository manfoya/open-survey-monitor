# backend/app/api/v1/soumissions.py
"""Soumissions d'une enquête : listes, nombres et décisions."""

from typing import Optional

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.api.deps_enquetes import ID_MAX, exiger_droit, get_membre
from app.core.database import get_db
from app.models.controles import TypeRegle
from app.models.donnees import Soumission, StatutSoumission, Validite
from app.models.enquetes import Droit, Membre
from app.schemas.soumissions import (
    ControleOut, DecisionIn, DecisionOut, Nombres, PageSoumissions, ParJour, SoumissionBase,
    SoumissionDetail, SoumissionOut,
)
from app.services import evaluations, fiches

router = APIRouter()

PAGE = Query(1, ge=1, le=1_000_000)
TAILLE = Query(50, ge=1, le=200)


def _sorties(db: Session, soumissions: list, membre: Membre) -> list:
    """
    La raison d'une validité n'est montrée qu'avec voir_details_controles. La première
    d'un doublon n'est désignée qu'à une personne qui a accès à cette soumission.
    """
    detail = evaluations.a_le_droit(membre, Droit.voir_details_controles)
    premieres = {
        c.valeur["soumission_id"]
        for s in soumissions for c in s.controles
        if detail and c.type_regle == TypeRegle.doublon.value and c.valeur
    }
    accessibles = evaluations.accessibles(db, membre, premieres)

    def controle(c):
        sortie = ControleOut.model_validate(c)
        if (
            c.type_regle == TypeRegle.doublon.value and c.valeur
            and c.valeur["soumission_id"] not in accessibles
        ):
            sortie.valeur = None
        return sortie

    return [
        SoumissionOut(
            **SoumissionBase.model_validate(s).model_dump(),
            controles=[controle(c) for c in s.controles] if detail else None,
            version=evaluations.version(s),
        )
        for s in soumissions
    ]


def _page(db: Session, membre: Membre, page: int, taille: int, resultat) -> PageSoumissions:
    total, elements = resultat
    return PageSoumissions(
        total=total, page=page, taille=taille, elements=_sorties(db, elements, membre)
    )


def _detail(db: Session, soumission: Soumission, membre: Membre) -> SoumissionDetail:
    detail = evaluations.a_le_droit(membre, Droit.voir_details_controles)
    importantes, fiche = fiches.composer(db, soumission)
    return SoumissionDetail(
        **_sorties(db, [soumission], membre)[0].model_dump(),
        importantes=importantes,
        fiche=fiche,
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
    return _page(db, membre, page, taille, resultat)


@router.get("/{enquete_id}/soumissions/a-evaluer", response_model=PageSoumissions)
def lister_a_evaluer(
    page: int = PAGE,
    taille: int = TAILLE,
    membre: Membre = Depends(exiger_droit(Droit.evaluer_soumissions)),
    db: Session = Depends(get_db),
):
    return _page(db, membre, page, taille, evaluations.a_evaluer(db, membre, page, taille))


@router.get("/{enquete_id}/soumissions/nombres", response_model=Nombres)
def compter(membre: Membre = Depends(get_membre), db: Session = Depends(get_db)):
    return evaluations.nombres(db, membre)


@router.get("/{enquete_id}/soumissions/par-jour", response_model=ParJour)
def compter_par_jour(membre: Membre = Depends(get_membre), db: Session = Depends(get_db)):
    return evaluations.par_jour(db, membre)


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
