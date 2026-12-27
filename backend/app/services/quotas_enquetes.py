# backend/app/services/quotas_enquetes.py
"""
Quotas d'une enquête, objectifs des membres et comptage à la demande. Aucun compteur
n'est stocké. L'appelant doit avoir verrouillé l'enquête avant toute écriture.
"""

from collections import Counter

from fastapi import HTTPException
from sqlalchemy.orm import Session, selectinload

from app.models.donnees import Soumission, Validite, VariableEnquete
from app.models.enquetes import Droit, Membre
from app.models.quotas_enquetes import ObjectifQuota, QuotaEnquete
from app.services.conditions import OPERATEURS, ConditionInvalide, compiler, decrire, valider
from app.services.conversion import sans_caracteres_nuls
from app.services.enquetes import descendants, verifier_modifiable


def _membres(db: Session, enquete_id: int) -> list:
    return (
        db.query(Membre).options(selectinload(Membre.user))
        .filter(Membre.enquete_id == enquete_id).all()
    )


def _places_sous(membres: list, moi: Membre) -> set:
    """Membres dont je fixe les objectifs : tous pour le niveau 1, moi compris."""
    if moi.niveau.position == 1:
        return {m.id for m in membres}
    return descendants(membres, moi.id)


def _variables(db: Session, enquete_id: int) -> list:
    return (
        db.query(VariableEnquete).options(selectinload(VariableEnquete.modalites))
        .filter(VariableEnquete.enquete_id == enquete_id).all()
    )


def lister(db: Session, moi: Membre, quota_id: int = None) -> list:
    """
    Les quotas avec, pour chacun, le comptage des soumissions que je vois, et les
    objectifs de moi-même et des personnes placées sous moi.
    """
    requete = db.query(QuotaEnquete).filter_by(enquete_id=moi.enquete_id)
    if quota_id is not None:
        requete = requete.filter_by(id=quota_id)
    quotas = requete.order_by(QuotaEnquete.id).all()
    if not quotas:
        return []

    membres = _membres(db, moi.enquete_id)
    par_id = {m.id: m for m in membres}
    sous_moi = _places_sous(membres, moi)
    visibles = sous_moi | {moi.id}

    soumissions = db.query(
        Soumission.membre_id, Soumission.validite, Soumission.reponses
    ).filter(
        Soumission.enquete_id == moi.enquete_id,
        Soumission.supprimee_le.is_(None),
        Soumission.validite.in_([Validite.valide, Validite.a_evaluer]),
    )
    if moi.niveau.position != 1:
        soumissions = soumissions.filter(Soumission.membre_id.in_(visibles))
    soumissions = soumissions.all()

    objectifs = db.query(ObjectifQuota).filter(
        ObjectifQuota.quota_id.in_([q.id for q in quotas]),
        ObjectifQuota.membre_id.in_(visibles),
    ).order_by(ObjectifQuota.membre_id).all()
    equipes = {
        membre_id: _equipe(membres, par_id[membre_id])
        for membre_id in {o.membre_id for o in objectifs}
    }

    variables = _variables(db, moi.enquete_id)
    a_des_objectifs_hors_de_portee = {
        ligne.quota_id for ligne in db.query(ObjectifQuota).filter(
            ObjectifQuota.quota_id.in_([q.id for q in quotas]),
            ObjectifQuota.membre_id.notin_(sous_moi),
        )
    }
    gere = moi.niveau.position == 1 or Droit.gerer_quotas.value in moi.niveau.droits
    resultats = []
    for quota in quotas:
        predicat, signalements = compiler(
            quota.definition, variables, moi.enquete.fuseau_horaire
        )
        nombres = Counter(
            (ligne.membre_id, ligne.validite) for ligne in soumissions
            if predicat(ligne.reponses)
        )
        resultats.append({
            "id": quota.id, "description": quota.description,
            "definition": quota.definition, "est_actif": quota.est_actif,
            "createur_id": quota.createur_id, "signalements": signalements,
            "condition": decrire(quota.definition, variables),
            "modifiable": gere and _createur_dans_ma_ligne(membres, moi, quota)
            and quota.id not in a_des_objectifs_hors_de_portee,
            "realises": _total(nombres, Validite.valide),
            "a_evaluer": _total(nombres, Validite.a_evaluer),
            "objectifs": [
                _objectif(o, par_id[o.membre_id], equipes[o.membre_id], nombres)
                for o in objectifs if o.quota_id == quota.id
            ],
        })
    return resultats


def _createur_dans_ma_ligne(membres: list, moi: Membre, quota) -> bool:
    return moi.niveau.position == 1 or quota.createur_id in (
        descendants(membres, moi.id) | {moi.id}
    )


def variables_de_quota(db: Session, enquete_id: int) -> list:
    """Celles sur lesquelles on peut écrire une condition, dans l'ordre du questionnaire."""
    return [
        {
            "nom_source": v.nom_source, "libelle": v.libelle, "type": v.type,
            "operateurs": sorted(OPERATEURS.get(v.type, ())),
            "modalites": [{"valeur": m.valeur, "libelle": m.libelle} for m in v.modalites],
        }
        for v in sorted(_variables(db, enquete_id), key=lambda v: (v.ordre or 0, v.id))
        if not v.absente_de_la_source and not v.repetee
    ]


def _equipe(membres: list, membre: Membre):
    """
    Membres dont les soumissions comptent pour son objectif. None : toute l'enquête,
    soumissions sans membre comprises, pour le responsable principal en place.
    """
    if membre.niveau.position == 1 and membre.retire_le is None:
        return None
    return descendants(membres, membre.id) | {membre.id}


def _total(nombres: Counter, validite: Validite) -> int:
    return sum(n for (_, v), n in nombres.items() if v == validite)


def _objectif(objectif, membre: Membre, equipe: set, nombres: Counter) -> dict:
    def compter(validite):
        if equipe is None:
            return _total(nombres, validite)
        return sum(nombres[(i, validite)] for i in equipe)

    realises = compter(Validite.valide)
    return {
        "membre_id": membre.id, "username": membre.user.username,
        "retire": membre.retire_le is not None, "cible": objectif.cible,
        "realises": realises,
        "a_evaluer": compter(Validite.a_evaluer),
        "taux": round(realises * 100 / objectif.cible, 1) if objectif.cible else None,
    }


def _lire(db: Session, enquete_id: int, quota_id: int) -> QuotaEnquete:
    quota = db.query(QuotaEnquete).filter_by(id=quota_id, enquete_id=enquete_id).first()
    if not quota:
        raise HTTPException(status_code=404, detail="Quota introuvable")
    return quota


def _valider(db: Session, moi: Membre, definition: dict) -> dict:
    try:
        return valider(
            definition, _variables(db, moi.enquete_id), moi.enquete.fuseau_horaire
        )
    except ConditionInvalide as erreur:
        raise HTTPException(status_code=422, detail=str(erreur))


def creer(db: Session, moi: Membre, description: str, definition: dict) -> QuotaEnquete:
    verifier_modifiable(moi.enquete)
    quota = QuotaEnquete(
        enquete_id=moi.enquete_id, description=sans_caracteres_nuls(description),
        definition=_valider(db, moi, definition), createur_id=moi.id,
    )
    db.add(quota)
    db.flush()
    return quota


def modifier(db: Session, moi: Membre, quota_id: int, changements: dict) -> QuotaEnquete:
    """changements : description, definition, est_actif."""
    verifier_modifiable(moi.enquete)
    quota = _lire(db, moi.enquete_id, quota_id)
    membres = _membres(db, moi.enquete_id)
    if not _createur_dans_ma_ligne(membres, moi, quota):
        raise HTTPException(
            status_code=403,
            detail="Ce quota n'est modifié que par son créateur, une personne placée "
                   "au-dessus de lui ou le niveau 1.",
        )
    concernes = {
        o.membre_id for o in db.query(ObjectifQuota.membre_id).filter_by(quota_id=quota.id)
    }
    if not concernes <= _places_sous(membres, moi):
        raise HTTPException(
            status_code=403,
            detail="Ce quota a des objectifs pour des personnes qui ne sont pas placées "
                   "sous vous.",
        )
    if changements.get("description") is not None:
        quota.description = sans_caracteres_nuls(changements["description"])
    if changements.get("definition") is not None:
        quota.definition = _valider(db, moi, changements["definition"])
    if changements.get("est_actif") is not None:
        quota.est_actif = changements["est_actif"]
    db.flush()
    return quota


def _cible(db: Session, moi: Membre, membre_id: int) -> Membre:
    """Le membre dont je peux fixer ou supprimer les objectifs."""
    membres = _membres(db, moi.enquete_id)
    membre = next((m for m in membres if m.id == membre_id), None)
    if not membre or membre_id not in _places_sous(membres, moi):
        if membre_id == moi.id:
            raise HTTPException(
                status_code=403, detail="Votre objectif est fixé par une personne placée au-dessus."
            )
        raise HTTPException(status_code=404, detail="Membre introuvable")
    return membre


def fixer_objectif(db: Session, moi: Membre, quota_id: int, membre_id: int, cible: int):
    verifier_modifiable(moi.enquete)
    quota = _lire(db, moi.enquete_id, quota_id)
    membre = _cible(db, moi, membre_id)
    objectif = db.query(ObjectifQuota).filter_by(quota_id=quota.id, membre_id=membre_id).first()
    if not objectif:
        if membre.retire_le is not None:
            raise HTTPException(status_code=409, detail="Ce membre est retiré.")
        objectif = ObjectifQuota(
            enquete_id=moi.enquete_id, quota_id=quota.id, membre_id=membre_id
        )
        db.add(objectif)
    objectif.cible = cible
    db.flush()


def supprimer_objectif(db: Session, moi: Membre, quota_id: int, membre_id: int):
    verifier_modifiable(moi.enquete)
    quota = _lire(db, moi.enquete_id, quota_id)
    _cible(db, moi, membre_id)
    objectif = db.query(ObjectifQuota).filter_by(quota_id=quota.id, membre_id=membre_id).first()
    if not objectif:
        raise HTTPException(status_code=404, detail="Objectif introuvable")
    db.delete(objectif)
    db.flush()
