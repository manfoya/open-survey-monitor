# backend/app/schemas/quotas_enquetes.py

from typing import Any, Optional

from pydantic import BaseModel, Field

from app.schemas.enquetes import ModaliteOut, TexteLibre


class QuotaIn(BaseModel):
    description: TexteLibre
    # Vérifiée par services/conditions.py.
    definition: dict[str, Any]


class QuotaUpdate(BaseModel):
    description: Optional[TexteLibre] = None
    definition: Optional[dict[str, Any]] = None
    est_actif: Optional[bool] = None


class ObjectifIn(BaseModel):
    cible: int = Field(ge=0, le=1_000_000)


class ObjectifOut(BaseModel):
    membre_id: int
    username: str
    retire: bool
    cible: int
    # Soumissions du membre et des personnes placées sous lui.
    realises: int
    a_evaluer: int
    # En pour cent, non plafonné. Vide si la cible est 0.
    taux: Optional[float]


class VariableDeQuota(BaseModel):
    nom_source: str
    libelle: str
    type: str
    operateurs: list[str]
    modalites: list[ModaliteOut]


class QuotaOut(BaseModel):
    id: int
    description: str
    definition: dict[str, Any]
    est_actif: bool
    createur_id: Optional[int]
    signalements: list[str]
    # La condition en français.
    condition: str
    # La personne connectée peut le changer ou le désactiver.
    modifiable: bool
    # Sur les soumissions que le membre connecté peut voir.
    realises: int
    a_evaluer: int
    objectifs: list[ObjectifOut]
