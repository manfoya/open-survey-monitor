# backend/app/services/controles.py
"""
Contrôles qualité (ARCHITECTURE.md, section 8). Une fonction par règle, et la
validité qui en découle, compte tenu de la dernière décision humaine.
"""

import hashlib
import json
import math
from collections import defaultdict
from datetime import date
from zoneinfo import ZoneInfo

from sqlalchemy import insert, select
from sqlalchemy.orm import Session

from app.models.controles import (
    AffectationZone, Controle, Decision, Evaluation, Regle, Resultat, TypeRegle, ZoneEnquete,
)
from app.models.donnees import Soumission, StatutSoumission, Validite
from app.models.enquetes import Enquete, Membre

RAYON_TERRE_METRES = 6_371_008.8


def jour_entretien(soumission, fuseau: ZoneInfo):
    """Date d'entretien, sinon jour du début."""
    if soumission.date_entretien:
        return soumission.date_entretien
    return soumission.debut.astimezone(fuseau).date() if soumission.debut else None


class Zonage:
    """Les zones qui s'appliquent à un membre un jour donné."""

    def __init__(self, db: Session, enquete_id: int):
        self.chefs = dict(
            db.query(Membre.id, Membre.chef_id).filter(Membre.enquete_id == enquete_id)
        )
        zones = {z.id: z for z in db.query(ZoneEnquete).filter_by(enquete_id=enquete_id)}
        self.affectations = defaultdict(list)
        for affectation in db.query(AffectationZone).filter_by(
            enquete_id=enquete_id, est_active=True
        ):
            self.affectations[affectation.membre_id].append(
                (affectation.date_debut, affectation.date_fin, zones[affectation.zone_id])
            )

    def zones(self, membre_id: int, jour: date) -> list:
        """Celles du membre, sinon de son chef le plus proche qui en a ce jour-là."""
        vus = set()
        while membre_id and membre_id not in vus:
            vus.add(membre_id)
            zones = [
                zone for debut, fin, zone in self.affectations.get(membre_id, [])
                if (debut is None or debut <= jour) and (fin is None or jour <= fin)
            ]
            if zones:
                return zones
            membre_id = self.chefs.get(membre_id)
        return []


class Contexte:
    """Ce que les règles lisent en plus de la soumission."""

    def __init__(self, db: Session, enquete: Enquete, soumissions: list):
        self.fuseau = ZoneInfo(enquete.fuseau_horaire)
        self.zonage = Zonage(db, enquete.id)
        self.soumissions = soumissions
        self._premieres = {}
        # Soumissions d'un même agent le même jour, pour le maximum par jour.
        self.journees = defaultdict(list)
        for soumission in soumissions:
            cle = self.journee(soumission)
            if cle:
                self.journees[cle].append(soumission)
        self._rangs = {}

    def jour(self, soumission):
        return jour_entretien(soumission, self.fuseau)

    def journee(self, soumission):
        if soumission.membre_id:
            agent = ("membre", soumission.membre_id)
        elif soumission.code_agent:
            agent = ("code", soumission.code_agent)
        else:
            return None
        jour = self.jour(soumission)
        return (agent, jour) if jour else None

    def rangs(self, cle) -> dict:
        """{id: rang} des soumissions qui ont une heure de début."""
        if cle not in self._rangs:
            datees = sorted(
                (s for s in self.journees[cle] if s.debut), key=lambda s: (s.debut, s.id_source)
            )
            self._rangs[cle] = {s.id: rang for rang, s in enumerate(datees, start=1)}
        return self._rangs[cle]

    def premiere(self, soumission, ignorees: frozenset):
        """La première reçue des soumissions qui ont les mêmes réponses."""
        def cle(autre):
            return empreinte({n: v for n, v in autre.reponses.items() if n not in ignorees})

        if not self._premieres:
            # L'identifiant interne suit l'ordre de réception.
            for autre in sorted(self.soumissions, key=lambda s: s.id):
                self._premieres.setdefault(cle(autre), autre)
        return self._premieres[cle(soumission)]


def _incoherente(soumission) -> bool:
    return bool(soumission.debut and soumission.fin and soumission.fin < soumission.debut)


def _verdict(reussi: bool) -> Resultat:
    return Resultat.reussi if reussi else Resultat.echoue


def duree_minimale(soumission, parametres: dict, contexte: Contexte):
    if not soumission.debut or not soumission.fin or _incoherente(soumission):
        return Resultat.a_evaluer, None
    secondes = (soumission.fin - soumission.debut).total_seconds()
    return _verdict(secondes >= parametres["minutes"] * 60), {"minutes": round(secondes / 60, 1)}


def heures_travail(soumission, parametres: dict, contexte: Contexte):
    if not soumission.debut or not soumission.fin or _incoherente(soumission):
        return Resultat.a_evaluer, None
    debut = soumission.debut.astimezone(contexte.fuseau)
    fin = soumission.fin.astimezone(contexte.fuseau)
    heures = [debut.strftime("%H:%M"), fin.strftime("%H:%M")]
    # "HH:MM" se compare comme du texte. Une plage ne passe jamais minuit.
    reussi = debut.date() == fin.date() and all(
        parametres["debut"] <= heure <= parametres["fin"] for heure in heures
    )
    return _verdict(reussi), {"debut": heures[0], "fin": heures[1]}


def jours_interdits(soumission, parametres: dict, contexte: Contexte):
    jour = contexte.jour(soumission)
    if not jour or _incoherente(soumission):
        return Resultat.a_evaluer, None
    interdit = (
        jour.isoweekday() in parametres.get("jours_semaine", [])
        or jour.isoformat() in parametres.get("dates", [])
    )
    return _verdict(not interdit), {"jour": jour.isoformat()}


def distance_metres(latitude_a, longitude_a, latitude_b, longitude_b) -> int:
    """Distance à vol d'oiseau (haversine), au mètre près."""
    a, b = math.radians(latitude_a), math.radians(latitude_b)
    moitie = (
        math.sin((b - a) / 2) ** 2
        + math.cos(a) * math.cos(b) * math.sin(math.radians(longitude_b - longitude_a) / 2) ** 2
    )
    return round(2 * RAYON_TERRE_METRES * math.asin(math.sqrt(moitie)))


def gps(soumission, parametres: dict, contexte: Contexte):
    jour = contexte.jour(soumission)
    if soumission.latitude is None or not soumission.membre_id or not jour:
        return Resultat.a_evaluer, None
    zones = contexte.zonage.zones(soumission.membre_id, jour)
    if not zones:
        return Resultat.a_evaluer, None
    ecarts = [
        (
            distance_metres(
                soumission.latitude, soumission.longitude, zone.latitude, zone.longitude
            ),
            zone,
        )
        for zone in zones
    ]
    # Il suffit d'être dans une zone ; sinon on retient celle dont on est le plus près.
    distance, zone = min(ecarts, key=lambda e: (e[0] - e[1].rayon_metres, e[1].id))
    return _verdict(distance <= zone.rayon_metres), {"zone_id": zone.id, "distance_metres": distance}


def max_par_jour(soumission, parametres: dict, contexte: Contexte):
    cle = contexte.journee(soumission)
    if not cle:
        return Resultat.a_evaluer, None
    total, maximum = len(contexte.journees[cle]), parametres["maximum"]
    if total <= maximum:
        return Resultat.reussi, {"total": total}
    # En trop : à évaluer, jamais échoué. Sans heure de début, aucun rang.
    rang = contexte.rangs(cle).get(soumission.id)
    reussi = rang is not None and rang <= maximum
    return Resultat.reussi if reussi else Resultat.a_evaluer, {"total": total, "rang": rang}


def doublon(soumission, parametres: dict, contexte: Contexte):
    premiere = contexte.premiere(
        soumission, frozenset(parametres.get("variables_ignorees", []))
    )
    if premiere.id == soumission.id:
        return Resultat.reussi, None
    return Resultat.a_evaluer, {"soumission_id": premiere.id, "id_source": premiere.id_source}


FONCTIONS = {
    TypeRegle.duree_minimale.value: duree_minimale,
    TypeRegle.heures_travail.value: heures_travail,
    TypeRegle.jours_interdits.value: jours_interdits,
    TypeRegle.gps.value: gps,
    TypeRegle.max_par_jour.value: max_par_jour,
    TypeRegle.doublon.value: doublon,
}


def evaluable(soumission) -> bool:
    return soumission.statut == StatutSoumission.complet and soumission.supprimee_le is None


def empreinte(reponses: dict) -> str:
    texte = json.dumps(reponses, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(texte.encode()).hexdigest()


def problemes(resultats: dict) -> set:
    """{(règle, résultat)} de tout ce qui n'est pas réussi."""
    return {(regle, r.value) for regle, r in resultats.items() if r != Resultat.reussi}


def validite_machine(resultats: dict) -> Validite:
    if Resultat.echoue in resultats.values():
        return Validite.invalide
    if Resultat.a_evaluer in resultats.values():
        return Validite.a_evaluer
    return Validite.valide


def appliquer_validite(soumission, resultats: dict, decision: Evaluation = None):
    """
    Un rejet l'emporte toujours. Une validation s'applique tant que les réponses sont
    les mêmes et que chaque problème actuel avait été accepté.
    """
    changees = bool(decision) and decision.reponses_empreinte != empreinte(soumission.reponses)
    rejetee = bool(decision) and decision.decision == Decision.rejetee
    soumission.reponses_changees_depuis_rejet = rejetee and changees

    if not evaluable(soumission):
        soumission.validite = None
    elif rejetee:
        soumission.validite = Validite.invalide
    elif decision and not changees and problemes(resultats) <= {tuple(p) for p in decision.problemes}:
        soumission.validite = Validite.valide
    else:
        soumission.validite = validite_machine(resultats)


def dernieres_decisions(db: Session, enquete_id: int) -> dict:
    requete = (
        db.query(Evaluation)
        .join(Soumission, Soumission.id == Evaluation.soumission_id)
        .filter(Soumission.enquete_id == enquete_id)
        .order_by(Evaluation.id)
    )
    return {evaluation.soumission_id: evaluation for evaluation in requete}


def recalculer(db: Session, enquete_id: int):
    """
    Recalcule les contrôles et la validité de toute l'enquête, dans la transaction en
    cours. L'appelant doit avoir verrouillé l'enquête.
    """
    db.flush()
    enquete = db.get(Enquete, enquete_id)
    soumissions = (
        db.query(Soumission).filter(Soumission.enquete_id == enquete_id)
        .populate_existing().all()
    )
    regles = {
        r.type: r.parametres
        for r in db.query(Regle).filter_by(enquete_id=enquete_id, active=True)
    }
    contexte = Contexte(db, enquete, [s for s in soumissions if evaluable(s)])
    decisions = dernieres_decisions(db, enquete_id)

    db.query(Controle).filter(
        Controle.soumission_id.in_(select(Soumission.id).where(Soumission.enquete_id == enquete_id))
    ).delete(synchronize_session=False)
    controles = []
    for soumission in soumissions:
        resultats = {}
        if evaluable(soumission):
            for type_regle, parametres in regles.items():
                resultat, valeur = FONCTIONS[type_regle](soumission, parametres, contexte)
                resultats[type_regle] = resultat
                controles.append({
                    "soumission_id": soumission.id, "type_regle": type_regle,
                    "resultat": resultat, "valeur": valeur,
                })
        appliquer_validite(soumission, resultats, decisions.get(soumission.id))
    if controles:
        db.execute(insert(Controle), controles)
    db.flush()
