# backend/app/services/variables.py
"""Variables d'une enquête, telles que la source les décrit."""

from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.connecteurs import VariableSource
from app.models.donnees import Fonction, ModaliteEnquete, TypeVariable, VariableEnquete
from app.models.enquetes import Enquete
from app.services.conversion import FORMAT_UNIX, FORMATS_COMPACTS, sans_caracteres_nuls


def lister_variables(db: Session, enquete_id: int) -> list:
    return (
        db.query(VariableEnquete).filter(VariableEnquete.enquete_id == enquete_id)
        .order_by(VariableEnquete.id).all()
    )


def variables_importantes(db: Session, enquete_id: int) -> list:
    """Celles choisies pour le haut d'une fiche, dans l'ordre choisi."""
    return (
        db.query(VariableEnquete)
        .filter(VariableEnquete.enquete_id == enquete_id, VariableEnquete.rang_fiche.isnot(None))
        .order_by(VariableEnquete.rang_fiche).all()
    )


def choisir_importantes(db: Session, enquete: Enquete, identifiants: list) -> list:
    """
    Remplace la liste. Ce n'est qu'un choix d'affichage : rien n'est recalculé.
    L'appelant doit avoir verrouillé l'enquête.
    """
    if len(set(identifiants)) != len(identifiants):
        raise HTTPException(status_code=400, detail="Une variable est présente deux fois.")
    variables = {v.id: v for v in lister_variables(db, enquete.id)}
    if not set(identifiants) <= set(variables):
        raise HTTPException(status_code=400, detail="Variable inconnue dans cette enquête.")
    for variable in variables.values():
        variable.rang_fiche = None
    for rang, identifiant in enumerate(identifiants):
        variables[identifiant].rang_fiche = rang
    db.flush()
    return variables_importantes(db, enquete.id)


def enregistrer_variables(db: Session, enquete: Enquete, variables_source: list) -> dict:
    """
    Ajoute et met à jour les variables sans toucher aux réglages (libellé, fonction,
    format, statuts). Une variable disparue est signalée, jamais effacée.
    L'appelant doit avoir verrouillé l'enquête.
    """
    existantes = {v.nom_source: v for v in lister_variables(db, enquete.id)}
    nouvelles, recues = [], set()
    for ordre, decrite in enumerate(variables_source):
        decrite = VariableSource(**sans_caracteres_nuls(vars(decrite)))
        recues.add(decrite.nom)
        variable = existantes.get(decrite.nom)
        if not variable:
            variable = VariableEnquete(
                enquete_id=enquete.id, nom_source=decrite.nom, libelle=decrite.libelle,
                type=decrite.type,
            )
            db.add(variable)
            existantes[decrite.nom] = variable
            nouvelles.append(decrite.nom)
        variable.ordre = ordre
        variable.type = decrite.type
        variable.repetee = decrite.repetee
        variable.absente_de_la_source = False
        _enregistrer_modalites(variable, decrite.modalites)

    for nom, variable in existantes.items():
        if nom not in recues:
            variable.absente_de_la_source = True
    db.flush()
    return {
        "importees": len(recues),
        "nouvelles": nouvelles,
        "absentes": sorted(set(existantes) - recues),
    }


def _enregistrer_modalites(variable: VariableEnquete, modalites: list):
    existantes = {m.valeur: m for m in variable.modalites}
    for ordre, (valeur, libelle) in enumerate(modalites):
        modalite = existantes.get(valeur)
        if not modalite:
            modalite = existantes[valeur] = ModaliteEnquete(valeur=valeur)
            variable.modalites.append(modalite)
        modalite.libelle = libelle
        modalite.ordre = ordre


FONCTIONS_AVEC_FORMAT = {Fonction.date.value, Fonction.debut.value, Fonction.fin.value}
TYPES_AVEC_FORMAT = {TypeVariable.date.value, TypeVariable.heure.value}


def regler_variable(db: Session, variable: VariableEnquete, changements: dict):
    """changements : libelle, fonction, format_date, valeurs_statut (None efface)."""
    fonction = changements.get("fonction", variable.fonction)
    fonction = fonction.value if isinstance(fonction, Fonction) else fonction

    if fonction and fonction != variable.fonction:
        if variable.repetee:
            raise HTTPException(
                status_code=400,
                detail="Une variable répétée ne peut pas avoir de fonction.",
            )
        autre = db.query(VariableEnquete).filter_by(
            enquete_id=variable.enquete_id, fonction=fonction
        ).first()
        if autre:
            raise HTTPException(
                status_code=409,
                detail=f"La fonction « {fonction} » est déjà portée par « {autre.nom_source} ».",
            )

    format_date = changements.get("format_date", variable.format_date)
    # La fonction l'emporte ; sinon c'est le type qui dit comment lire.
    genre = fonction if fonction in FONCTIONS_AVEC_FORMAT else variable.type
    if genre not in FONCTIONS_AVEC_FORMAT | TYPES_AVEC_FORMAT:
        if changements.get("format_date"):
            raise HTTPException(status_code=400, detail="Un format ne concerne que les dates.")
        format_date = None
    elif format_date and not _format_valide(format_date, genre):
        raise HTTPException(status_code=400, detail="Format de date invalide.")

    valeurs_statut = changements.get("valeurs_statut", variable.valeurs_statut)
    if fonction != Fonction.statut.value:
        if changements.get("valeurs_statut"):
            raise HTTPException(status_code=400, detail="Ces valeurs concernent la fonction statut.")
        valeurs_statut = None

    if changements.get("libelle"):
        variable.libelle = changements["libelle"]
    variable.fonction = fonction
    variable.format_date = format_date
    variable.valeurs_statut = valeurs_statut
    db.flush()


def _format_valide(format_date: str, genre: str) -> bool:
    """genre : une fonction (date, debut, fin) ou un type (date, heure)."""
    if format_date == FORMAT_UNIX:
        return genre in (Fonction.debut.value, Fonction.fin.value)
    if format_date in FORMATS_COMPACTS:
        return genre in (Fonction.debut.value, Fonction.fin.value, TypeVariable.heure.value)
    exemple = datetime(2026, 12, 31, 23, 59, 58, tzinfo=timezone.utc)
    try:
        lu = datetime.strptime(exemple.strftime(format_date), format_date)
    except ValueError:
        return False
    if genre == Fonction.date.value:
        return lu.date() == exemple.date()
    avec_annee = "%Y" in format_date or "%y" in format_date
    return (lu.hour, lu.minute) == (23, 59) and (not avec_annee or lu.date() == exemple.date())
