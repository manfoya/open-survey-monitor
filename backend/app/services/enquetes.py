# backend/app/services/enquetes.py
"""
Règles des enquêtes, niveaux et membres.

Un niveau se reconnaît à sa position et à ses droits, jamais à son nom.
L'appelant doit avoir verrouillé l'enquête (verrouiller_enquete) avant toute écriture.
"""

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.enquetes import (
    NIVEAUX_MIN, TOUS_LES_DROITS, Enquete, Membre, Niveau, StatutEnquete,
)
from app.models.users import User

TRANSITIONS = {
    StatutEnquete.preparation: {StatutEnquete.active},
    StatutEnquete.active: {StatutEnquete.terminee},
    StatutEnquete.terminee: {StatutEnquete.active},
}


def verrouiller_enquete(db: Session, enquete_id: int) -> Enquete:
    enquete = (
        db.query(Enquete).filter(Enquete.id == enquete_id)
        .with_for_update().populate_existing().first()
    )
    if not enquete:
        raise HTTPException(status_code=404, detail="Enquête introuvable")
    return enquete


def verifier_modifiable(enquete: Enquete):
    if enquete.statut == StatutEnquete.terminee:
        raise HTTPException(status_code=409, detail="Une enquête terminée est en lecture seule.")


def creer_enquete(db: Session, **champs) -> Enquete:
    enquete = Enquete(**champs)
    db.add(enquete)
    db.flush()
    db.add(Niveau(enquete_id=enquete.id, position=1, nom="Directeur", droits=TOUS_LES_DROITS))
    db.flush()
    return enquete


def lister_niveaux(db: Session, enquete_id: int):
    return (
        db.query(Niveau).filter(Niveau.enquete_id == enquete_id)
        .order_by(Niveau.position).all()
    )


def membres_actifs(db: Session, enquete_id: int):
    return (
        db.query(Membre)
        .filter(Membre.enquete_id == enquete_id, Membre.retire_le.is_(None))
        .order_by(Membre.id).all()
    )


def responsable(db: Session, enquete_id: int):
    return (
        db.query(Membre)
        .filter(
            Membre.enquete_id == enquete_id,
            Membre.chef_id.is_(None),
            Membre.retire_le.is_(None),
        )
        .first()
    )


def verifier_multi(db: Session, user_id: int, enquete_id: int, multi_enquetes: bool):
    """
    Une personne n'est dans plusieurs enquêtes non terminées que si l'option est
    activée à son niveau dans chacune.
    """
    # Verrou sur le compte : deux enquêtes ne peuvent pas l'ajouter en même temps.
    db.query(User.id).filter(User.id == user_id).with_for_update(key_share=True).one()
    autres = (
        db.query(Niveau.multi_enquetes)
        .join(Membre, Membre.niveau_id == Niveau.id)
        .join(Enquete, Enquete.id == Membre.enquete_id)
        .filter(
            Membre.user_id == user_id,
            Membre.enquete_id != enquete_id,
            Membre.retire_le.is_(None),
            Enquete.statut != StatutEnquete.terminee,
        )
        .all()
    )
    if autres and not (multi_enquetes and all(ligne.multi_enquetes for ligne in autres)):
        raise HTTPException(
            status_code=409,
            detail="Cette personne participe à une autre enquête non terminée : "
                   "multi_enquetes doit être activé à son niveau dans chacune.",
        )


def changer_statut(db: Session, enquete: Enquete, statut: StatutEnquete):
    if statut == enquete.statut:
        return
    if statut not in TRANSITIONS[enquete.statut]:
        raise HTTPException(
            status_code=409,
            detail=f"Passage de « {enquete.statut.value} » à « {statut.value} » impossible.",
        )
    if statut == StatutEnquete.active:
        _verifier_activation(db, enquete)
    enquete.statut = statut
    db.flush()


def _verifier_activation(db: Session, enquete: Enquete):
    niveaux = {niveau.id: niveau for niveau in lister_niveaux(db, enquete.id)}
    if len(niveaux) < NIVEAUX_MIN:
        raise HTTPException(status_code=409, detail=f"Il faut au moins {NIVEAUX_MIN} niveaux.")
    if not responsable(db, enquete.id):
        raise HTTPException(status_code=409, detail="Il faut un responsable principal actif.")
    # Une réouverture fait de nouveau compter les membres pour multi_enquetes.
    for membre in sorted(membres_actifs(db, enquete.id), key=lambda m: m.user_id):
        verifier_multi(db, membre.user_id, enquete.id, niveaux[membre.niveau_id].multi_enquetes)
