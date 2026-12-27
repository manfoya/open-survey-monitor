# backend/app/services/tableaux.py
"""Ce que les pages affichent : agents par jour, carte et équipe."""

from collections import defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.controles import ZoneEnquete
from app.models.donnees import Soumission, Validite
from app.models.enquetes import Droit, Membre, Niveau
from app.models.users import User
from app.services.controles import Zonage
from app.services.enquetes import descendants, membres_visibles
from app.services.evaluations import (
    EtatFiche, Filtres, condition_etat, etat_de, filtrees, jour_sql, noms_des_membres,
)

JOURS_MAX = 31
POINTS_MAX = 5000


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
        db.query(Membre, User.username, Niveau)
        .join(User, User.id == Membre.user_id).join(Niveau, Niveau.id == Membre.niveau_id)
        .filter(Membre.id.in_(visibles)).order_by(User.username).all()
    )
    membres = [
        {
            "membre_id": m.id, "agent": username, "retire": m.retire_le is not None,
            **_bilan(par_membre.get(m.id, {}), jours),
        }
        for m, username, niveau in fiches_membres
        if m.id in par_membre or (
            # Le niveau 1 a tous les droits sans forcément collecter.
            m.retire_le is None and niveau.position != 1
            and Droit.collecter.value in niveau.droits
        )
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


def agents(db: Session, moi: Membre) -> list:
    """
    Pour le filtre par agent : les membres visibles actifs, et ceux retirés qui ont des
    fiches.
    """
    tous = db.query(Membre).filter(Membre.enquete_id == moi.enquete_id).all()
    visibles = (
        {m.id for m in tous} if moi.niveau.position == 1
        else descendants(tous, moi.id) | {moi.id}
    )
    avec_fiches = {
        ligne.membre_id
        for ligne in filtrees(db, moi).filter(Soumission.supprimee_le.is_(None))
        .with_entities(Soumission.membre_id).distinct()
    }
    noms = noms_des_membres(db, visibles)
    liste = [
        {
            "membre_id": m.id, "agent": noms[m.id], "retire": m.retire_le is not None,
            "a_une_equipe": bool(descendants(tous, m.id)),
        }
        for m in tous
        if m.id in visibles and (m.retire_le is None or m.id in avec_fiches)
    ]
    return sorted(liste, key=lambda a: a["agent"])


def equipe(db: Session, moi: Membre) -> list:
    """Moi et les personnes placées sous moi, avec leur zone du jour et leurs fiches."""
    membres = membres_visibles(db, moi)
    noms = {m.id: m.user.username for m in membres}
    fiches = dict(
        db.query(Soumission.membre_id, func.count())
        .filter(
            Soumission.enquete_id == moi.enquete_id,
            Soumission.supprimee_le.is_(None),
            Soumission.membre_id.in_(noms),
        )
        .group_by(Soumission.membre_id).all()
    )
    zonage = Zonage(db, moi.enquete_id)
    jour = datetime.now(ZoneInfo(moi.enquete.fuseau_horaire)).date()
    return [
        {
            "id": m.id, "username": noms[m.id], "est_actif": m.user.est_actif,
            "niveau_id": m.niveau_id, "chef_id": m.chef_id, "chef": noms.get(m.chef_id),
            "code_agent": m.code_agent,
            "zones": [
                {"id": z.id, "nom": z.nom}
                for z in sorted(zonage.zones(m.id, jour), key=lambda z: z.id)
            ],
            "fiches": fiches.get(m.id, 0),
        }
        for m in sorted(membres, key=lambda m: (m.niveau.position, m.user.username))
    ]


def fiches_recalculees(db: Session, enquete_id: int) -> int:
    return db.query(Soumission).filter(
        Soumission.enquete_id == enquete_id, Soumission.supprimee_le.is_(None)
    ).count()


def zones_carte(db: Session, moi: Membre, du: date = None, au: date = None) -> list:
    """
    Le niveau 1 voit toutes les zones. Les autres, celles qui s'appliquent à eux et aux
    personnes placées sous eux, héritées d'un chef comprises, un jour au moins de la
    période (sans période : quel que soit le jour).
    """
    if du and au and au < du:
        raise HTTPException(status_code=400, detail="La fin précède le début.")
    toutes = db.query(ZoneEnquete).filter_by(enquete_id=moi.enquete_id).order_by(ZoneEnquete.id)
    if moi.niveau.position == 1:
        return toutes.all()
    tous = db.query(Membre).filter(Membre.enquete_id == moi.enquete_id).all()
    visibles = descendants(tous, moi.id) | {moi.id}
    zonage = Zonage(db, moi.enquete_id)

    # Les zones ne changent qu'au début et au lendemain de la fin d'une affectation.
    premier, dernier = du or date.min, au or date.max
    jours = {premier}
    for periodes in zonage.affectations.values():
        for debut, fin, _ in periodes:
            if debut and premier < debut <= dernier:
                jours.add(debut)
            if fin and premier <= fin < dernier:
                jours.add(fin + timedelta(days=1))

    utiles = {
        zone.id for membre in visibles for jour in jours for zone in zonage.zones(membre, jour)
    }
    return [zone for zone in toutes if zone.id in utiles]


def points(db: Session, moi: Membre, filtres: Filtres, etat: EtatFiche = None) -> dict:
    """
    Les fiches non supprimées à placer sur la carte, et à part celles sans position.
    Seules les colonnes utiles sont lues, jamais les réponses.
    """
    requete = filtrees(db, moi, filtres).filter(Soumission.supprimee_le.is_(None))
    if etat:
        requete = requete.filter(condition_etat(etat))
    localisee = Soumission.latitude.isnot(None) & Soumission.longitude.isnot(None)

    def lire(condition):
        lignes = (
            requete.filter(condition)
            .with_entities(
                Soumission.id, Soumission.latitude, Soumission.longitude,
                Soumission.statut, Soumission.validite, Soumission.membre_id,
            )
            .order_by(Soumission.id).limit(POINTS_MAX + 1).all()
        )
        return lignes[:POINTS_MAX], len(lignes) > POINTS_MAX

    places, coupe = lire(localisee)
    sans_position, sans_position_coupe = lire(~localisee)
    noms = noms_des_membres(db, {l.membre_id for l in places + sans_position})

    def fiche(ligne):
        return {
            "id": ligne.id, "etat": etat_de(ligne.statut, ligne.validite),
            "membre_id": ligne.membre_id, "agent": noms.get(ligne.membre_id),
        }

    return {
        "points": [
            {**fiche(l), "latitude": l.latitude, "longitude": l.longitude} for l in places
        ],
        "coupe": coupe,
        "sans_position": [fiche(l) for l in sans_position],
        "sans_position_coupe": sans_position_coupe,
    }
