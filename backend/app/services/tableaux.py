# backend/app/services/tableaux.py
"""Ce que les pages affichent sur les fiches visibles : agents par jour et carte."""

from collections import defaultdict
from datetime import date, timedelta

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.donnees import Soumission, Validite
from app.models.enquetes import Droit, Membre, Niveau
from app.models.users import User
from app.services.enquetes import descendants
from app.services.evaluations import filtrees, jour_sql

JOURS_MAX = 31


def _compte() -> dict:
    return {"total": 0, "a_evaluer": 0}


def _ajouter(compte: dict, total: int, a_evaluer: int):
    compte["total"] += total
    compte["a_evaluer"] += a_evaluer


def _bilan(par_jour: dict, jours: list) -> dict:
    """Totaux et détail de chaque jour de la période, zéros compris."""
    bilan = _compte()
    bilan["jours"] = []
    for jour in jours:
        compte = par_jour.get(jour, _compte())
        _ajouter(bilan, compte["total"], compte["a_evaluer"])
        bilan["jours"].append({"jour": jour, **compte})
    return bilan


def agents_par_jour(db: Session, moi: Membre, du: date, au: date) -> dict:
    """
    Fiches non supprimées, chaque membre pour les siennes. Sont listés les membres
    visibles qui collectent, et tout membre visible qui a des fiches sur la période.
    """
    if au < du:
        raise HTTPException(status_code=400, detail="La fin précède le début.")
    if (au - du).days >= JOURS_MAX:
        raise HTTPException(status_code=400, detail=f"{JOURS_MAX} jours au maximum.")
    jours = [du + timedelta(days=n) for n in range((au - du).days + 1)]

    jour = jour_sql(moi).label("jour")
    comptes = (
        func.count(), func.count().filter(Soumission.validite == Validite.a_evaluer),
    )
    presentes = filtrees(db, moi).filter(Soumission.supprimee_le.is_(None))
    lignes = (
        presentes.filter(jour_sql(moi) >= du, jour_sql(moi) <= au)
        .with_entities(Soumission.membre_id, jour, *comptes)
        .group_by(Soumission.membre_id, jour).all()
    )
    par_membre = defaultdict(dict)
    par_jour = defaultdict(_compte)
    for membre_id, date_jour, total, a_evaluer in lignes:
        par_membre[membre_id][date_jour] = {"total": total, "a_evaluer": a_evaluer}
        if membre_id:
            _ajouter(par_jour[date_jour], total, a_evaluer)

    tous = db.query(Membre).filter(Membre.enquete_id == moi.enquete_id).all()
    visibles = (
        {m.id for m in tous} if moi.niveau.position == 1
        else descendants(tous, moi.id) | {moi.id}
    )
    fiches_membres = (
        db.query(Membre, User.username, Niveau.droits)
        .join(User, User.id == Membre.user_id).join(Niveau, Niveau.id == Membre.niveau_id)
        .filter(Membre.id.in_(visibles)).order_by(User.username).all()
    )
    membres = [
        {
            "membre_id": m.id, "agent": username, "retire": m.retire_le is not None,
            **_bilan(par_membre.get(m.id, {}), jours),
        }
        for m, username, droits in fiches_membres
        if m.id in par_membre
        or (m.retire_le is None and Droit.collecter.value in droits)
    ]

    sans_date = presentes.filter(jour_sql(moi).is_(None)).with_entities(*comptes).one()
    return {
        "du": du, "au": au, "membres": membres,
        # Totaux des membres ; les fiches sans membre ou sans date sont à part.
        **_bilan(par_jour, jours),
        "sans_membre": _bilan(par_membre.get(None, {}), jours)
        if moi.niveau.position == 1 else None,
        "sans_date": {"total": sans_date[0], "a_evaluer": sans_date[1]},
    }
