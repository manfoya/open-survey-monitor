# backend/app/services/valeurs_recues.py
"""
Valeurs distinctes déjà reçues pour la variable agent ou statut, pour les saisir sans
erreur (avec leurs zéros de tête, par exemple).
"""

from collections import Counter

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.donnees import Fonction, Soumission, VariableEnquete
from app.models.enquetes import Membre
from app.services.conversion import en_texte
from app.services.enquetes import descendants

VALEURS_MAX = 500


def _variable(db: Session, enquete_id: int, fonction: Fonction):
    return db.query(VariableEnquete).filter_by(
        enquete_id=enquete_id, fonction=fonction.value
    ).first()


def _reponse(variable, valeurs: list) -> dict:
    return {
        "variable": variable.nom_source if variable else None,
        "valeurs": valeurs[:VALEURS_MAX],
        "coupee": len(valeurs) > VALEURS_MAX,
    }


def codes_agent(db: Session, moi: Membre) -> dict:
    """
    Les codes libres, les miens et ceux des personnes placées sous moi, retirées
    comprises ; tous pour le niveau 1. Les codes libres font exception à la visibilité :
    il faut les voir pour les attribuer.
    """
    detenus = select(Membre.code_agent).where(
        Membre.enquete_id == moi.enquete_id, Membre.code_agent.isnot(None)
    )
    requete = db.query(
        Soumission.code_agent, func.count(), Soumission.code_agent.notin_(detenus)
    ).filter(
        Soumission.enquete_id == moi.enquete_id,
        Soumission.supprimee_le.is_(None),
        Soumission.code_agent.isnot(None),
    )
    if moi.niveau.position != 1:
        tous = db.query(Membre).filter(Membre.enquete_id == moi.enquete_id).all()
        visibles = descendants(tous, moi.id) | {moi.id}
        requete = requete.filter(or_(
            Soumission.code_agent.notin_(detenus),
            Soumission.code_agent.in_(detenus.where(Membre.id.in_(visibles))),
        ))
    lignes = (
        requete.group_by(Soumission.code_agent)
        .order_by(func.count().desc(), Soumission.code_agent)
        .limit(VALEURS_MAX + 1).all()
    )
    return _reponse(
        _variable(db, moi.enquete_id, Fonction.agent),
        [{"valeur": code, "fiches": fiches, "libre": libre} for code, fiches, libre in lignes],
    )


def valeurs_statut(db: Session, enquete_id: int) -> dict:
    """Sur toute l'enquête : les valeurs brutes, écrites comme la conversion les compare."""
    variable = _variable(db, enquete_id, Fonction.statut)
    totaux = Counter()
    # Devenue répétée après le réglage, la conversion la traite comme absente.
    if variable and not variable.repetee:
        brute = Soumission.reponses[variable.nom_source]
        lignes = (
            db.query(brute, func.count())
            .filter(Soumission.enquete_id == enquete_id, Soumission.supprimee_le.is_(None))
            .group_by(brute).all()
        )
        for valeur, fiches in lignes:
            texte = en_texte(valeur)
            if texte is not None:
                totaux[texte] += fiches
    return _reponse(variable, [
        {"valeur": valeur, "fiches": fiches}
        for valeur, fiches in sorted(totaux.items(), key=lambda t: (-t[1], t[0]))
    ])
