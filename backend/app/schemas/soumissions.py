# backend/app/schemas/soumissions.py

from datetime import date, datetime
from typing import Annotated, Any, Optional

from pydantic import BaseModel, BeforeValidator, ConfigDict, StringConstraints

from app.models.controles import Decision, Resultat
from app.models.donnees import StatutSoumission, Validite
from app.services.textes import texte_facultatif


class ControleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    type_regle: str
    resultat: Resultat
    valeur: Optional[dict[str, Any]]


class SoumissionBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    id_source: str
    membre_id: Optional[int]
    code_agent: Optional[str]
    statut: Optional[StatutSoumission]
    validite: Optional[Validite]
    reponses_changees_depuis_rejet: bool
    debut: Optional[datetime]
    fin: Optional[datetime]
    date_entretien: Optional[date]
    latitude: Optional[float]
    longitude: Optional[float]
    supprimee_le: Optional[datetime]


class ZoneDuJour(BaseModel):
    id: int
    nom: str


class Probleme(BaseModel):
    titre: str
    detail: str


class Position(BaseModel):
    texte: str
    # La fiche peut être montrée sur la carte.
    sur_la_carte: bool


class SoumissionOut(SoumissionBase):
    # Vide pour une fiche sans membre.
    agent: Optional[str]
    # Celles qui s'appliquaient à l'agent le jour de la fiche.
    zones: list[ZoneDuJour]
    # Vide sans le droit voir_details_controles.
    controles: Optional[list[ControleOut]] = None
    # Les mêmes, en français. Vide sans ce droit.
    problemes: Optional[list[Probleme]] = None
    # À renvoyer avec une décision.
    version: str


class DecisionOut(BaseModel):
    id: int
    membre_id: int
    username: str
    decision: Decision
    decide_le: datetime
    # Vides sans le droit voir_details_controles.
    motif: Optional[str] = None
    problemes: Optional[list[list[str]]] = None
    libelles: Optional[list[str]] = None


class ReponseLisible(BaseModel):
    nom: str
    libelle: str
    type: str
    repetee: bool
    # La source ne décrit plus cette variable.
    disparue: bool
    # Telle que reçue ; vide si la question est sans réponse.
    valeur: Any
    # Même forme que la valeur (liste, liste de listes), vide où aucun libellé n'existe.
    modalite: Any


class DecisionPermise(BaseModel):
    decision: Decision
    motif_obligatoire: bool


class SoumissionDetail(SoumissionOut):
    reponses: dict[str, Any]
    # Distance à la zone du jour. Vide sans voir_details_controles.
    position: Optional[Position] = None
    decisions: list[DecisionOut]
    # Une aide à l'affichage : l'enregistrement revérifie tout.
    actions: list[DecisionPermise]
    # Les variables choisies, dans l'ordre choisi.
    importantes: list[ReponseLisible]
    # Les questions répondues, dans l'ordre du questionnaire.
    fiche: list[ReponseLisible]


class PageSoumissions(BaseModel):
    total: int
    page: int
    taille: int
    elements: list[SoumissionOut]


class Nombres(BaseModel):
    valides: int
    invalides: int
    a_evaluer: int
    partielles: int
    refus: int
    statuts_vides: int


class NombresParValidite(BaseModel):
    valides: int
    invalides: int
    a_evaluer: int


class NombresDuJour(NombresParValidite):
    jour: date


class ParJour(BaseModel):
    jours: list[NombresDuJour]
    sans_date: NombresParValidite


class Comptes(BaseModel):
    total: int
    a_evaluer: int


class ComptesDuJour(Comptes):
    jour: date


class Bilan(Comptes):
    jours: list[ComptesDuJour]


class BilanMembre(Bilan):
    membre_id: int
    agent: str
    retire: bool


class AgentsParJour(Bilan):
    du: date
    au: date
    membres: list[BilanMembre]
    # Niveau 1 seulement.
    sans_membre: Optional[Bilan]
    sans_date: Comptes


class AgentFiltrable(BaseModel):
    membre_id: int
    agent: str
    retire: bool
    # Des personnes sont placées sous lui : « avec son équipe » a un sens.
    a_une_equipe: bool


class FicheSurCarte(BaseModel):
    id: int
    etat: str
    membre_id: Optional[int]
    agent: Optional[str]


class Point(FicheSurCarte):
    latitude: float
    longitude: float


class Points(BaseModel):
    points: list[Point]
    # Vrai s'il y en a plus que la liste n'en montre.
    coupe: bool
    sans_position: list[FicheSurCarte]
    sans_position_coupe: bool


class ExportOut(BaseModel):
    id: int
    membre_id: int
    username: str
    fait_le: datetime
    # Seulement les filtres utilisés.
    filtres: dict[str, Any]
    # Les mêmes, en français.
    filtres_texte: str
    fiches: int


class PageExports(BaseModel):
    total: int
    page: int
    taille: int
    elements: list[ExportOut]


class DecisionIn(BaseModel):
    decision: Decision
    # Celle de la soumission telle qu'elle a été lue.
    version: str
    motif: Optional[Annotated[
        str, StringConstraints(max_length=2000), BeforeValidator(texte_facultatif)
    ]] = None
