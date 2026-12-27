# backend/app/schemas/enquetes.py

from typing import Annotated, Optional

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator

Texte = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


def _mot_de_passe_non_vide(valeur):
    if valeur is not None and not valeur.strip():
        raise ValueError("Le mot de passe ne peut pas être vide.")
    return valeur


class CompteCreate(BaseModel):
    username: Texte
    password: str
    est_admin: bool = False

    _password = field_validator("password")(_mot_de_passe_non_vide)


class CompteUpdate(BaseModel):
    est_actif: Optional[bool] = None
    password: Optional[str] = None

    _password = field_validator("password")(_mot_de_passe_non_vide)


class CompteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    est_admin: bool
    est_actif: bool
