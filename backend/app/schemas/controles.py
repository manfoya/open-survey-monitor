# backend/app/schemas/controles.py

from datetime import date
from typing import Annotated, Any, Optional

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.models.controles import TypeRegle
from app.schemas.enquetes import TexteLibre

Heure = Annotated[str, StringConstraints(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")]
JourSemaine = Annotated[int, Field(ge=1, le=7)]  # 1 = lundi


class Parametres(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DureeMinimale(Parametres):
    minutes: int = Field(ge=1, le=1440)


class HeuresTravail(Parametres):
    debut: Heure
    fin: Heure

    @model_validator(mode="after")
    def _ordre(self):
        if self.debut >= self.fin:
            raise ValueError("La plage ne peut pas passer minuit.")
        return self


class JoursInterdits(Parametres):
    jours_semaine: list[JourSemaine] = []
    dates: list[date] = []

    @model_validator(mode="after")
    def _au_moins_un(self):
        if not self.jours_semaine and not self.dates:
            raise ValueError("Indiquez au moins un jour.")
        return self


class Gps(Parametres):
    pass


class MaxParJour(Parametres):
    maximum: int = Field(ge=1, le=100_000)


class Doublon(Parametres):
    # Noms des variables à ne pas comparer (identifiant ou heure technique).
    variables_ignorees: list[str] = []


PARAMETRES = {
    TypeRegle.duree_minimale: DureeMinimale,
    TypeRegle.heures_travail: HeuresTravail,
    TypeRegle.jours_interdits: JoursInterdits,
    TypeRegle.gps: Gps,
    TypeRegle.max_par_jour: MaxParJour,
    TypeRegle.doublon: Doublon,
}


class RegleIn(BaseModel):
    active: bool
    # Absents : les paramètres enregistrés sont conservés.
    parametres: Optional[dict[str, Any]] = None


class RegleOut(BaseModel):
    type: TypeRegle
    active: bool
    parametres: dict[str, Any]


Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]
Rayon = Annotated[int, Field(ge=1, le=1_000_000)]


class ZoneIn(BaseModel):
    nom: TexteLibre
    latitude: Latitude
    longitude: Longitude
    rayon_metres: Rayon


class ZoneUpdate(BaseModel):
    nom: Optional[TexteLibre] = None
    latitude: Optional[Latitude] = None
    longitude: Optional[Longitude] = None
    rayon_metres: Optional[Rayon] = None


class ZoneOut(ZoneIn):
    model_config = ConfigDict(from_attributes=True)

    id: int
    # Un nom enregistré avant la règle se lit tel quel.
    nom: str


class ZoneListeOut(ZoneOut):
    # Aucune affectation à une personne qui n'est pas placée sous soi.
    modifiable: bool
    # Une zone qui a des affectations ne se supprime pas.
    utilisee: bool


class AffectationIn(BaseModel):
    zone_id: int
    membre_id: int
    date_debut: Optional[date] = None
    date_fin: Optional[date] = None


class AffectationUpdate(BaseModel):
    date_debut: Optional[date] = None
    date_fin: Optional[date] = None
    # False : annulée pour toutes les dates.
    est_active: Optional[bool] = None


class AffectationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    zone_id: int
    membre_id: int
    date_debut: Optional[date]
    date_fin: Optional[date]
    est_active: bool
