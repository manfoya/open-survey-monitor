# backend/app/services/enquetes.py
"""
Règles des enquêtes, niveaux et membres.

Un niveau se reconnaît à sa position et à ses droits, jamais à son nom.
L'appelant doit avoir verrouillé l'enquête (verrouiller_enquete) avant toute écriture.
"""

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.enquetes import (
    NIVEAUX_MAX, NIVEAUX_MIN, TOUS_LES_DROITS, Droit, Enquete, Membre, Niveau, StatutEnquete,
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


def lire_niveau(db: Session, enquete_id: int, niveau_id: int) -> Niveau:
    niveau = db.query(Niveau).filter_by(id=niveau_id, enquete_id=enquete_id).first()
    if not niveau:
        raise HTTPException(status_code=404, detail="Niveau introuvable")
    return niveau


def ajouter_niveau(
    db: Session, enquete: Enquete, nom: str, droits: list, multi_enquetes: bool, position=None
) -> Niveau:
    verifier_modifiable(enquete)
    niveaux = lister_niveaux(db, enquete.id)
    if len(niveaux) >= NIVEAUX_MAX:
        raise HTTPException(status_code=409, detail=f"{NIVEAUX_MAX} niveaux au maximum.")
    position = position or len(niveaux) + 1
    if not 2 <= position <= len(niveaux) + 1:
        raise HTTPException(
            status_code=400, detail=f"La position doit être entre 2 et {len(niveaux) + 1}."
        )
    for suivant in niveaux:
        if suivant.position >= position:
            suivant.position += 1
    niveau = Niveau(
        enquete_id=enquete.id, position=position, nom=nom,
        droits=_ordonner(droits), multi_enquetes=multi_enquetes,
    )
    db.add(niveau)
    db.flush()
    return niveau


def modifier_niveau(
    db: Session, enquete: Enquete, niveau: Niveau, nom=None, droits=None, multi_enquetes=None
):
    verifier_modifiable(enquete)
    if nom is not None:
        niveau.nom = nom
    if droits is not None:
        droits = _ordonner(droits)
        if niveau.position == 1 and droits != TOUS_LES_DROITS:
            raise HTTPException(status_code=409, detail="Le niveau 1 garde tous les droits.")
        if Droit.collecter.value not in droits and _a_des_codes(db, niveau):
            raise HTTPException(
                status_code=409,
                detail="Des membres de ce niveau ont un code agent : le droit collecter reste.",
            )
        niveau.droits = droits
    if multi_enquetes is not None:
        if niveau.multi_enquetes and not multi_enquetes:
            concernes = [m for m in membres_actifs(db, enquete.id) if m.niveau_id == niveau.id]
            for membre in sorted(concernes, key=lambda m: m.user_id):
                verifier_multi(db, membre.user_id, enquete.id, False)
        niveau.multi_enquetes = multi_enquetes
    db.flush()


def supprimer_niveau(db: Session, enquete: Enquete, niveau: Niveau):
    verifier_modifiable(enquete)
    if niveau.position == 1:
        raise HTTPException(status_code=409, detail="Le niveau 1 ne peut pas être supprimé.")
    # Les membres retirés comptent aussi : leur ligne pointe toujours vers le niveau.
    if db.query(Membre).filter(Membre.niveau_id == niveau.id).first():
        raise HTTPException(status_code=409, detail="Ce niveau a des membres.")
    niveaux = lister_niveaux(db, enquete.id)
    if enquete.statut != StatutEnquete.preparation and len(niveaux) <= NIVEAUX_MIN:
        raise HTTPException(
            status_code=409, detail=f"Une enquête active garde au moins {NIVEAUX_MIN} niveaux."
        )
    for suivant in niveaux:
        if suivant.position > niveau.position:
            suivant.position -= 1
    db.delete(niveau)
    db.flush()


def _ordonner(droits: list) -> list:
    """Droits sans doublon, dans l'ordre de la liste fixe."""
    valeurs = {Droit(droit).value for droit in droits}
    return [droit for droit in TOUS_LES_DROITS if droit in valeurs]


def _a_des_codes(db: Session, niveau: Niveau) -> bool:
    return db.query(Membre).filter(
        Membre.niveau_id == niveau.id, Membre.code_agent.isnot(None)
    ).first() is not None


def compte_ajoutable(db: Session, username: str) -> User:
    user = db.query(User).filter(User.username == username).first()
    # Message unique : on ne révèle pas si l'identifiant existe.
    if not user or user.est_admin or not user.est_actif:
        raise HTTPException(status_code=400, detail="Compte introuvable ou non autorisé.")
    return user


def nommer_responsable(db: Session, enquete: Enquete, username: str):
    """Nomme ou remplace le responsable principal, dans la transaction en cours."""
    verifier_modifiable(enquete)
    premier = lister_niveaux(db, enquete.id)[0]
    user = compte_ajoutable(db, username)
    ancien = responsable(db, enquete.id)
    if ancien and ancien.user_id == user.id:
        return
    verifier_multi(db, user.id, enquete.id, premier.multi_enquetes)

    # L'ancien est retiré d'abord : la base n'accepte qu'un responsable actif.
    if ancien:
        ancien.retire_le = func.now()
        db.flush()

    nouveau = db.query(Membre).filter_by(user_id=user.id, enquete_id=enquete.id).first()
    if not nouveau:
        nouveau = Membre(user_id=user.id, enquete_id=enquete.id)
        db.add(nouveau)
    nouveau.niveau_id = premier.id
    nouveau.chef_id = None
    nouveau.retire_le = None
    db.flush()

    if ancien:
        for membre in membres_actifs(db, enquete.id):
            if membre.chef_id == ancien.id and membre.id != nouveau.id:
                membre.chef_id = nouveau.id
        db.flush()
