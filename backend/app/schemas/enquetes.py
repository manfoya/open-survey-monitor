# backend/app/schemas/enquetes.py

from datetime import datetime
from typing import Annotated, Any, Literal, Optional
from zoneinfo import available_timezones

from pydantic import (
    AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints,
    field_validator,
)

from app.core.security import verifier_mot_de_passe
from app.models.donnees import EtatSynchro, Fonction, OrigineSynchro, StatutSoumission
from app.models.enquetes import FUSEAU_PAR_DEFAUT, Droit, StatutEnquete, TypeSource
from app.services.textes import nouvel_identifiant, texte_libre

Texte = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
# Un nom ou un titre saisi par une personne.
TexteLibre = Annotated[str, BeforeValidator(texte_libre)]
NouvelIdentifiant = Annotated[str, AfterValidator(nouvel_identifiant)]


def _fuseau_connu(valeur):
    if valeur is not None and valeur not in available_timezones():
        raise ValueError("Fuseau horaire inconnu.")
    return valeur


def _code_vide_est_absent(valeur):
    return (valeur.strip() or None) if valeur is not None else None


Identifiant = Annotated[int, Field(ge=1, le=2**31 - 1)]


class AjoutIn(BaseModel):
    """L'admin place un compte dans une enquête."""

    enquete_id: Identifiant
    niveau_id: Identifiant
    chef_id: Identifiant
    code_agent: Optional[str] = None

    _code = field_validator("code_agent")(_code_vide_est_absent)


class CompteCreate(BaseModel):
    username: NouvelIdentifiant
    password: str
    est_admin: bool = False
    ajout: Optional[AjoutIn] = None

    _password = field_validator("password")(verifier_mot_de_passe)


class CompteUpdate(BaseModel):
    est_actif: Optional[bool] = None
    password: Optional[str] = None

    @field_validator("password")
    def _password(cls, valeur):
        return valeur if valeur is None else verifier_mot_de_passe(valeur)


class MotDePasseIn(BaseModel):
    """La personne change son propre mot de passe."""

    actuel: str = Field(max_length=1000)
    nouveau: str
    appareil: str = Field("", max_length=200)

    _nouveau = field_validator("nouveau")(verifier_mot_de_passe)


class CompteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    est_admin: bool
    est_actif: bool


class CompteAdminOut(CompteOut):
    # Les noms des enquêtes dont le compte est membre, rien de leur contenu.
    enquetes: list[str] = []
    # Faux dès que le compte a servi.
    supprimable: bool = False


class EnqueteCreate(BaseModel):
    nom: TexteLibre
    type_source: TypeSource
    fuseau_horaire: str = FUSEAU_PAR_DEFAUT

    _fuseau = field_validator("fuseau_horaire")(_fuseau_connu)


class EnqueteUpdate(BaseModel):
    nom: Optional[TexteLibre] = None
    fuseau_horaire: Optional[str] = None
    statut: Optional[StatutEnquete] = None

    _fuseau = field_validator("fuseau_horaire")(_fuseau_connu)


class SuppressionEnqueteOut(BaseModel):
    """Ce qui disparaîtrait : des nombres seulement."""

    fiches: int
    membres: int


class SuppressionEnqueteIn(BaseModel):
    nom: str


class EnqueteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nom: str
    statut: StatutEnquete
    fuseau_horaire: str
    type_source: TypeSource
    synchro_intervalle_minutes: Optional[int]


class AvisSynchroOut(BaseModel):
    echec: bool = False
    retard: Optional[Literal["aucune", "retard"]] = None


class EnqueteAdminOut(EnqueteOut):
    responsable: Optional[CompteOut] = None
    avis_synchro: AvisSynchroOut = AvisSynchroOut()


class NiveauCreate(BaseModel):
    nom: TexteLibre
    droits: list[Droit] = []
    multi_enquetes: bool = False
    position: Optional[int] = None


class NiveauUpdate(BaseModel):
    nom: Optional[TexteLibre] = None
    droits: Optional[list[Droit]] = None
    multi_enquetes: Optional[bool] = None


class NiveauOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    position: int
    nom: str
    droits: list[Droit]
    multi_enquetes: bool


class MembreAdminOut(BaseModel):
    """Ce que l'admin voit d'un membre pour choisir un chef : rien sur ses fiches."""

    membre_id: int
    username: str
    niveau_id: int


class ResponsableIn(BaseModel):
    username: Texte


class MoiOut(BaseModel):
    membre_id: int
    niveau: NiveauOut
    chef_id: Optional[int]
    code_agent: Optional[str]


class MembreCreate(BaseModel):
    username: Texte
    niveau_id: int
    chef_id: Optional[int] = None
    code_agent: Optional[str] = None
    # Responsable principal : changer un code qui a déjà des soumissions.
    confirmer: bool = False

    _code = field_validator("code_agent")(_code_vide_est_absent)


class MembreUpdate(BaseModel):
    niveau_id: Optional[int] = None
    chef_id: Optional[int] = None
    code_agent: Optional[str] = None
    # Responsable principal : changer un code qui a déjà des soumissions.
    confirmer: bool = False

    _code = field_validator("code_agent")(_code_vide_est_absent)


class MembreOut(BaseModel):
    id: int
    user_id: int
    username: str
    est_actif: bool
    niveau_id: int
    chef_id: Optional[int]
    code_agent: Optional[str]
    soumissions_concernees: Optional[int] = None


class SourceIn(BaseModel):
    config: dict[str, Any]
    # Absent : le secret enregistré est conservé.
    secret: Optional[dict[str, str]] = None


class SourceOut(BaseModel):
    type_source: TypeSource
    config: Optional[dict[str, Any]]
    secret_defini: bool


class TestSourceOut(BaseModel):
    ok: bool
    message: Optional[str] = None


class ImportOut(BaseModel):
    importees: int
    nouvelles: list[str]
    absentes: list[str]


class ModaliteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    valeur: str
    libelle: str


class VariableOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nom_source: str
    libelle: str
    type: str
    fonction: Optional[str]
    format_date: Optional[str]
    valeurs_statut: Optional[dict[str, list[str]]]
    absente_de_la_source: bool
    repetee: bool
    modalites: list[ModaliteOut]


class VariableUpdate(BaseModel):
    libelle: Optional[TexteLibre] = None
    fonction: Optional[Fonction] = None
    format_date: Optional[str] = None
    valeurs_statut: Optional[dict[StatutSoumission, list[Texte]]] = None

    @field_validator("valeurs_statut")
    def _sans_doublon(cls, valeurs):
        if valeurs is None:
            return None
        toutes = [v for liste in valeurs.values() for v in liste]
        if len(toutes) != len(set(toutes)):
            raise ValueError("Une valeur ne peut désigner qu'un seul statut.")
        return {statut.value: liste for statut, liste in valeurs.items()}


class VariablesImportantes(BaseModel):
    # Identifiants des variables, dans l'ordre d'affichage. Vide : aucune.
    variables: list[Annotated[int, Field(ge=1, le=2**31 - 1)]]


class ValeurRecue(BaseModel):
    valeur: str
    fiches: int


class CodeRecu(ValeurRecue):
    # Vrai si aucun membre ne détient ce code.
    libre: bool


class ValeursRecues(BaseModel):
    # Celle qui porte la fonction, ou rien.
    variable: Optional[str]
    valeurs: list[ValeurRecue]
    # Vrai s'il y en a plus que la liste n'en montre.
    coupee: bool


class CodesRecus(ValeursRecues):
    valeurs: list[CodeRecu]


class SynchroOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    origine: OrigineSynchro
    etat: EtatSynchro
    demandee_le: datetime
    debut: Optional[datetime]
    fin: Optional[datetime]
    lues: int
    ajoutees: int
    modifiees: int
    supprimees: int
    statuts_non_declares: int
    codes_inconnus: int
    dates_illisibles: int
    gps_illisibles: int
    caracteres_nuls: int
    illisibles: int
    fiches_illisibles: list[dict[str, str]]
    erreur: Optional[str]
    suppressions_acceptees: Optional[int]
    suppressions_refusees: Optional[int]


class DemandeSynchro(BaseModel):
    # Accepte au plus ce nombre de suppressions, pour cette synchro seulement.
    suppressions_acceptees: Optional[int] = Field(None, ge=1)


class Planification(BaseModel):
    # None désactive la planification.
    intervalle_minutes: Optional[int] = Field(ge=15, le=525600)


class ZoneDeMembre(BaseModel):
    id: int
    nom: str


class MembreEquipe(BaseModel):
    id: int
    username: str
    est_actif: bool
    niveau_id: int
    chef_id: Optional[int]
    # Vide si le chef n'est pas visible.
    chef: Optional[str]
    code_agent: Optional[str]
    # Celles qui s'appliquent aujourd'hui, héritées d'un chef comprises.
    zones: list[ZoneDeMembre]
    # Ses fiches non supprimées, sans celles de son équipe.
    fiches: int


class Recalcul(BaseModel):
    # Les fiches dont les contrôles sont recalculés par un changement de réglage.
    fiches: int


class ActionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    fait_le: datetime
    acteur: str
    action: str
    compte: Optional[str]
    enquete: Optional[str]
    detail: Optional[str]


class PageHistorique(BaseModel):
    total: int
    page: int
    taille: int
    elements: list[ActionOut]
