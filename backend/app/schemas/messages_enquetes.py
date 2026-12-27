# backend/app/schemas/messages_enquetes.py

from datetime import datetime
from typing import Annotated, Optional

from pydantic import BaseModel, BeforeValidator, Field, StringConstraints, model_validator

from app.models.messages_enquetes import CibleMessage
from app.services.textes import texte_libre

TITRE_MAX = 200
CONTENU_MAX = 2000

Identifiant = Optional[Annotated[int, Field(ge=1, le=2**31 - 1)]]


class MessageIn(BaseModel):
    cible: CibleMessage
    niveau_id: Identifiant = None
    membre_id: Identifiant = None
    # Texte brut, affiché tel quel.
    titre: Annotated[
        str, StringConstraints(max_length=TITRE_MAX), BeforeValidator(texte_libre)
    ]
    contenu: Annotated[
        str, StringConstraints(max_length=CONTENU_MAX), BeforeValidator(texte_libre)
    ]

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
