# backend/app/services/variables.py
"""Variables d'une enquête, telles que la source les décrit."""

from sqlalchemy.orm import Session

from app.models.donnees import ModaliteEnquete, VariableEnquete
from app.models.enquetes import Enquete


def lister_variables(db: Session, enquete_id: int) -> list:
    return (
        db.query(VariableEnquete).filter(VariableEnquete.enquete_id == enquete_id)
        .order_by(VariableEnquete.id).all()
    )


def enregistrer_variables(db: Session, enquete: Enquete, variables_source: list) -> dict:
    """
    Ajoute et met à jour les variables sans toucher aux réglages (libellé, fonction,
    format, statuts). Une variable disparue est signalée, jamais effacée.
    L'appelant doit avoir verrouillé l'enquête.
    """
    existantes = {v.nom_source: v for v in lister_variables(db, enquete.id)}
    nouvelles, recues = [], set()
    for decrite in variables_source:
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
        variable.type = decrite.type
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
