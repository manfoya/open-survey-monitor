# backend/app/services/trace.py
"""Écrit la trace d'une action d'admin, dans la transaction de l'action."""

from sqlalchemy.orm import Session

from app.models.admin import TraceAdmin
from app.models.enquetes import Enquete, StatutEnquete, nom_du_droit
from app.models.users import User

STATUTS = {
    StatutEnquete.preparation: "en préparation",
    StatutEnquete.active: "active",
    StatutEnquete.terminee: "terminée",
}


def tracer(
    db: Session, admin: User, action: str, compte: User = None, enquete: Enquete = None,
    detail: str = None,
):
    """Jamais de mot de passe ni de secret dans le détail."""
    db.add(TraceAdmin(
        acteur_id=admin.id, acteur=admin.username, action=action,
        compte=compte.username if compte else None,
        enquete=enquete.nom if enquete else None,
        detail=detail,
    ))


def decrire_niveau(nom: str, droits: list, multi_enquetes: bool) -> str:
    noms = ", ".join(nom_du_droit(d) for d in droits) or "aucun"
    multi = "oui" if multi_enquetes else "non"
    return f"{nom} ; droits : {noms} ; plusieurs enquêtes : {multi}"
