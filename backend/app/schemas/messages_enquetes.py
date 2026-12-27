# backend/app/schemas/messages_enquetes.py

from datetime import datetime
from typing import Annotated, Optional

from pydantic import BaseModel, BeforeValidator, Field, StringConstraints, model_validator

from app.models.messages_enquetes import CibleMessage
from app.services.conversion import sans_caracteres_nuls

TITRE_MAX = 200
CONTENU_MAX = 2000

Identifiant = Optional[Annotated[int, Field(ge=1, le=2**31 - 1)]]


class MessageIn(BaseModel):
    cible: CibleMessage
    niveau_id: Identifiant = None
    membre_id: Identifiant = None
    # Texte brut, affiché tel quel.
    titre: Annotated[str, StringConstraints(
        strip_whitespace=True, min_length=1, max_length=TITRE_MAX
    ), BeforeValidator(sans_caracteres_nuls)]
    contenu: Annotated[str, StringConstraints(
        strip_whitespace=True, min_length=1, max_length=CONTENU_MAX
    ), BeforeValidator(sans_caracteres_nuls)]

    @model_validator(mode="after")
    def une_seule_cible(self):
        attendus = (self.cible == CibleMessage.niveau, self.cible == CibleMessage.membre)
        if (self.niveau_id is not None, self.membre_id is not None) != attendus:
            raise ValueError("Préciser niveau_id ou membre_id selon la cible, et lui seul.")
        return self


class MessageOut(BaseModel):
    id: int
    expediteur_id: int
    expediteur: str
    cible: CibleMessage
    cible_id: Optional[int]
    cible_nom: Optional[str]
    titre: str
    contenu: str
    envoye_le: datetime
    envoye_par_moi: bool


class PageMessages(BaseModel):
    total: int
    page: int
    taille: int
    elements: list[MessageOut]
