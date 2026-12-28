# backend/app/api/v1/enquetes.py

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps_enquetes import exiger_droit, exiger_responsable, get_membre, get_non_admin
from app.connecteurs import creer_connecteur, message_sans_source
from app.core.database import get_db
from app.models.enquetes import Droit, Enquete, Membre
from app.models.donnees import VariableEnquete
from app.models.users import User
from app.schemas.enquetes import (
    AvisSynchroOut,
    EnqueteOut, ImportOut, VariableOut, VariableUpdate, SynchroOut, Planification, DemandeSynchro, VariablesImportantes, CodesRecus, ValeursRecues, MembreCreate, MembreOut, MembreUpdate, MoiOut,
    NiveauCreate, NiveauOut, NiveauUpdate, MembreEquipe, Recalcul,
)
from app.services import enquetes as regles
from app.services import tableaux, valeurs_recues
from app.services import variables as variables_enquete
from app.services.soumissions import reconvertir
from app.services.synchro import avis, demander, dernieres_synchros

router = APIRouter()


@router.get("/", response_model=List[EnqueteOut])
def lister_mes_enquetes(db: Session = Depends(get_db), user: User = Depends(get_non_admin)):
    return (
        db.query(Enquete)
        .join(Membre, Membre.enquete_id == Enquete.id)
        .filter(Membre.user_id == user.id, Membre.retire_le.is_(None))
        .order_by(Enquete.id)
        .all()
    )


@router.get("/{enquete_id}", response_model=EnqueteOut)
def lire_enquete(membre: Membre = Depends(get_membre)):
    return membre.enquete


@router.get("/{enquete_id}/moi", response_model=MoiOut)
def lire_moi(membre: Membre = Depends(get_membre)):
    return MoiOut(
        membre_id=membre.id,
        niveau=NiveauOut.model_validate(membre.niveau),
        chef_id=membre.chef_id,
        code_agent=membre.code_agent,
    )


@router.get("/{enquete_id}/niveaux", response_model=List[NiveauOut])
def lister_niveaux(membre: Membre = Depends(get_membre), db: Session = Depends(get_db)):
    return regles.lister_niveaux(db, membre.enquete_id)


@router.post("/{enquete_id}/niveaux", response_model=NiveauOut, status_code=201)
def ajouter_niveau(
    donnees: NiveauCreate,
    membre: Membre = Depends(exiger_responsable),
    db: Session = Depends(get_db),
):
    niveau = regles.ajouter_niveau(db, membre.enquete, **donnees.model_dump())
    db.commit()
    return niveau


@router.patch("/{enquete_id}/niveaux/{niveau_id}", response_model=NiveauOut)
def modifier_niveau(
    niveau_id: int,
    donnees: NiveauUpdate,
    membre: Membre = Depends(exiger_responsable),
    db: Session = Depends(get_db),
):
    niveau = regles.lire_niveau(db, membre.enquete_id, niveau_id)
    regles.modifier_niveau(db, membre.enquete, niveau, **donnees.model_dump())
    db.commit()
    return niveau


@router.delete("/{enquete_id}/niveaux/{niveau_id}", status_code=204)
def supprimer_niveau(
    niveau_id: int,
    membre: Membre = Depends(exiger_responsable),
    db: Session = Depends(get_db),
):
    niveau = regles.lire_niveau(db, membre.enquete_id, niveau_id)
    regles.supprimer_niveau(db, membre.enquete, niveau)
    db.commit()


gestionnaire = exiger_droit(Droit.gerer_membres)


def _sortie(membre: Membre, concernees: int = 0) -> MembreOut:
    return MembreOut(
        soumissions_concernees=concernees or None,
        id=membre.id,
        user_id=membre.user_id,
        username=membre.user.username,
        est_actif=membre.user.est_actif,
        niveau_id=membre.niveau_id,
        chef_id=membre.chef_id,
        code_agent=membre.code_agent,
    )


@router.get("/{enquete_id}/membres", response_model=List[MembreOut])
def lister_membres(membre: Membre = Depends(get_membre), db: Session = Depends(get_db)):
    """Soi-même et les personnes placées sous soi."""
    return [_sortie(m) for m in regles.membres_visibles(db, membre)]


@router.get("/{enquete_id}/equipe", response_model=List[MembreEquipe])
def lire_equipe(membre: Membre = Depends(gestionnaire), db: Session = Depends(get_db)):
    return tableaux.equipe(db, membre)


@router.get("/{enquete_id}/fiches-concernees", response_model=Recalcul)
def compter_les_fiches_recalculees(
    membre: Membre = Depends(get_membre), db: Session = Depends(get_db)
):
    """
    Pour prévenir avant un changement. Le recalcul porte sur toute l'enquête : seul ce
    nombre est donné, aux personnes qui peuvent le déclencher.
    """
    droits = [Droit.gerer_membres, Droit.gerer_zones, Droit.gerer_regles]
    if membre.niveau.position != 1 and not any(d.value in membre.niveau.droits for d in droits):
        raise HTTPException(status_code=403, detail="Vos droits ne le permettent pas.")
    return {"fiches": tableaux.fiches_recalculees(db, membre.enquete_id)}


@router.post("/{enquete_id}/membres", response_model=MembreOut, status_code=201)
def ajouter_membre(
    donnees: MembreCreate,
    acteur: Membre = Depends(gestionnaire),
    db: Session = Depends(get_db),
):
    nouveau, concernees = regles.ajouter_membre(
        db, acteur.enquete, acteur, **donnees.model_dump()
    )
    db.commit()
    return _sortie(nouveau, concernees)


@router.patch("/{enquete_id}/membres/{membre_id}", response_model=MembreOut)
def modifier_membre(
    membre_id: int,
    donnees: MembreUpdate,
    acteur: Membre = Depends(gestionnaire),
    db: Session = Depends(get_db),
):
    cible = regles.lire_subordonne(db, acteur, membre_id)
    concernees = regles.modifier_membre(
        db, acteur.enquete, acteur, cible, donnees.model_dump(exclude_unset=True)
    )
    db.commit()
    return _sortie(cible, concernees)


@router.delete("/{enquete_id}/membres/{membre_id}", status_code=204)
def retirer_membre(
    membre_id: int,
    acteur: Membre = Depends(gestionnaire),
    db: Session = Depends(get_db),
):
    """Marque le membre comme retiré : sa ligne est conservée."""
    cible = regles.lire_subordonne(db, acteur, membre_id)
    regles.retirer_membre(db, acteur.enquete, cible)
    db.commit()


responsable_des_regles = exiger_droit(Droit.gerer_regles)


@router.get("/{enquete_id}/variables", response_model=List[VariableOut])
def lister_variables(
    membre: Membre = Depends(responsable_des_regles), db: Session = Depends(get_db)
):
    return variables_enquete.lister_variables(db, membre.enquete_id)


@router.post("/{enquete_id}/variables/importer", response_model=ImportOut)
def importer_variables(
    membre: Membre = Depends(responsable_des_regles), db: Session = Depends(get_db)
):
    enquete = membre.enquete
    regles.verifier_modifiable(enquete)
    try:
        variables = creer_connecteur(enquete).lister_variables()
    except Exception as erreur:
        # Le détail peut concerner la source : il est réservé à l'admin.
        message_sans_source(enquete, erreur)
        raise HTTPException(
            status_code=502,
            detail="La lecture des variables a échoué. L'administrateur peut tester la source.",
        )
    resume = variables_enquete.enregistrer_variables(db, enquete, variables)
    db.commit()
    return resume


@router.patch("/{enquete_id}/variables/{variable_id}", response_model=VariableOut)
def regler_variable(
    variable_id: int,
    donnees: VariableUpdate,
    membre: Membre = Depends(responsable_des_regles),
    db: Session = Depends(get_db),
):
    regles.verifier_modifiable(membre.enquete)
    variable = db.query(VariableEnquete).filter_by(
        id=variable_id, enquete_id=membre.enquete_id
    ).first()
    if not variable:
        raise HTTPException(status_code=404, detail="Variable introuvable")
    variables_enquete.regler_variable(db, variable, donnees.model_dump(exclude_unset=True))
    reconvertir(db, membre.enquete)
    db.commit()
    return variable


@router.get("/{enquete_id}/variables-importantes", response_model=List[VariableOut])
def lire_variables_importantes(
    membre: Membre = Depends(responsable_des_regles), db: Session = Depends(get_db)
):
    return variables_enquete.variables_importantes(db, membre.enquete_id)


@router.put("/{enquete_id}/variables-importantes", response_model=List[VariableOut])
def choisir_variables_importantes(
    donnees: VariablesImportantes,
    membre: Membre = Depends(responsable_des_regles),
    db: Session = Depends(get_db),
):
    regles.verifier_modifiable(membre.enquete)
    variables = variables_enquete.choisir_importantes(db, membre.enquete, donnees.variables)
    db.commit()
    return variables


@router.get("/{enquete_id}/valeurs-recues/agent", response_model=CodesRecus)
def lister_codes_recus(
    membre: Membre = Depends(exiger_droit(Droit.gerer_membres)), db: Session = Depends(get_db)
):
    return valeurs_recues.codes_agent(db, membre)


@router.get("/{enquete_id}/valeurs-recues/statut", response_model=ValeursRecues)
def lister_valeurs_statut_recues(
    membre: Membre = Depends(responsable_des_regles), db: Session = Depends(get_db)
):
    return valeurs_recues.valeurs_statut(db, membre.enquete_id)


@router.post("/{enquete_id}/synchros", response_model=SynchroOut, status_code=201)
def lancer_synchro(
    donnees: Optional[DemandeSynchro] = None,
    membre: Membre = Depends(responsable_des_regles),
    db: Session = Depends(get_db),
):
    """Crée une demande, traitée par le processus de synchro."""
    acceptees = donnees.suppressions_acceptees if donnees else None
    synchro = demander(db, membre.enquete, membre.user_id, acceptees)
    db.commit()
    return synchro


@router.get("/{enquete_id}/synchros", response_model=List[SynchroOut])
def lister_synchros(
    membre: Membre = Depends(responsable_des_regles), db: Session = Depends(get_db)
):
    return dernieres_synchros(db, membre.enquete_id)


@router.get("/{enquete_id}/synchros/avis", response_model=AvisSynchroOut)
def lire_avis_de_synchro(
    membre: Membre = Depends(responsable_des_regles), db: Session = Depends(get_db)
):
    return avis(db, membre.enquete)


@router.put("/{enquete_id}/planification", response_model=EnqueteOut)
def planifier_synchro(
    donnees: Planification,
    membre: Membre = Depends(responsable_des_regles),
    db: Session = Depends(get_db),
):
    enquete = membre.enquete
    regles.verifier_modifiable(enquete)
    enquete.synchro_intervalle_minutes = donnees.intervalle_minutes
    db.commit()
    return enquete
