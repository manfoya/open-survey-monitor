# backend/app/api/v1/soumissions.py
"""Soumissions d'une enquête : listes, nombres et décisions."""

import shutil
from datetime import date
from typing import List, Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.api.deps_enquetes import ID_MAX, exiger_droit, exiger_responsable, get_membre
from app.core.database import get_db
from app.models.controles import TypeRegle
from app.models.donnees import Soumission, StatutSoumission, Validite
from app.models.enquetes import Droit, Membre
from app.schemas.controles import ZoneOut
from app.schemas.soumissions import (
    AgentFiltrable, AgentsParJour, ControleOut, DecisionIn, DecisionOut, Nombres, PageSoumissions, ParJour, Points, SoumissionBase,
    SoumissionDetail, SoumissionOut, ZoneDuJour, ExportOut, PageExports,
)
from app.services import evaluations, export, fiches, problemes, tableaux
from app.services.controles import Zonage
from app.services.evaluations import EtatFiche, Filtres

router = APIRouter()

PAGE = Query(1, ge=1, le=1_000_000)
TAILLE = Query(50, ge=1, le=200)


def filtres(
    membre_id: Optional[int] = Query(None, ge=1, le=ID_MAX),
    avec_equipe: bool = False,
    du: Optional[date] = None,
    au: Optional[date] = None,
    sans_membre: bool = False,
) -> Filtres:
    return Filtres(membre_id, avec_equipe, du, au, sans_membre)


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

    noms = evaluations.noms_des_membres(db, {s.membre_id for s in soumissions})
    zonage = Zonage(db, membre.enquete_id)
    fuseau = ZoneInfo(membre.enquete.fuseau_horaire)
    descripteur = problemes.Descripteur(db, membre, zonage)

    def decrire(s):
        decrits = (descripteur.decrire(c, s, accessibles) for c in s.controles)
        return [p for p in decrits if p]

    return [
        SoumissionOut(
            **SoumissionBase.model_validate(s).model_dump(),
            agent=noms.get(s.membre_id),
            zones=[
                ZoneDuJour(id=z.id, nom=z.nom)
                for z in evaluations.zones_du_jour(zonage, s, fuseau)
            ],
            controles=[controle(c) for c in s.controles] if detail else None,
            problemes=decrire(s) if detail else None,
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
        reponses=soumission.reponses,
        importantes=importantes,
        fiche=fiche,
        actions=evaluations.decisions_permises(db, membre, soumission),
        position=problemes.Descripteur(db, membre).position(soumission) if detail else None,
        decisions=[
            DecisionOut(
                id=d.id, membre_id=d.membre_id, username=d.membre.user.username,
                decision=d.decision, decide_le=d.decide_le,
                motif=d.motif if detail else None,
                problemes=d.problemes if detail else None,
                libelles=problemes.libelles(d.problemes) if detail else None,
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
    etat: Optional[EtatFiche] = None,
    recentes: bool = False,
    choix: Filtres = Depends(filtres),
    membre: Membre = Depends(get_membre),
    db: Session = Depends(get_db),
):
    resultat = evaluations.lister(
        db, membre, page, taille, statut, validite, inclure_supprimees, choix, etat, recentes
    )
    return _page(db, membre, page, taille, resultat)


@router.get("/{enquete_id}/soumissions/agents", response_model=List[AgentFiltrable])
def lister_agents(membre: Membre = Depends(get_membre), db: Session = Depends(get_db)):
    return tableaux.agents(db, membre)


@router.get("/{enquete_id}/soumissions/a-evaluer", response_model=PageSoumissions)
def lister_a_evaluer(
    page: int = PAGE,
    taille: int = TAILLE,
    choix: Filtres = Depends(filtres),
    membre: Membre = Depends(exiger_droit(Droit.evaluer_soumissions)),
    db: Session = Depends(get_db),
):
    resultat = evaluations.a_evaluer(db, membre, page, taille, choix)
    return _page(db, membre, page, taille, resultat)


@router.get("/{enquete_id}/soumissions/nombres", response_model=Nombres)
def compter(
    choix: Filtres = Depends(filtres),
    membre: Membre = Depends(get_membre),
    db: Session = Depends(get_db),
):
    return evaluations.nombres(db, membre, choix)


@router.get("/{enquete_id}/soumissions/par-jour", response_model=ParJour)
def compter_par_jour(membre: Membre = Depends(get_membre), db: Session = Depends(get_db)):
    return evaluations.par_jour(db, membre)


@router.get("/{enquete_id}/soumissions/agents-par-jour", response_model=AgentsParJour)
def compter_par_agent(
    du: date,
    au: date,
    membre: Membre = Depends(get_membre),
    db: Session = Depends(get_db),
):
    return tableaux.agents_par_jour(db, membre, du, au)


@router.get("/{enquete_id}/soumissions/points", response_model=Points)
def lire_points(
    etat: Optional[EtatFiche] = None,
    choix: Filtres = Depends(filtres),
    membre: Membre = Depends(get_membre),
    db: Session = Depends(get_db),
):
    return tableaux.points(db, membre, choix, etat)


@router.get("/{enquete_id}/zones-carte", response_model=List[ZoneOut])
def lire_zones_carte(
    du: Optional[date] = None,
    au: Optional[date] = None,
    membre: Membre = Depends(get_membre),
    db: Session = Depends(get_db),
):
    """Sans gerer_zones : seulement les zones du périmètre de la personne."""
    return tableaux.zones_carte(db, membre, du, au)


@router.get(
    "/{enquete_id}/soumissions/export.xlsx",
    response_class=export.FichierEphemere,
    # Sans lui, FastAPI le cherche dans la classe de réponse et /openapi.json échoue.
    status_code=200,
)
def exporter_fiches(
    etat: Optional[EtatFiche] = None,
    choix: Filtres = Depends(filtres),
    membre: Membre = Depends(exiger_droit(Droit.exporter_fiches)),
    db: Session = Depends(get_db),
):
    # Une même vue de la base pour tout le fichier, même si une synchro passe pendant ce temps.
    db.commit()
    db.connection(execution_options={"isolation_level": "REPEATABLE READ"})
    dossier, chemin, nombre = export.exporter(db, membre, choix, etat)
    nom = f"enquete-{membre.enquete_id}-fiches.xlsx"
    # Pas de fichier sans trace.
    try:
        export.tracer(db, membre, choix, etat, nombre)
        db.commit()
    except BaseException:
        shutil.rmtree(dossier, ignore_errors=True)
        raise
    return export.FichierEphemere(dossier, chemin, nom)


@router.get("/{enquete_id}/exports", response_model=PageExports)
def lister_exports(
    page: int = PAGE,
    taille: int = TAILLE,
    membre: Membre = Depends(exiger_responsable),
    db: Session = Depends(get_db),
):
    total, elements = export.lister_traces(db, membre.enquete_id, page, taille)
    noms = evaluations.noms_des_membres(
        db, {e.filtres["membre_id"] for e in elements if "membre_id" in e.filtres}
    )
    return PageExports(
        total=total, page=page, taille=taille,
        elements=[
            ExportOut(
                id=e.id, membre_id=e.membre_id, username=e.membre.user.username,
                fait_le=e.fait_le, filtres=e.filtres, fiches=e.fiches,
                filtres_texte=export.decrire_filtres(e.filtres, noms),
            )
            for e in elements
        ],
    )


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
