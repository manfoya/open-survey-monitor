# backend/app/services/enquetes.py
"""
Règles des enquêtes, niveaux et membres.

Un niveau se reconnaît à sa position et à ses droits, jamais à son nom.
L'appelant doit avoir verrouillé l'enquête (verrouiller_enquete) avant toute écriture.
"""

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.services.comptes import par_identifiant
from app.models.enquetes import (
    NIVEAUX_MAX, NIVEAUX_MIN, TOUS_LES_DROITS, Droit, Enquete, Membre, Niveau, StatutEnquete,
    nom_du_droit,
)
from app.models.controles import AffectationZone, Controle, Evaluation, Regle, ZoneEnquete
from app.models.donnees import (
    EtatSynchro, ExportFiches, ModaliteEnquete, Soumission, Synchro, VariableEnquete,
)
from app.models.messages_enquetes import DestinataireMessage, MessageEnquete
from app.models.quotas_enquetes import ObjectifQuota, QuotaEnquete
from app.models.users import User
from app.services.controles import recalculer
from app.services.soumissions import rattacher

TRANSITIONS = {
    StatutEnquete.preparation: {StatutEnquete.active, StatutEnquete.terminee},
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
                   "« Participer à plusieurs enquêtes » doit être coché à son niveau dans chacune.",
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
    principal = responsable(db, enquete.id)
    if not principal or not principal.user.est_actif:
        raise HTTPException(
            status_code=409, detail="Il faut un responsable principal actif, au compte actif."
        )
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
                detail="Des membres de ce niveau ont un code agent : le droit "
                       f"{nom_du_droit(Droit.collecter)} reste.",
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
    user = par_identifiant(db, username)
    if not user:
        raise HTTPException(
            status_code=400,
            detail="Aucun compte avec cet identifiant. Demandez à l'administrateur de le créer.",
        )
    # Sans dire pourquoi : ni qu'il est admin, ni qu'il est désactivé.
    if user.est_admin or not user.est_actif:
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
    # La chaîne des chefs décide des zones.
    recalculer(db, enquete.id)


def descendants(membres: list, racine_id: int) -> set:
    """Identifiants des membres placés sous racine_id, directement ou non."""
    trouves, a_voir = set(), [racine_id]
    while a_voir:
        chef_id = a_voir.pop()
        for membre in membres:
            # Les lignes retirées peuvent garder d'anciens chefs : on évite les boucles.
            if membre.chef_id == chef_id and membre.id not in trouves:
                trouves.add(membre.id)
                a_voir.append(membre.id)
    return trouves


def membres_visibles(db: Session, moi: Membre) -> list:
    actifs = membres_actifs(db, moi.enquete_id)
    sous_moi = descendants(actifs, moi.id)
    return [m for m in actifs if m.id == moi.id or m.id in sous_moi]


def lire_subordonne(db: Session, acteur: Membre, membre_id: int) -> Membre:
    """Un membre placé sous l'acteur ; les autres n'existent pas pour lui."""
    for membre in membres_visibles(db, acteur):
        if membre.id == membre_id and membre.id != acteur.id:
            return membre
    raise HTTPException(status_code=404, detail="Membre introuvable")


def _verifier_place(db: Session, acteur: Membre, niveau: Niveau, chef_id: int):
    if niveau.position <= acteur.niveau.position:
        raise HTTPException(
            status_code=403, detail="Vous ne pouvez donner qu'un niveau inférieur au vôtre."
        )
    chef = next((m for m in membres_visibles(db, acteur) if m.id == chef_id), None)
    if not chef:
        raise HTTPException(status_code=400, detail="Chef introuvable parmi vous et vos équipes.")
    if chef.niveau.position >= niveau.position:
        raise HTTPException(status_code=400, detail="Le chef doit être placé plus haut.")


def _soumissions_du_code(db: Session, enquete_id: int, code_agent: str) -> int:
    return db.query(Soumission).filter_by(enquete_id=enquete_id, code_agent=code_agent).count()


def _verifier_code(
    db: Session, niveau: Niveau, code_agent: str, membre: Membre,
    acteur: Membre, confirmer: bool,
) -> int:
    """
    Contrôle un code posé sur `membre` (None pour une nouvelle ligne). Un code qui a
    des soumissions ne change de mains que si le responsable principal confirme.
    Renvoie le nombre de soumissions concernées.
    """
    if code_agent is not None and Droit.collecter.value not in niveau.droits:
        raise HTTPException(status_code=400, detail=f"Un code agent exige le droit {nom_du_droit(Droit.collecter)}.")
    ancien = membre.code_agent if membre else None
    if code_agent == ancien:
        return 0

    responsable_principal = acteur.niveau.position == 1
    concernees = _soumissions_du_code(db, niveau.enquete_id, ancien) if ancien else 0
    detenteur = None
    if code_agent is not None:
        # Les membres retirés gardent leur code.
        detenteur = db.query(Membre).filter_by(
            enquete_id=niveau.enquete_id, code_agent=code_agent
        ).first()
    if detenteur:
        siennes = _soumissions_du_code(db, niveau.enquete_id, code_agent)
        if not siennes or not responsable_principal:
            raise HTTPException(status_code=409, detail="Ce code agent est déjà réservé.")
        concernees += siennes

    if concernees and not (confirmer and responsable_principal):
        raise HTTPException(status_code=409, detail={
            "message": "Ce code a des soumissions. Seul le responsable principal peut "
                       "passer outre, avec une confirmation explicite.",
            "soumissions_concernees": concernees,
        })
    if detenteur:
        detenteur.code_agent = None
        db.flush()
    return concernees


def _actualiser_controles(db: Session, enquete_id: int, chef_change: bool):
    """
    Après l'ajout ou la modification d'un membre : le recalcul complet n'a lieu que si
    une soumission change de membre, ou si une zone peut changer (les zones se
    transmettent par la chaîne des chefs).
    """
    soumissions_deplacees = rattacher(db, enquete_id)
    zones_possibles = chef_change and db.query(AffectationZone.id).filter_by(
        enquete_id=enquete_id, est_active=True
    ).first() is not None
    if soumissions_deplacees or zones_possibles:
        recalculer(db, enquete_id)


def ajouter_membre(
    db: Session, enquete: Enquete, acteur: Membre,
    username: str, niveau_id: int, chef_id=None, code_agent=None, confirmer=False,
):
    """
    Ajoute un membre, ou réactive sa ligne s'il avait été retiré. Renvoie le membre
    et le nombre de soumissions touchées par un changement de code.
    """
    verifier_modifiable(enquete)
    niveau = lire_niveau(db, enquete.id, niveau_id)
    chef_id = chef_id or acteur.id
    _verifier_place(db, acteur, niveau, chef_id)
    user = compte_ajoutable(db, username)
    membre = db.query(Membre).filter_by(user_id=user.id, enquete_id=enquete.id).first()
    if membre and membre.retire_le is None:
        raise HTTPException(status_code=409, detail="Cette personne est déjà membre.")
    if code_agent is None and membre:
        code_agent = membre.code_agent
    concernees = _verifier_code(db, niveau, code_agent, membre, acteur, confirmer)
    verifier_multi(db, user.id, enquete.id, niveau.multi_enquetes)

    # Une nouvelle ligne n'a ni soumissions ni équipe : son chef ne change rien.
    chef_change = membre is not None and membre.chef_id != chef_id
    if not membre:
        membre = Membre(user_id=user.id, enquete_id=enquete.id)
        db.add(membre)
    membre.niveau_id = niveau.id
    membre.chef_id = chef_id
    membre.code_agent = code_agent
    membre.retire_le = None
    _actualiser_controles(db, enquete.id, chef_change)
    return membre, concernees


# Le même refus pour un code détenu et pour un code qui a des fiches : l'admin ne voit
# rien des fiches.
CODE_REFUSE = (
    "Ce code agent ne peut pas être donné ici. Choisissez-en un autre, ou laissez le "
    "responsable principal l'attribuer."
)


def ajouter_par_admin(
    db: Session, user: User, enquete_id: int, niveau_id: int, chef_id: int, code_agent=None
):
    """
    L'admin place un compte sous le chef choisi, avec les règles d'un ajout ordinaire.
    Il ne donne pas le niveau 1, ni un code qui a des fiches. Verrouille l'enquête.
    """
    enquete = verrouiller_enquete(db, enquete_id)
    verifier_modifiable(enquete)
    principal = responsable(db, enquete.id)
    if not principal:
        raise HTTPException(
            status_code=409, detail="Nommez d'abord le responsable principal de cette enquête."
        )
    niveau = lire_niveau(db, enquete.id, niveau_id)
    if niveau.position == 1:
        raise HTTPException(
            status_code=409, detail="Le niveau 1 se donne seulement par « Nommer le responsable »."
        )
    chef = next((m for m in membres_actifs(db, enquete.id) if m.id == chef_id), None)
    if not chef or chef.niveau.position >= niveau.position:
        raise HTTPException(
            status_code=400,
            detail="Le chef doit être un membre de cette enquête, placé plus haut.",
        )
    ligne = db.query(Membre).filter_by(user_id=user.id, enquete_id=enquete.id).first()
    ancien = ligne.code_agent if ligne else None
    if code_agent is not None and code_agent != ancien:
        detenu = db.query(Membre.id).filter_by(
            enquete_id=enquete.id, code_agent=code_agent
        ).first()
        if (
            detenu or _soumissions_du_code(db, enquete.id, code_agent)
            or (ancien and _soumissions_du_code(db, enquete.id, ancien))
        ):
            raise HTTPException(status_code=409, detail=CODE_REFUSE)
    ajouter_membre(db, enquete, principal, user.username, niveau.id, chef.id, code_agent)


def modifier_membre(
    db: Session, enquete: Enquete, acteur: Membre, membre: Membre, changements: dict
):
    """
    changements : niveau_id, chef_id, code_agent (None efface le code), confirmer.
    Renvoie le nombre de soumissions touchées par un changement de code.
    """
    verifier_modifiable(enquete)
    niveau = lire_niveau(db, enquete.id, changements.get("niveau_id") or membre.niveau_id)
    chef_id = changements.get("chef_id") or membre.chef_id
    code_agent = changements.get("code_agent", membre.code_agent)

    if niveau.id != membre.niveau_id or chef_id != membre.chef_id:
        _verifier_place(db, acteur, niveau, chef_id)
        for autre in membres_actifs(db, enquete.id):
            if autre.chef_id == membre.id and autre.niveau.position <= niveau.position:
                raise HTTPException(
                    status_code=409, detail="Ses subordonnés doivent rester placés plus bas."
                )
    concernees = _verifier_code(
        db, niveau, code_agent, membre, acteur, changements.get("confirmer", False)
    )
    if niveau.id != membre.niveau_id:
        verifier_multi(db, membre.user_id, enquete.id, niveau.multi_enquetes)

    chef_change = chef_id != membre.chef_id
    membre.niveau_id = niveau.id
    membre.chef_id = chef_id
    membre.code_agent = code_agent
    _actualiser_controles(db, enquete.id, chef_change)
    return concernees


def retirer_membre(db: Session, enquete: Enquete, membre: Membre):
    verifier_modifiable(enquete)
    if any(autre.chef_id == membre.id for autre in membres_actifs(db, enquete.id)):
        raise HTTPException(status_code=409, detail="Ce membre a des subordonnés.")
    membre.retire_le = func.now()
    db.flush()


def ce_qui_disparaitrait(db: Session, enquete_id: int) -> dict:
    def compter(modele):
        return db.query(modele).filter(modele.enquete_id == enquete_id).count()

    return {"fiches": compter(Soumission), "membres": compter(Membre)}


def supprimer_enquete(db: Session, enquete: Enquete, nom: str):
    """
    Efface définitivement une enquête terminée et tout ce qui lui appartient, dans la
    transaction de l'appelant, qui l'a verrouillée : ni réouverture ni synchro ne peut
    passer entre la vérification et la suppression. Les comptes restent.
    """
    if enquete.statut != StatutEnquete.terminee:
        raise HTTPException(status_code=409, detail="Seule une enquête terminée se supprime.")
    active = db.query(Synchro.id).filter(
        Synchro.enquete_id == enquete.id,
        Synchro.etat.in_([EtatSynchro.en_attente, EtatSynchro.en_cours]),
    ).first()
    if active:
        raise HTTPException(
            status_code=409, detail="Une synchro est en attente ou en cours. Attendez sa fin."
        )
    if nom != enquete.nom:
        raise HTTPException(status_code=400, detail="Le nom saisi n'est pas celui de l'enquête.")

    # Un export en cours ne doit pas ajouter de trace au nom d'un membre qu'on efface.
    db.query(Membre.id).filter(Membre.enquete_id == enquete.id).with_for_update().all()

    soumissions = db.query(Soumission.id).filter(Soumission.enquete_id == enquete.id)
    variables = db.query(VariableEnquete.id).filter(VariableEnquete.enquete_id == enquete.id)
    for requete in [
        db.query(Controle).filter(Controle.soumission_id.in_(soumissions)),
        db.query(Evaluation).filter(Evaluation.soumission_id.in_(soumissions)),
        db.query(ModaliteEnquete).filter(ModaliteEnquete.variable_id.in_(variables)),
    ]:
        requete.delete(synchronize_session=False)
    # Une table avant celles qu'elle désigne.
    for modele in [
        Soumission, VariableEnquete, Regle, AffectationZone, ZoneEnquete, ObjectifQuota,
        QuotaEnquete, DestinataireMessage, MessageEnquete, ExportFiches, Synchro, Membre, Niveau,
    ]:
        db.query(modele).filter(modele.enquete_id == enquete.id).delete(synchronize_session=False)
    db.query(Enquete).filter(Enquete.id == enquete.id).delete(synchronize_session=False)
