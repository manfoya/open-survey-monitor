# backend/app/api/v1/controles.py
"""Règles de contrôle, zones et affectations d'une enquête."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.api.deps_enquetes import exiger_droit
from app.core.database import get_db
from app.models.controles import Regle, TypeRegle
from app.models.enquetes import Droit, Membre
from app.schemas.controles import (
    PARAMETRES, AffectationIn, AffectationOut, AffectationUpdate, RegleIn, RegleOut,
    ZoneIn, ZoneListeOut, ZoneOut, ZoneUpdate,
)
from app.services import zones as zones_enquete
from app.services.controles import recalculer
from app.services.enquetes import verifier_modifiable
from app.services.variables import lister_variables

router = APIRouter()

responsable_des_regles = exiger_droit(Droit.gerer_regles)
responsable_des_zones = exiger_droit(Droit.gerer_zones)


@router.get("/{enquete_id}/regles", response_model=List[RegleOut])
def lister_regles(
    membre: Membre = Depends(responsable_des_regles), db: Session = Depends(get_db)
):
    """Tous les types de règle ; ceux jamais réglés sont inactifs."""
    regles = {r.type: r for r in db.query(Regle).filter_by(enquete_id=membre.enquete_id)}
    return [
        RegleOut(type=type_regle, active=False, parametres={})
        if type_regle.value not in regles else
        RegleOut(
            type=type_regle, active=regles[type_regle.value].active,
            parametres=regles[type_regle.value].parametres,
        )
        for type_regle in TypeRegle
    ]


def _verifier_variables(db: Session, enquete_id: int, noms: list):
    connues = {v.nom_source for v in lister_variables(db, enquete_id)}
    inconnues = sorted(set(noms) - connues)
    if inconnues:
        raise HTTPException(status_code=422, detail=f"Variables inconnues : {', '.join(inconnues)}.")


@router.put("/{enquete_id}/regles/{type_regle}", response_model=RegleOut)
def regler(
    type_regle: TypeRegle,
    donnees: RegleIn,
    membre: Membre = Depends(responsable_des_regles),
    db: Session = Depends(get_db),
):
    verifier_modifiable(membre.enquete)
    regle = db.query(Regle).filter_by(
        enquete_id=membre.enquete_id, type=type_regle.value
    ).first()
    if not regle:
        regle = Regle(enquete_id=membre.enquete_id, type=type_regle.value, parametres={})
        db.add(regle)
    parametres = regle.parametres if donnees.parametres is None else donnees.parametres
    # Une règle jamais réglée peut rester inactive sans paramètres.
    if donnees.active or donnees.parametres is not None:
        try:
            parametres = PARAMETRES[type_regle].model_validate(parametres).model_dump(mode="json")
        except ValidationError:
            raise HTTPException(status_code=422, detail="Paramètres invalides pour cette règle.")
    if donnees.parametres is not None and type_regle == TypeRegle.doublon:
        _verifier_variables(db, membre.enquete_id, parametres["variables_ignorees"])
    regle.active = donnees.active
    regle.parametres = parametres
    recalculer(db, membre.enquete_id)
    db.commit()
    return RegleOut(type=type_regle, active=regle.active, parametres=regle.parametres)


@router.get("/{enquete_id}/zones", response_model=List[ZoneListeOut])
def lister_zones(
    membre: Membre = Depends(responsable_des_zones), db: Session = Depends(get_db)
):
    return zones_enquete.decrire_zones(db, membre)


@router.post("/{enquete_id}/zones", response_model=ZoneOut, status_code=201)
def creer_zone(
    donnees: ZoneIn,
    membre: Membre = Depends(responsable_des_zones),
    db: Session = Depends(get_db),
):
    zone = zones_enquete.creer_zone(db, membre, donnees.model_dump())
    db.commit()
    return zone


@router.patch("/{enquete_id}/zones/{zone_id}", response_model=ZoneOut)
def modifier_zone(
    zone_id: int,
    donnees: ZoneUpdate,
    membre: Membre = Depends(responsable_des_zones),
    db: Session = Depends(get_db),
):
    zone = zones_enquete.modifier_zone(db, membre, zone_id, donnees.model_dump(exclude_unset=True))
    db.commit()
    return zone


@router.delete("/{enquete_id}/zones/{zone_id}", status_code=204)
def supprimer_zone(
    zone_id: int,
    membre: Membre = Depends(responsable_des_zones),
    db: Session = Depends(get_db),
):
    zones_enquete.supprimer_zone(db, membre, zone_id)
    db.commit()


@router.get("/{enquete_id}/affectations", response_model=List[AffectationOut])
def lister_affectations(
    membre: Membre = Depends(responsable_des_zones), db: Session = Depends(get_db)
):
    return zones_enquete.lister_affectations(db, membre)


@router.post("/{enquete_id}/affectations", response_model=AffectationOut, status_code=201)
def affecter(
    donnees: AffectationIn,
    membre: Membre = Depends(responsable_des_zones),
    db: Session = Depends(get_db),
):
    affectation = zones_enquete.affecter(db, membre, donnees.model_dump())
    db.commit()
    return affectation


@router.patch("/{enquete_id}/affectations/{affectation_id}", response_model=AffectationOut)
def modifier_affectation(
    affectation_id: int,
    donnees: AffectationUpdate,
    membre: Membre = Depends(responsable_des_zones),
    db: Session = Depends(get_db),
):
    affectation = zones_enquete.modifier_affectation(
        db, membre, affectation_id, donnees.model_dump(exclude_unset=True)
    )
    db.commit()
    return affectation
