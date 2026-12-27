# backend/app/services/soumissions.py
"""Colonnes des soumissions : conversion, rattachement aux membres, puis contrôles."""

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.donnees import Soumission
from app.models.enquetes import Enquete, Membre
from app.services.controles import recalculer
from app.services.conversion import convertir
from app.services.variables import lister_variables


def rattacher(db: Session, enquete_id: int) -> bool:
    """
    Chaque soumission appartient au membre qui détient son code agent, même retiré.
    Sans détenteur, elle reste sans membre. Vrai si l'une d'elles change de membre ;
    le recalcul des contrôles reste à la charge de l'appelant.
    """
    db.flush()
    detenteur = (
        select(Membre.id)
        .where(Membre.enquete_id == enquete_id, Membre.code_agent == Soumission.code_agent)
        .scalar_subquery()
    )
    changees = db.execute(
        update(Soumission)
        .where(Soumission.enquete_id == enquete_id, Soumission.membre_id.is_distinct_from(detenteur))
        .values(membre_id=detenteur)
    )
    return changees.rowcount > 0


def reconvertir(db: Session, enquete: Enquete):
    """Recalcule les colonnes à partir des réponses brutes déjà reçues."""
    db.flush()
    variables = lister_variables(db, enquete.id)
    for soumission in db.query(Soumission).filter(Soumission.enquete_id == enquete.id):
        colonnes = convertir(
            soumission.reponses, variables, enquete.fuseau_horaire, soumission.partielle
        ).colonnes
        for nom, valeur in colonnes.items():
            setattr(soumission, nom, valeur)
    rattacher(db, enquete.id)
    recalculer(db, enquete.id)
