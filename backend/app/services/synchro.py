# backend/app/services/synchro.py
"""Synchronisation d'une enquête (ARCHITECTURE.md, section 7)."""

import json
from collections import Counter
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.connecteurs import ErreurSource, creer_connecteur, message_sans_source
from app.models.donnees import EtatSynchro, OrigineSynchro, Soumission, Synchro
from app.models.enquetes import Enquete, Membre, StatutEnquete
from app.services.controles import recalculer
from app.services.conversion import convertir, sans_caracteres_nuls
from app.services.enquetes import verrouiller_enquete
from app.services.variables import enregistrer_variables, lister_variables


# Au-delà de ces deux seuils à la fois, les suppressions doivent être acceptées.
SEUIL_SUPPRESSIONS = 10
SEUIL_SUPPRESSIONS_POUR_CENT = 10
# Au-delà de ces deux seuils à la fois, les questionnaires illisibles font échouer la synchro.
SEUIL_ILLISIBLES = 10
SEUIL_ILLISIBLES_POUR_CENT = 10
ILLISIBLES_NOTES = 20


class SuppressionsRefusees(ErreurSource):
    def __init__(self, nombre: int, presentes: int):
        self.nombre = nombre
        super().__init__(
            f"La synchro supprimerait {nombre} soumissions sur {presentes} présentes. "
            f"Rien n'a été modifié. Pour confirmer, relancez en acceptant {nombre} suppressions."
        )


def executer(db: Session, synchro_id: int):
    """
    Traite une demande prise en charge. La source est lue en entier avant toute
    écriture, puis tout est appliqué dans une seule transaction.
    """
    enquete_id = db.get(Synchro, synchro_id).enquete_id
    illisibles = {}
    try:
        enquete = db.get(Enquete, enquete_id)
        _verifier_active(enquete)
        connecteur = creer_connecteur(enquete)
        # Pas de transaction ouverte pendant la lecture, qui peut être longue.
        db.commit()
        variables = connecteur.lister_variables()
        lignes, nettoyees, illisibles = _lire(connecteur)

        enquete = verrouiller_enquete(db, enquete_id)
        _verifier_active(enquete)
        synchro = db.get(Synchro, synchro_id)
        _noter_illisibles(synchro, enquete, illisibles)
        _appliquer(db, enquete, synchro, variables, lignes, illisibles)
        synchro.caracteres_nuls = len(nettoyees)
        synchro.etat = EtatSynchro.reussie
        synchro.fin = func.clock_timestamp()
        db.commit()
    except Exception as erreur:
        db.rollback()
        synchro = db.get(Synchro, synchro_id)
        synchro.etat = EtatSynchro.echec
        synchro.fin = func.clock_timestamp()
        enquete = db.get(Enquete, enquete_id)
        synchro.erreur = message_sans_source(enquete, erreur)
        _noter_illisibles(synchro, enquete, illisibles)
        if isinstance(erreur, SuppressionsRefusees):
            synchro.suppressions_refusees = erreur.nombre
        db.commit()


def _verifier_active(enquete: Enquete):
    if enquete.statut != StatutEnquete.active:
        raise ErreurSource("L'enquête n'est pas active.")


def _noter_illisibles(synchro, enquete, illisibles: dict):
    synchro.illisibles = len(illisibles)
    synchro.fiches_illisibles = [
        {"id_source": i, "raison": message_sans_source(enquete, ErreurSource(raison))}
        for i, raison in list(illisibles.items())[:ILLISIBLES_NOTES]
    ]


def _lire(connecteur):
    """
    Renvoie {id_source: (réponses, partielle)}, les identifiants dont des caractères
    nuls ont été retirés, et {id_source: raison} pour les questionnaires illisibles.
    Les répétitions identiques ne comptent qu'une fois.
    """
    lignes, empreintes, nettoyees, illisibles = {}, {}, set(), {}
    for lot in connecteur.lire_soumissions():
        for soumission in lot:
            brut = str(soumission.id_source or "")
            id_source = sans_caracteres_nuls(brut).strip()
            if not id_source:
                raise ErreurSource("La source renvoie une soumission sans identifiant.")
            raison, contenu = soumission.illisible, None
            if not raison:
                try:
                    reponses = sans_caracteres_nuls(soumission.reponses)
                    empreinte = json.dumps(reponses, sort_keys=True, allow_nan=False)
                    contenu = (empreinte, bool(soumission.partielle))
                except (TypeError, ValueError):
                    raison = "une réponse ne peut pas être enregistrée"
            if empreintes.setdefault(id_source, contenu) != contenu:
                # Jamais les réponses dans le message : seulement l'identifiant.
                raise ErreurSource(
                    f"La soumission « {id_source} » est renvoyée deux fois "
                    "avec un contenu différent."
                )
            if raison:
                illisibles.setdefault(id_source, sans_caracteres_nuls(raison))
                continue
            lignes[id_source] = json.loads(empreinte), contenu[1]
            if id_source != brut.strip() or reponses != soumission.reponses:
                nettoyees.add(id_source)
    return lignes, nettoyees, illisibles


def _appliquer(
    db: Session, enquete, synchro, variables_source: list, lignes: dict, illisibles: dict
):
    existantes = {
        s.id_source: s for s in db.query(Soumission).filter(Soumission.enquete_id == enquete.id)
    }
    total = len(lignes) + len(illisibles)
    if (
        len(illisibles) >= SEUIL_ILLISIBLES
        and len(illisibles) * 100 > total * SEUIL_ILLISIBLES_POUR_CENT
    ):
        raise ErreurSource(
            f"{len(illisibles)} questionnaires sur {total} sont illisibles : "
            "rien n'a été modifié."
        )
    if not total and any(s.supprimee_le is None for s in existantes.values()):
        raise ErreurSource(
            "La source ne renvoie aucune soumission alors que l'enquête en contient."
        )

    # Illisible ne veut pas dire disparu.
    recus = lignes.keys() | illisibles.keys()
    _verifier_suppressions(synchro, existantes, recus)

    enregistrer_variables(db, enquete, variables_source)
    variables = lister_variables(db, enquete.id)
    codes = dict(
        db.query(Membre.code_agent, Membre.id)
        .filter(Membre.enquete_id == enquete.id, Membre.code_agent.isnot(None))
    )
    compteurs = Counter()

    for id_source, (reponses, partielle) in lignes.items():
        conversion = convertir(reponses, variables, enquete.fuseau_horaire, partielle)
        colonnes = conversion.colonnes
        soumission = existantes.get(id_source)
        if not soumission:
            soumission = Soumission(enquete_id=enquete.id, id_source=id_source)
            db.add(soumission)
            compteurs["ajoutees"] += 1
        elif (
            soumission.reponses != reponses or soumission.partielle != partielle
            or soumission.supprimee_le
        ):
            compteurs["modifiees"] += 1
        soumission.reponses = reponses
        soumission.partielle = partielle
        soumission.supprimee_le = None
        soumission.membre_id = codes.get(colonnes["code_agent"])
        for nom, valeur in colonnes.items():
            setattr(soumission, nom, valeur)

        if colonnes["code_agent"] and colonnes["code_agent"] not in codes:
            compteurs["codes_inconnus"] += 1
        compteurs["statuts_non_declares"] += "statut_non_declare" in conversion.anomalies
        compteurs["dates_illisibles"] += "date_illisible" in conversion.anomalies
        compteurs["gps_illisibles"] += "gps_illisible" in conversion.anomalies

    # L'ancienne version est gardée telle quelle ; sans elle, rien n'est créé.
    for id_source in illisibles:
        soumission = existantes.get(id_source)
        if soumission and soumission.supprimee_le:
            soumission.supprimee_le = None
            compteurs["modifiees"] += 1

    for id_source, soumission in existantes.items():
        if id_source not in recus and soumission.supprimee_le is None:
            soumission.supprimee_le = func.now()
            compteurs["supprimees"] += 1

    recalculer(db, enquete.id)

    synchro.lues = total
    for nom in [
        "ajoutees", "modifiees", "supprimees", "statuts_non_declares",
        "codes_inconnus", "dates_illisibles", "gps_illisibles",
    ]:
        setattr(synchro, nom, compteurs[nom])


def _verifier_suppressions(synchro, existantes: dict, recus):
    presentes = [i for i, s in existantes.items() if s.supprimee_le is None]
    disparues = sum(1 for i in presentes if i not in recus)
    if (
        disparues >= SEUIL_SUPPRESSIONS
        and disparues * 100 > len(presentes) * SEUIL_SUPPRESSIONS_POUR_CENT
        and disparues > (synchro.suppressions_acceptees or 0)
    ):
        raise SuppressionsRefusees(disparues, len(presentes))


ETATS_ACTIFS = [EtatSynchro.en_attente, EtatSynchro.en_cours]


def _synchro_active(db: Session, enquete_id: int) -> bool:
    return db.query(Synchro.id).filter(
        Synchro.enquete_id == enquete_id, Synchro.etat.in_(ETATS_ACTIFS)
    ).first() is not None


def demander(
    db: Session, enquete: Enquete, user_id: int, suppressions_acceptees: int = None
) -> Synchro:
    """Le bouton. L'appelant doit avoir verrouillé l'enquête."""
    if enquete.statut != StatutEnquete.active:
        raise HTTPException(status_code=409, detail="Seule une enquête active est synchronisée.")
    if _synchro_active(db, enquete.id):
        raise HTTPException(status_code=409, detail="Une synchro est déjà en attente ou en cours.")
    synchro = Synchro(
        enquete_id=enquete.id, origine=OrigineSynchro.manuelle, demandee_par=user_id,
        suppressions_acceptees=suppressions_acceptees,
    )
    db.add(synchro)
    db.flush()
    return synchro


def dernieres_synchros(db: Session, enquete_id: int, limite: int = 50) -> list:
    return (
        db.query(Synchro).filter(Synchro.enquete_id == enquete_id)
        .order_by(Synchro.id.desc()).limit(limite).all()
    )


def avis(db: Session, enquete: Enquete) -> dict:
    """
    echec : la dernière synchro finie a échoué. retard : « aucune » si l'enquête planifiée
    n'a jamais eu de demande (le processus n'a peut-être jamais démarré), « retard » si
    aucune synchro n'est finie depuis plus de deux intervalles.
    """
    fin = func.coalesce(Synchro.fin, Synchro.demandee_le)
    derniere = (
        db.query(Synchro.etat, fin.label("fin"))
        .filter(
            Synchro.enquete_id == enquete.id,
            Synchro.etat.in_([EtatSynchro.reussie, EtatSynchro.echec]),
        )
        .order_by(fin.desc(), Synchro.id.desc())
        .first()
    )
    retard = None
    intervalle = enquete.synchro_intervalle_minutes
    if enquete.statut == StatutEnquete.active and intervalle:
        # Sans synchro finie, on compte depuis la première demande.
        depuis = derniere.fin if derniere else (
            db.query(func.min(Synchro.demandee_le))
            .filter(Synchro.enquete_id == enquete.id).scalar()
        )
        if depuis is None:
            retard = "aucune"
        elif depuis < datetime.now(timezone.utc) - 2 * timedelta(minutes=intervalle):
            retard = "retard"
    return {"echec": bool(derniere) and derniere.etat == EtatSynchro.echec, "retard": retard}


def planifier(db: Session):
    """Crée les demandes dues, comptées depuis la dernière demande quelle qu'elle soit."""
    ids = [
        ligne.id for ligne in db.query(Enquete.id).filter(
            Enquete.statut == StatutEnquete.active,
            Enquete.synchro_intervalle_minutes.isnot(None),
        ).order_by(Enquete.id)
    ]
    for enquete_id in ids:
        enquete = verrouiller_enquete(db, enquete_id)
        intervalle = enquete.synchro_intervalle_minutes
        if (
            enquete.statut == StatutEnquete.active and intervalle
            and not _synchro_active(db, enquete_id)
            and not db.query(Synchro.id).filter(
                Synchro.enquete_id == enquete_id,
                Synchro.demandee_le > func.now() - timedelta(minutes=intervalle),
            ).first()
        ):
            db.add(Synchro(enquete_id=enquete_id, origine=OrigineSynchro.planifiee))
        db.commit()


def prendre_en_charge(db: Session):
    """Passe la plus ancienne demande à en_cours et renvoie son identifiant."""
    synchro = (
        db.query(Synchro).filter(Synchro.etat == EtatSynchro.en_attente)
        .order_by(Synchro.id).with_for_update(skip_locked=True).first()
    )
    if not synchro:
        db.rollback()
        return None
    synchro.etat = EtatSynchro.en_cours
    synchro.debut = func.clock_timestamp()
    db.commit()
    return synchro.id


def marquer_interrompues(db: Session):
    """Ce qui est en cours alors que le processus ne travaille pas ne reprendra pas."""
    db.query(Synchro).filter(Synchro.etat == EtatSynchro.en_cours).update({
        Synchro.etat: EtatSynchro.echec,
        Synchro.fin: func.now(),
        Synchro.erreur: "Synchro interrompue par une erreur ou un redémarrage du processus.",
    }, synchronize_session=False)
    db.commit()
