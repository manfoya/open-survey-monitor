# backend/app/api/v1/admin.py
# Portail d'administration. L'accès admin est vérifié à l'inclusion du routeur.

from collections import defaultdict
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.connecteurs import ErreurSource, creer_connecteur, message_sans_source
from app.core.database import get_db
from app.core.secret_source import chiffrer
from app.core.security import get_password_hash
from app.models.enquetes import Droit, Enquete, Membre, nom_du_droit
from app.models.users import User
from app.schemas.enquetes import (
    AjoutIn, MembreAdminOut, CompteAdminOut, CompteCreate, CompteOut, CompteUpdate,
    EnqueteAdminOut, EnqueteCreate, EnqueteOut, EnqueteUpdate,
    NiveauCreate, NiveauOut, NiveauUpdate, ResponsableIn, SourceIn, SourceOut, TestSourceOut, ImportOut, SynchroOut,
)
from app.services import enquetes as regles
from app.services.soumissions import reconvertir
from app.services.synchro import dernieres_synchros
from app.services.variables import enregistrer_variables

router = APIRouter()


def _avec_enquetes(db: Session, comptes: list) -> list:
    noms = defaultdict(list)
    lignes = (
        db.query(Membre.user_id, Enquete.nom)
        .join(Enquete, Enquete.id == Membre.enquete_id)
        .filter(Membre.retire_le.is_(None), Membre.user_id.in_([c.id for c in comptes]))
        .order_by(Enquete.id)
    )
    for user_id, nom in lignes:
        noms[user_id].append(nom)
    return [
        CompteAdminOut(**CompteOut.model_validate(c).model_dump(), enquetes=noms[c.id])
        for c in comptes
    ]


@router.get("/comptes", response_model=List[CompteAdminOut])
def lister_comptes(db: Session = Depends(get_db)):
    return _avec_enquetes(db, db.query(User).order_by(User.username).all())


@router.post("/comptes", response_model=CompteAdminOut, status_code=201)
def creer_compte(donnees: CompteCreate, db: Session = Depends(get_db)):
    if donnees.est_admin and donnees.ajout:
        raise HTTPException(
            status_code=400, detail="Un compte administrateur ne participe à aucune enquête."
        )
    if db.query(User).filter(User.username == donnees.username).first():
        raise HTTPException(status_code=409, detail="Cet identifiant existe déjà.")
    compte = User(
        username=donnees.username,
        password_hash=get_password_hash(donnees.password),
        est_admin=donnees.est_admin,
    )
    db.add(compte)
    # Le compte et son ajout réussissent ensemble ou pas du tout.
    if donnees.ajout:
        db.flush()
        regles.ajouter_par_admin(db, compte, **donnees.ajout.model_dump())
    db.commit()
    return _avec_enquetes(db, [compte])[0]


@router.post("/comptes/{compte_id}/enquetes", response_model=CompteAdminOut, status_code=201)
def ajouter_a_une_enquete(compte_id: int, donnees: AjoutIn, db: Session = Depends(get_db)):
    compte = db.query(User).filter(User.id == compte_id).first()
    if not compte:
        raise HTTPException(status_code=404, detail="Compte introuvable.")
    regles.ajouter_par_admin(db, compte, **donnees.model_dump())
    db.commit()
    return _avec_enquetes(db, [compte])[0]


@router.patch("/comptes/{compte_id}", response_model=CompteAdminOut)
def modifier_compte(compte_id: int, donnees: CompteUpdate, db: Session = Depends(get_db)):
    compte = db.query(User).filter(User.id == compte_id).first()
    if not compte:
        raise HTTPException(status_code=404, detail="Compte introuvable.")

    if donnees.est_actif is False and compte.est_admin:
        # Verrou : deux désactivations simultanées ne doivent pas vider la liste.
        admins_actifs = (
            db.query(User.id)
            .filter(User.est_admin, User.est_actif)
            .order_by(User.id)
            .with_for_update()
            .all()
        )
        if [ligne.id for ligne in admins_actifs] == [compte.id]:
            raise HTTPException(
                status_code=409, detail="Impossible de désactiver le dernier admin actif."
            )

    if donnees.est_actif is not None:
        compte.est_actif = donnees.est_actif
    if donnees.password is not None:
        compte.password_hash = get_password_hash(donnees.password)
    db.commit()
    return _avec_enquetes(db, [compte])[0]


def _detail(db: Session, enquete: Enquete) -> EnqueteAdminOut:
    sortie = EnqueteAdminOut(**EnqueteOut.model_validate(enquete).model_dump())
    membre = regles.responsable(db, enquete.id)
    if membre:
        sortie.responsable = CompteOut.model_validate(membre.user)
    return sortie


@router.get("/enquetes", response_model=List[EnqueteAdminOut])
def lister_enquetes(db: Session = Depends(get_db)):
    return [_detail(db, enquete) for enquete in db.query(Enquete).order_by(Enquete.id)]


@router.post("/enquetes", response_model=EnqueteAdminOut, status_code=201)
def creer_enquete(donnees: EnqueteCreate, db: Session = Depends(get_db)):
    enquete = regles.creer_enquete(db, **donnees.model_dump())
    db.commit()
    return _detail(db, enquete)


@router.get("/enquetes/{enquete_id}", response_model=EnqueteAdminOut)
def lire_enquete(enquete_id: int, db: Session = Depends(get_db)):
    enquete = db.query(Enquete).filter(Enquete.id == enquete_id).first()
    if not enquete:
        raise HTTPException(status_code=404, detail="Enquête introuvable")
    return _detail(db, enquete)


@router.patch("/enquetes/{enquete_id}", response_model=EnqueteAdminOut)
def modifier_enquete(enquete_id: int, donnees: EnqueteUpdate, db: Session = Depends(get_db)):
    enquete = regles.verrouiller_enquete(db, enquete_id)
    if donnees.nom is not None or donnees.fuseau_horaire is not None:
        regles.verifier_modifiable(enquete)
        enquete.nom = donnees.nom or enquete.nom
        if donnees.fuseau_horaire and donnees.fuseau_horaire != enquete.fuseau_horaire:
            enquete.fuseau_horaire = donnees.fuseau_horaire
            reconvertir(db, enquete)
    if donnees.statut is not None:
        regles.changer_statut(db, enquete, donnees.statut)
    db.commit()
    return _detail(db, enquete)


@router.get("/enquetes/{enquete_id}/niveaux", response_model=List[NiveauOut])
def lister_niveaux(enquete_id: int, db: Session = Depends(get_db)):
    lire_enquete(enquete_id, db)
    return regles.lister_niveaux(db, enquete_id)


def _garder_droit_d_export(demandes: list, actuels: list):
    """Seul le responsable principal accorde ou retire exporter_fiches."""
    export = Droit.exporter_fiches
    if demandes is not None and (export in demandes) != (export.value in actuels):
        raise HTTPException(
            status_code=403,
            detail=f"Seul le responsable principal peut changer le droit {nom_du_droit(export)}.",
        )


@router.post("/enquetes/{enquete_id}/niveaux", response_model=NiveauOut, status_code=201)
def ajouter_niveau(enquete_id: int, donnees: NiveauCreate, db: Session = Depends(get_db)):
    enquete = regles.verrouiller_enquete(db, enquete_id)
    _garder_droit_d_export(donnees.droits, [])
    niveau = regles.ajouter_niveau(db, enquete, **donnees.model_dump())
    db.commit()
    return niveau


@router.patch("/enquetes/{enquete_id}/niveaux/{niveau_id}", response_model=NiveauOut)
def modifier_niveau(
    enquete_id: int, niveau_id: int, donnees: NiveauUpdate, db: Session = Depends(get_db)
):
    enquete = regles.verrouiller_enquete(db, enquete_id)
    niveau = regles.lire_niveau(db, enquete_id, niveau_id)
    # Le niveau 1 a déjà sa règle : il garde tous les droits.
    if niveau.position != 1:
        _garder_droit_d_export(donnees.droits, niveau.droits)
    regles.modifier_niveau(db, enquete, niveau, **donnees.model_dump())
    db.commit()
    return niveau


@router.delete("/enquetes/{enquete_id}/niveaux/{niveau_id}", status_code=204)
def supprimer_niveau(enquete_id: int, niveau_id: int, db: Session = Depends(get_db)):
    enquete = regles.verrouiller_enquete(db, enquete_id)
    niveau = regles.lire_niveau(db, enquete_id, niveau_id)
    regles.supprimer_niveau(db, enquete, niveau)
    db.commit()


@router.get("/enquetes/{enquete_id}/membres", response_model=List[MembreAdminOut])
def lister_membres(enquete_id: int, db: Session = Depends(get_db)):
    """Les noms et les niveaux, pour choisir un chef. Ni codes ni fiches."""
    lire_enquete(enquete_id, db)
    return [
        MembreAdminOut(membre_id=m.id, username=m.user.username, niveau_id=m.niveau_id)
        for m in regles.membres_actifs(db, enquete_id)
    ]


@router.put("/enquetes/{enquete_id}/responsable", response_model=EnqueteAdminOut)
def nommer_responsable(enquete_id: int, donnees: ResponsableIn, db: Session = Depends(get_db)):
    enquete = regles.verrouiller_enquete(db, enquete_id)
    regles.nommer_responsable(db, enquete, donnees.username)
    db.commit()
    return _detail(db, enquete)


def _source(enquete: Enquete) -> SourceOut:
    return SourceOut(
        type_source=enquete.type_source,
        config=enquete.config_source,
        secret_defini=enquete.secret_source is not None,
    )


@router.get("/enquetes/{enquete_id}/source", response_model=SourceOut)
def lire_source(enquete_id: int, db: Session = Depends(get_db)):
    enquete = db.query(Enquete).filter(Enquete.id == enquete_id).first()
    if not enquete:
        raise HTTPException(status_code=404, detail="Enquête introuvable")
    return _source(enquete)


@router.put("/enquetes/{enquete_id}/source", response_model=SourceOut)
def regler_source(enquete_id: int, donnees: SourceIn, db: Session = Depends(get_db)):
    enquete = regles.verrouiller_enquete(db, enquete_id)
    regles.verifier_modifiable(enquete)
    # Un ancien mot de passe ne doit pas partir vers une nouvelle adresse.
    if (
        donnees.secret is None
        and enquete.secret_source is not None
        and donnees.config != enquete.config_source
    ):
        raise HTTPException(
            status_code=400, detail="La configuration change : saisissez à nouveau le secret."
        )
    enquete.config_source = donnees.config
    if donnees.secret is not None:
        enquete.secret_source = chiffrer(donnees.secret) if donnees.secret else None
    db.commit()
    return _source(enquete)


@router.post("/enquetes/{enquete_id}/source/tester", response_model=TestSourceOut)
def tester_source(enquete_id: int, db: Session = Depends(get_db)):
    enquete = db.query(Enquete).filter(Enquete.id == enquete_id).first()
    if not enquete:
        raise HTTPException(status_code=404, detail="Enquête introuvable")
    try:
        if creer_connecteur(enquete).tester_connexion():
            return TestSourceOut(ok=True)
        return TestSourceOut(ok=False, message="La source ne répond pas.")
    except Exception as erreur:
        return TestSourceOut(ok=False, message=message_sans_source(enquete, erreur))


@router.post("/enquetes/{enquete_id}/variables/importer", response_model=ImportOut)
def importer_variables(enquete_id: int, db: Session = Depends(get_db)):
    enquete = db.query(Enquete).filter(Enquete.id == enquete_id).first()
    if not enquete:
        raise HTTPException(status_code=404, detail="Enquête introuvable")
    # La source est lue avant de verrouiller l'enquête.
    try:
        variables = creer_connecteur(enquete).lister_variables()
    except Exception as erreur:
        raise HTTPException(status_code=502, detail=message_sans_source(enquete, erreur))
    enquete = regles.verrouiller_enquete(db, enquete_id)
    regles.verifier_modifiable(enquete)
    resume = enregistrer_variables(db, enquete, variables)
    db.commit()
    return resume


@router.get("/enquetes/{enquete_id}/synchros", response_model=List[SynchroOut])
def lister_synchros(enquete_id: int, db: Session = Depends(get_db)):
    """L'état des synchros, jamais les soumissions."""
    lire_enquete(enquete_id, db)
    return dernieres_synchros(db, enquete_id)
