# backend/app/services/fiches.py
"""Les réponses d'une soumission avec leurs libellés, pour l'affichage d'une fiche."""

from sqlalchemy.orm import Session, selectinload

from app.models.donnees import Soumission, VariableEnquete
from app.services.conditions import code_comparable


def _vide(valeur) -> bool:
    if isinstance(valeur, list):
        return all(_vide(element) for element in valeur)
    return valeur is None or valeur == ""


def _entree(variable: VariableEnquete, valeur) -> dict:
    exacts = {m.valeur: m.libelle for m in variable.modalites}
    comparables = {}
    for modalite in variable.modalites:
        comparables.setdefault(code_comparable(modalite.valeur), modalite.libelle)

    def libelle(brut):
        if isinstance(brut, list):
            return [libelle(element) for element in brut]
        code = code_comparable(brut)
        if code is None:
            return None
        texte = str(brut).strip()
        return exacts[texte] if texte in exacts else comparables.get(code)

    return {
        "nom": variable.nom_source,
        "libelle": variable.libelle,
        "type": variable.type,
        "repetee": variable.repetee,
        "disparue": variable.absente_de_la_source,
        "valeur": None if _vide(valeur) else valeur,
        "modalite": None if _vide(valeur) else libelle(valeur),
    }


def composer(db: Session, soumission: Soumission):
    """
    (importantes, fiche). Importantes : les variables choisies, même sans réponse.
    Fiche : les questions répondues, dans l'ordre du questionnaire, puis celles des
    variables disparues de la source.
    """
    variables = (
        db.query(VariableEnquete)
        .options(selectinload(VariableEnquete.modalites))
        .filter(VariableEnquete.enquete_id == soumission.enquete_id)
        .order_by(VariableEnquete.absente_de_la_source, VariableEnquete.ordre, VariableEnquete.id)
        .all()
    )
    reponses = soumission.reponses
    choisies = sorted(
        (v for v in variables if v.rang_fiche is not None and not v.absente_de_la_source),
        key=lambda v: v.rang_fiche,
    )
    importantes = [_entree(v, reponses.get(v.nom_source)) for v in choisies]
    fiche = [
        _entree(v, reponses[v.nom_source])
        for v in variables if not _vide(reponses.get(v.nom_source))
    ]
    return importantes, fiche
