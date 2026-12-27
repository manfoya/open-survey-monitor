# backend/app/services/zones.py
"""
Zones et affectations. Avec gerer_zones, on n'agit que sur les personnes placées
sous soi ; le niveau 1 agit sur tous, lui compris.
L'appelant doit avoir verrouillé l'enquête avant toute écriture.
"""

from collections import defaultdict

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.controles import AffectationZone, ZoneEnquete
from app.models.enquetes import Membre
from app.services.controles import recalculer
from app.services.enquetes import descendants, verifier_modifiable


def _tous_les_membres(db: Session, enquete_id: int) -> list:
    return db.query(Membre).filter(Membre.enquete_id == enquete_id).all()


def _sous(db: Session, acteur: Membre) -> set:
    """Membres sur lesquels l'acteur agit, retirés compris."""
    tous = _tous_les_membres(db, acteur.enquete_id)
    if acteur.niveau.position == 1:
        return {m.id for m in tous}
    return descendants(tous, acteur.id)


def lister_zones(db: Session, enquete_id: int) -> list:
    return db.query(ZoneEnquete).filter_by(enquete_id=enquete_id).order_by(ZoneEnquete.id).all()


def decrire_zones(db: Session, acteur: Membre) -> list:
    """Les zones, avec ce que la personne peut en faire : l'écriture le revérifie."""
    affectes = defaultdict(set)
    for ligne in db.query(AffectationZone).filter_by(enquete_id=acteur.enquete_id):
        affectes[ligne.zone_id].add(ligne.membre_id)
    sous = _sous(db, acteur)
    return [
        {
            "id": z.id, "nom": z.nom, "latitude": z.latitude, "longitude": z.longitude,
            "rayon_metres": z.rayon_metres,
            "modifiable": affectes[z.id] <= sous, "utilisee": bool(affectes[z.id]),
        }
        for z in lister_zones(db, acteur.enquete_id)
    ]


def _lire_zone(db: Session, enquete_id: int, zone_id: int) -> ZoneEnquete:
    zone = db.query(ZoneEnquete).filter_by(id=zone_id, enquete_id=enquete_id).first()
    if not zone:
        raise HTTPException(status_code=404, detail="Zone introuvable")
    return zone


def creer_zone(db: Session, acteur: Membre, champs: dict) -> ZoneEnquete:
    verifier_modifiable(acteur.enquete)
    zone = ZoneEnquete(enquete_id=acteur.enquete_id, **champs)
    db.add(zone)
    db.flush()
    return zone


def modifier_zone(db: Session, acteur: Membre, zone_id: int, changements: dict) -> ZoneEnquete:
    verifier_modifiable(acteur.enquete)
    zone = _lire_zone(db, acteur.enquete_id, zone_id)
    affectes = {
        a.membre_id for a in db.query(AffectationZone).filter_by(zone_id=zone.id)
    }
    if not affectes <= _sous(db, acteur):
        raise HTTPException(
            status_code=403,
            detail="Cette zone sert à des personnes qui ne sont pas placées sous vous.",
        )
    for nom, valeur in changements.items():
        if valeur is not None:
            setattr(zone, nom, valeur)
    recalculer(db, acteur.enquete_id)
    return zone


def supprimer_zone(db: Session, acteur: Membre, zone_id: int):
    verifier_modifiable(acteur.enquete)
    zone = _lire_zone(db, acteur.enquete_id, zone_id)
    if db.query(AffectationZone.id).filter_by(zone_id=zone.id).first():
        raise HTTPException(status_code=409, detail="Cette zone a des affectations.")
    db.delete(zone)
    db.flush()


def lister_affectations(db: Session, moi: Membre) -> list:
    """Les siennes et celles des personnes placées sous soi."""
    return (
        db.query(AffectationZone)
        .filter(
            AffectationZone.enquete_id == moi.enquete_id,
            AffectationZone.membre_id.in_(_sous(db, moi) | {moi.id}),
        )
        .order_by(AffectationZone.id).all()
    )


def _verifier_periode(affectation: AffectationZone):
    if (
        affectation.date_debut and affectation.date_fin
        and affectation.date_fin < affectation.date_debut
    ):
        raise HTTPException(status_code=400, detail="La fin précède le début.")


def affecter(db: Session, acteur: Membre, champs: dict) -> AffectationZone:
    verifier_modifiable(acteur.enquete)
    _lire_zone(db, acteur.enquete_id, champs["zone_id"])
    cible = db.query(Membre).filter_by(
        id=champs["membre_id"], enquete_id=acteur.enquete_id, retire_le=None
    ).first()
    if not cible or cible.id not in _sous(db, acteur):
        raise HTTPException(status_code=404, detail="Membre introuvable")
    affectation = AffectationZone(enquete_id=acteur.enquete_id, **champs)
    _verifier_periode(affectation)
    db.add(affectation)
    recalculer(db, acteur.enquete_id)
    return affectation


def modifier_affectation(
    db: Session, acteur: Membre, affectation_id: int, changements: dict
) -> AffectationZone:
    """changements : date_debut, date_fin (None efface), est_active."""
    verifier_modifiable(acteur.enquete)
    affectation = db.query(AffectationZone).filter_by(
        id=affectation_id, enquete_id=acteur.enquete_id
    ).first()
    if not affectation or affectation.membre_id not in _sous(db, acteur):
        raise HTTPException(status_code=404, detail="Affectation introuvable")
    for nom, valeur in changements.items():
        if nom != "est_active" or valeur is not None:
            setattr(affectation, nom, valeur)
    _verifier_periode(affectation)
    recalculer(db, acteur.enquete_id)
    return affectation
