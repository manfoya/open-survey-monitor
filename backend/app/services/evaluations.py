# backend/app/services/evaluations.py
"""Consultation des soumissions selon la hiérarchie, et décisions humaines."""

import enum
import hashlib
import hmac
import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import Date, cast, func, or_
from sqlalchemy.orm import Session, selectinload

from app.core.security import SECRET_KEY
from app.models.controles import Decision, Evaluation
from app.models.donnees import Soumission, StatutSoumission, Validite
from app.models.enquetes import Droit, Membre, StatutEnquete, nom_du_droit
from app.models.users import User
from app.services.controles import (
    Zonage, appliquer_validite, empreinte, evaluable, jour_entretien, problemes, validite_machine,
)
from app.services.enquetes import descendants, verifier_modifiable


def a_le_droit(membre: Membre, droit: Droit) -> bool:
    return membre.niveau.position == 1 or droit.value in membre.niveau.droits


def _places_sous(db: Session, moi: Membre) -> set:
    """Membres placés sous moi, retirés compris."""
    tous = db.query(Membre).filter(Membre.enquete_id == moi.enquete_id).all()
    return descendants(tous, moi.id)


def _visibles(db: Session, moi: Membre):
    """
    Le niveau 1 voit tout, y compris les soumissions sans membre. Les autres voient
    les leurs et celles des personnes placées sous eux.
    """
    requete = db.query(Soumission).filter(Soumission.enquete_id == moi.enquete_id)
    if moi.niveau.position != 1:
        requete = requete.filter(Soumission.membre_id.in_(_places_sous(db, moi) | {moi.id}))
    return requete


class EtatFiche(str, enum.Enum):
    """La validité d'une fiche complète, sinon ce qui l'empêche d'en avoir une."""

    valide = "valide"
    invalide = "invalide"
    a_evaluer = "a_evaluer"
    partiel = "partiel"
    refus = "refus"
    statut_vide = "statut_vide"


def etat_de(statut, validite) -> EtatFiche:
    if validite:
        return EtatFiche(validite.value)
    if statut in (StatutSoumission.partiel, StatutSoumission.refus):
        return EtatFiche(statut.value)
    return EtatFiche.statut_vide


def condition_etat(etat: EtatFiche):
    if etat in (EtatFiche.partiel, EtatFiche.refus):
        return Soumission.statut == StatutSoumission(etat.value)
    if etat == EtatFiche.statut_vide:
        return Soumission.statut.is_(None)
    return Soumission.validite == Validite(etat.value)


@dataclass
class Filtres:
    """Ce qui restreint les fiches affichées, en plus de la visibilité."""

    membre_id: Optional[int] = None
    avec_equipe: bool = False
    du: Optional[date] = None
    au: Optional[date] = None
    # Les fiches sans membre : seul le niveau 1 en voit.
    sans_membre: bool = False


def jour_sql(moi: Membre):
    """Le jour d'une soumission : date d'entretien, sinon jour du début dans le fuseau."""
    return func.coalesce(
        Soumission.date_entretien,
        cast(func.timezone(moi.enquete.fuseau_horaire, Soumission.debut), Date),
    )


def filtrees(db: Session, moi: Membre, filtres: Filtres = None):
    """Les fiches visibles qui passent les filtres."""
    requete = _visibles(db, moi)
    if filtres is None:
        return requete
    if filtres.du and filtres.au and filtres.au < filtres.du:
        raise HTTPException(status_code=400, detail="La fin précède le début.")
    if filtres.membre_id is not None:
        tous = db.query(Membre).filter(Membre.enquete_id == moi.enquete_id).all()
        visibles = (
            {m.id for m in tous} if moi.niveau.position == 1
            else descendants(tous, moi.id) | {moi.id}
        )
        if filtres.membre_id not in visibles:
            raise HTTPException(status_code=404, detail="Membre introuvable")
        choisis = {filtres.membre_id}
        if filtres.avec_equipe:
            choisis |= descendants(tous, filtres.membre_id)
        requete = requete.filter(Soumission.membre_id.in_(choisis))
    if filtres.sans_membre:
        requete = requete.filter(Soumission.membre_id.is_(None))
    if filtres.du:
        requete = requete.filter(jour_sql(moi) >= filtres.du)
    if filtres.au:
        requete = requete.filter(jour_sql(moi) <= filtres.au)
    return requete


def noms_des_membres(db: Session, ids: set) -> dict:
    """{membre_id: identifiant du compte}"""
    ids = ids - {None}
    if not ids:
        return {}
    return dict(
        db.query(Membre.id, User.username).join(User, User.id == Membre.user_id)
        .filter(Membre.id.in_(ids))
    )


def zones_du_jour(zonage: Zonage, soumission: Soumission, fuseau: ZoneInfo) -> list:
    jour = jour_entretien(soumission, fuseau)
    if not soumission.membre_id or not jour:
        return []
    return sorted(zonage.zones(soumission.membre_id, jour), key=lambda z: z.id)


def _paginer(requete, page: int, taille: int, recentes: bool = False):
    total = requete.count()
    elements = (
        requete.options(
            selectinload(Soumission.controles), selectinload(Soumission.evaluations)
        )
        .order_by(Soumission.id.desc() if recentes else Soumission.id).offset((page - 1) * taille).limit(taille).all()
    )
    return total, elements


def lister(
    db: Session, moi: Membre, page: int, taille: int,
    statut=None, validite=None, inclure_supprimees=False, filtres: Filtres = None,
    etat: EtatFiche = None, recentes: bool = False,
):
    requete = filtrees(db, moi, filtres)
    if statut:
        requete = requete.filter(Soumission.statut == statut)
    if validite:
        requete = requete.filter(Soumission.validite == validite)
    if etat:
        requete = requete.filter(condition_etat(etat))
    if not inclure_supprimees:
        requete = requete.filter(Soumission.supprimee_le.is_(None))
    return _paginer(requete, page, taille, recentes)


def a_evaluer(db: Session, moi: Membre, page: int, taille: int, filtres: Filtres = None):
    """Celles que je peux voir, sauf les miennes."""
    requete = filtrees(db, moi, filtres).filter(
        Soumission.validite == Validite.a_evaluer,
        Soumission.supprimee_le.is_(None),
        or_(Soumission.membre_id.is_(None), Soumission.membre_id != moi.id),
    )
    return _paginer(requete, page, taille)


CLES_VALIDITE = {
    Validite.valide: "valides", Validite.invalide: "invalides",
    Validite.a_evaluer: "a_evaluer",
}


def nombres(db: Session, moi: Membre, filtres: Filtres = None) -> dict:
    lignes = (
        filtrees(db, moi, filtres).filter(Soumission.supprimee_le.is_(None))
        .with_entities(Soumission.statut, Soumission.validite, func.count())
        .group_by(Soumission.statut, Soumission.validite).all()
    )
    totaux = dict.fromkeys(
        ["valides", "invalides", "a_evaluer", "partielles", "refus", "statuts_vides"], 0
    )
    for statut, validite, nombre in lignes:
        if statut == StatutSoumission.complet:
            totaux[CLES_VALIDITE[validite]] += nombre
        elif statut == StatutSoumission.partiel:
            totaux["partielles"] += nombre
        elif statut == StatutSoumission.refus:
            totaux["refus"] += nombre
        else:
            totaux["statuts_vides"] += nombre
    return totaux


def par_jour(db: Session, moi: Membre) -> dict:
    """
    Soumissions ayant une validité, par jour d'entretien (sinon jour du début, dans le
    fuseau de l'enquête). Le jour d'une décision ne compte jamais.
    """
    jour = jour_sql(moi).label("jour")
    lignes = (
        _visibles(db, moi)
        .filter(Soumission.validite.isnot(None), Soumission.supprimee_le.is_(None))
        .with_entities(jour, Soumission.validite, func.count())
        .group_by(jour, Soumission.validite).all()
    )
    totaux = defaultdict(lambda: dict.fromkeys(CLES_VALIDITE.values(), 0))
    for date_jour, validite, nombre in lignes:
        totaux[date_jour][CLES_VALIDITE[validite]] += nombre
    sans_date = totaux.pop(None, dict.fromkeys(CLES_VALIDITE.values(), 0))
    return {
        "jours": [{"jour": d, **totaux[d]} for d in sorted(totaux)],
        "sans_date": sans_date,
    }


def accessibles(db: Session, moi: Membre, ids: set) -> set:
    """Parmi ces soumissions, celles que je peux voir."""
    if not ids:
        return set()
    requete = _visibles(db, moi).filter(Soumission.id.in_(ids))
    return {ligne.id for ligne in requete.with_entities(Soumission.id)}


def lire(db: Session, moi: Membre, soumission_id: int) -> Soumission:
    soumission = _visibles(db, moi).filter(Soumission.id == soumission_id).first()
    if not soumission:
        raise HTTPException(status_code=404, detail="Soumission introuvable")
    return soumission


def decisions(db: Session, soumission_id: int) -> list:
    return (
        db.query(Evaluation).filter(Evaluation.soumission_id == soumission_id)
        .order_by(Evaluation.id).all()
    )


def version(soumission: Soumission) -> str:
    """
    Résume les réponses, les résultats des contrôles et la dernière décision. Le HMAC
    empêche de deviner les résultats sans voir_details_controles, en essayant toutes les
    combinaisons.
    """
    contenu = [
        empreinte(soumission.reponses),
        sorted([c.type_regle, c.resultat.value] for c in soumission.controles),
        soumission.evaluations[-1].id if soumission.evaluations else None,
    ]
    return hmac.new(SECRET_KEY.encode(), json.dumps(contenu).encode(), hashlib.sha256).hexdigest()


def _verifier_fiche(moi: Membre, soumission: Soumission):
    if soumission.membre_id == moi.id:
        raise HTTPException(status_code=403, detail="Personne n'évalue ses propres soumissions.")
    if not evaluable(soumission):
        raise HTTPException(
            status_code=409, detail="Seule une soumission complète et présente s'évalue."
        )


def _verifier_decision(
    db: Session, moi: Membre, soumission: Soumission, decision: Decision, precedente: Evaluation
) -> bool:
    """Refuse la décision si elle n'est pas permise, sinon dit si le motif est obligatoire."""
    machine = validite_machine({c.type_regle: c.resultat for c in soumission.controles})

    # Une validation dont les réponses ont changé depuis ne protège plus son auteur.
    perimee = bool(precedente) and (
        precedente.decision == Decision.validee
        and precedente.reponses_empreinte != empreinte(soumission.reponses)
    )
    if precedente and not perimee and not (
        moi.niveau.position == 1
        or precedente.membre_id == moi.id
        or precedente.membre_id in _places_sous(db, moi)
    ):
        raise HTTPException(
            status_code=403,
            detail="Seuls l'auteur de la décision ou une personne placée au-dessus la remplacent.",
        )

    if decision == Decision.validee:
        if machine == Validite.invalide:
            droits = [Droit.valider_invalides]
        elif machine == Validite.a_evaluer:
            droits = [Droit.evaluer_soumissions]
        elif precedente:
            droits = [Droit.evaluer_soumissions, Droit.rejeter_valides]
        else:
            raise HTTPException(status_code=409, detail="Cette soumission est déjà valide.")
        motif_exige = machine == Validite.invalide
    else:
        droits = [
            Droit.rejeter_valides if machine == Validite.valide else Droit.evaluer_soumissions
        ]
        motif_exige = True

    if not any(a_le_droit(moi, droit) for droit in droits):
        raise HTTPException(
            status_code=403,
            detail=f"Il vous faut le droit {' ou '.join(map(nom_du_droit, droits))}.",
        )
    return motif_exige or bool(precedente)


def decisions_permises(db: Session, moi: Membre, soumission: Soumission) -> list:
    """
    Pour l'affichage des boutons seulement : decider revérifie tout. Une décision qui
    s'applique déjà n'est pas reproposée.
    """
    if moi.enquete.statut == StatutEnquete.terminee:
        return []
    precedentes = decisions(db, soumission.id)
    precedente = precedentes[-1] if precedentes else None
    permises = []
    for decision in Decision:
        acquise = bool(precedente) and precedente.decision == decision and (
            (soumission.validite == Validite.valide) if decision == Decision.validee
            else not soumission.reponses_changees_depuis_rejet
        )
        if acquise:
            continue
        try:
            _verifier_fiche(moi, soumission)
            motif = _verifier_decision(db, moi, soumission, decision, precedente)
        except HTTPException:
            continue
        permises.append({"decision": decision, "motif_obligatoire": motif})
    return permises


def decider(
    db: Session, moi: Membre, soumission_id: int, decision: Decision,
    version_vue: str, motif: str = None,
):
    """L'appelant doit avoir verrouillé l'enquête."""
    verifier_modifiable(moi.enquete)
    soumission = lire(db, moi, soumission_id)
    _verifier_fiche(moi, soumission)
    if version_vue != version(soumission):
        raise HTTPException(
            status_code=409,
            detail="La fiche a changé depuis que vous l'avez lue : relisez-la avant de décider.",
        )

    precedentes = decisions(db, soumission.id)
    precedente = precedentes[-1] if precedentes else None
    if _verifier_decision(db, moi, soumission, decision, precedente) and not motif:
        raise HTTPException(status_code=400, detail="Un motif est obligatoire.")

    resultats = {c.type_regle: c.resultat for c in soumission.controles}
    evaluation = Evaluation(
        soumission_id=soumission.id, membre_id=moi.id, decision=decision, motif=motif,
        problemes=sorted(list(p) for p in problemes(resultats)),
        reponses_empreinte=empreinte(soumission.reponses),
    )
    db.add(evaluation)
    appliquer_validite(soumission, resultats, evaluation)
    db.flush()
    return soumission
