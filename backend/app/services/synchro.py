# backend/app/services/synchro.py
"""Synchronisation d'une enquête (ARCHITECTURE.md, section 7)."""

import json
from collections import Counter

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.connecteurs import ErreurSource, creer_connecteur, message_sans_source
from app.models.donnees import EtatSynchro, Soumission, Synchro
from app.models.enquetes import Enquete, Membre, StatutEnquete
from app.services.conversion import convertir
from app.services.enquetes import verrouiller_enquete
from app.services.variables import enregistrer_variables, lister_variables


def executer(db: Session, synchro_id: int):
    """
    Traite une demande prise en charge. La source est lue en entier avant toute
    écriture, puis tout est appliqué dans une seule transaction.
    """
    enquete_id = db.get(Synchro, synchro_id).enquete_id
    try:
        enquete = db.get(Enquete, enquete_id)
        _verifier_active(enquete)
        connecteur = creer_connecteur(enquete)
        # Pas de transaction ouverte pendant la lecture, qui peut être longue.
        db.commit()
        variables = connecteur.lister_variables()
        lignes = _lire(connecteur)

        enquete = verrouiller_enquete(db, enquete_id)
        _verifier_active(enquete)
        synchro = db.get(Synchro, synchro_id)
        _appliquer(db, enquete, synchro, variables, lignes)
        synchro.etat = EtatSynchro.reussie
        synchro.fin = func.clock_timestamp()
        db.commit()
    except Exception as erreur:
        db.rollback()
        synchro = db.get(Synchro, synchro_id)
        synchro.etat = EtatSynchro.echec
        synchro.fin = func.clock_timestamp()
        synchro.erreur = message_sans_source(db.get(Enquete, enquete_id), erreur)
        db.commit()


def _verifier_active(enquete: Enquete):
    if enquete.statut != StatutEnquete.active:
        raise ErreurSource("L'enquête n'est pas active.")


def _lire(connecteur) -> dict:
    """{id_source: réponses}. Les répétitions identiques ne comptent qu'une fois."""
    lignes, empreintes = {}, {}
    for lot in connecteur.lire_soumissions():
        for soumission in lot:
            id_source = str(soumission.id_source or "").strip()
            if not id_source:
                raise ErreurSource("La source renvoie une soumission sans identifiant.")
            try:
                empreinte = json.dumps(soumission.reponses, sort_keys=True, allow_nan=False)
            except (TypeError, ValueError):
                raise ErreurSource(f"La soumission « {id_source} » est illisible.") from None
            if empreintes.setdefault(id_source, empreinte) != empreinte:
                # Jamais les réponses dans le message : seulement l'identifiant.
                raise ErreurSource(
                    f"La soumission « {id_source} » est renvoyée deux fois "
                    "avec un contenu différent."
                )
            lignes[id_source] = json.loads(empreinte)
    return lignes


def _appliquer(db: Session, enquete, synchro, variables_source: list, lignes: dict):
    existantes = {
        s.id_source: s for s in db.query(Soumission).filter(Soumission.enquete_id == enquete.id)
    }
    if not lignes and any(s.supprimee_le is None for s in existantes.values()):
        raise ErreurSource(
            "La source ne renvoie aucune soumission alors que l'enquête en contient."
        )

    enregistrer_variables(db, enquete, variables_source)
    variables = lister_variables(db, enquete.id)
    codes = dict(
        db.query(Membre.code_agent, Membre.id)
        .filter(Membre.enquete_id == enquete.id, Membre.code_agent.isnot(None))
    )
    compteurs = Counter()

    for id_source, reponses in lignes.items():
        conversion = convertir(reponses, variables, enquete.fuseau_horaire)
        colonnes = conversion.colonnes
        soumission = existantes.get(id_source)
        if not soumission:
            soumission = Soumission(enquete_id=enquete.id, id_source=id_source)
            db.add(soumission)
            compteurs["ajoutees"] += 1
        elif soumission.reponses != reponses or soumission.supprimee_le:
            compteurs["modifiees"] += 1
        soumission.reponses = reponses
        soumission.supprimee_le = None
        soumission.membre_id = codes.get(colonnes["code_agent"])
        for nom, valeur in colonnes.items():
            setattr(soumission, nom, valeur)

        if colonnes["code_agent"] and colonnes["code_agent"] not in codes:
            compteurs["codes_inconnus"] += 1
        compteurs["statuts_non_declares"] += "statut_non_declare" in conversion.anomalies
        compteurs["dates_illisibles"] += "date_illisible" in conversion.anomalies
        compteurs["gps_illisibles"] += "gps_illisible" in conversion.anomalies

    for id_source, soumission in existantes.items():
        if id_source not in lignes and soumission.supprimee_le is None:
            soumission.supprimee_le = func.now()
            compteurs["supprimees"] += 1

    synchro.lues = len(lignes)
    for nom in [
        "ajoutees", "modifiees", "supprimees", "statuts_non_declares",
        "codes_inconnus", "dates_illisibles", "gps_illisibles",
    ]:
        setattr(synchro, nom, compteurs[nom])
