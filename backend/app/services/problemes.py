"""
Les problèmes d'une fiche en français simple, et sa distance aux zones. Jamais le nom
technique d'une règle. À ne montrer qu'avec voir_details_controles.
"""

from datetime import date
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.models.controles import Regle, Resultat, TypeRegle, ZoneEnquete
from app.models.enquetes import Membre
from app.services.controles import Zonage, distance_metres, jour_entretien

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = [
    "janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
    "octobre", "novembre", "décembre",
]

# Quand les valeurs du moment ne sont plus connues (problèmes acceptés par une décision).
LIBELLES = {
    ("duree_minimale", "echoue"): "Durée trop courte",
    ("duree_minimale", "a_evaluer"): "Durée inconnue",
    ("heures_travail", "echoue"): "Hors des heures de travail",
    ("heures_travail", "a_evaluer"): "Horaire inconnu",
    ("jours_interdits", "echoue"): "Jour non travaillé",
    ("jours_interdits", "a_evaluer"): "Jour inconnu",
    ("gps", "echoue"): "Hors zone",
    ("gps", "a_evaluer"): "Position non vérifiable",
    ("max_par_jour", "a_evaluer"): "Au-delà du maximum par jour",
    ("doublon", "a_evaluer"): "Doublon",
}


def libelles(acceptes: list) -> list:
    return [LIBELLES.get(tuple(p), "Autre problème") for p in acceptes]


def numero(soumission_id: int) -> str:
    return f"{soumission_id:04d}"


def nombre(valeur: float) -> str:
    return f"{valeur:.1f}".removesuffix(".0").replace(".", ",")


def distance(metres: int) -> str:
    return f"{metres} m" if metres < 1000 else f"{nombre(metres / 1000)} km"


def jour_long(jour: date) -> str:
    return f"{JOURS[jour.weekday()]} {jour.day} {MOIS[jour.month - 1]}"


def _probleme(titre: str, detail: str = "") -> dict:
    return {"titre": titre, "detail": detail}


class Descripteur:
    """Ce qu'il faut lire une fois pour décrire les fiches d'une enquête."""

    def __init__(self, db: Session, membre: Membre, zonage: Zonage = None):
        self.fuseau = ZoneInfo(membre.enquete.fuseau_horaire)
        self.zonage = zonage or Zonage(db, membre.enquete_id)
        self.regles = {
            r.type: r.parametres for r in db.query(Regle).filter_by(enquete_id=membre.enquete_id)
        }
        self.zones = {
            z.id: z.nom for z in db.query(ZoneEnquete).filter_by(enquete_id=membre.enquete_id)
        }

    def _heure(self, moment) -> str:
        return moment.astimezone(self.fuseau).strftime("%H:%M")

    def _heures_manquantes(self, soumission) -> dict:
        if not soumission.debut and not soumission.fin:
            return _probleme("Heures absentes", "Ni heure de début ni heure de fin.")
        if not soumission.debut:
            return _probleme("Heure de début absente")
        if not soumission.fin:
            return _probleme("Heure de fin absente")
        return _probleme(
            "Fin avant le début",
            f"Début à {self._heure(soumission.debut)}, fin à {self._heure(soumission.fin)}.",
        )

    def _zone_la_plus_proche(self, soumission):
        """(zone, mètres depuis son bord, 0 dedans), ou None s'il n'y a rien à comparer."""
        jour = jour_entretien(soumission, self.fuseau)
        if soumission.latitude is None or not soumission.membre_id or not jour:
            return None
        ecarts = [
            (
                distance_metres(
                    soumission.latitude, soumission.longitude, z.latitude, z.longitude
                ) - z.rayon_metres,
                z.id, z,
            )
            for z in self.zonage.zones(soumission.membre_id, jour)
        ]
        if not ecarts:
            return None
        ecart, _, zone = min(ecarts)
        return zone, max(ecart, 0)

    def position(self, soumission) -> dict:
        connue = soumission.latitude is not None and soumission.longitude is not None
        if not connue:
            texte = "Aucune position reçue."
        elif proche := self._zone_la_plus_proche(soumission):
            zone, ecart = proche
            texte = (
                f"À {distance(ecart)} de la zone {zone.nom}." if ecart
                else f"Dans la zone {zone.nom}."
            )
        else:
            texte = "Position reçue, mais aucune zone à comparer."
        return {"texte": texte, "sur_la_carte": connue}

    def decrire(self, controle, soumission, accessibles: set):
        """Le problème d'un contrôle, ou rien s'il est réussi."""
        if controle.resultat == Resultat.reussi:
            return None
        regle, valeur = controle.type_regle, controle.valeur or {}
        parametres = self.regles.get(regle, {})
        a_evaluer = controle.resultat == Resultat.a_evaluer
        jour = jour_entretien(soumission, self.fuseau)

        if regle == TypeRegle.duree_minimale.value:
            if a_evaluer:
                return self._heures_manquantes(soumission)
            if not soumission.debut or not soumission.fin:
                return _probleme("Durée trop courte")
            # Arrondie par défaut : une fiche refusée n'atteint jamais le minimum affiché.
            dixiemes = int((soumission.fin - soumission.debut).total_seconds() // 6)
            return _probleme(
                "Durée trop courte",
                f"{nombre(dixiemes / 10)} minutes, minimum {parametres.get('minutes')}.",
            )
        if regle == TypeRegle.heures_travail.value:
            if a_evaluer:
                return self._heures_manquantes(soumission)
            if not soumission.debut or not soumission.fin:
                return _probleme("Hors des heures de travail")
            return _probleme(
                "Hors des heures de travail",
                f"De {self._heure(soumission.debut)} à {self._heure(soumission.fin)}, heures "
                f"prévues : {parametres.get('debut')} à {parametres.get('fin')}.",
            )
        if regle == TypeRegle.jours_interdits.value:
            if a_evaluer:
                return _probleme("Jour inconnu") if not jour else self._heures_manquantes(soumission)
            return _probleme("Jour non travaillé", f"Entretien du {jour_long(jour)}.")
        if regle == TypeRegle.gps.value:
            if not a_evaluer:
                if "distance_metres" not in valeur:
                    return _probleme("Hors zone")
                ecart = valeur["distance_metres"] - self._rayon(valeur["zone_id"], soumission)
                return _probleme(
                    "Hors zone",
                    f"À {distance(ecart)} de la zone {self.zones.get(valeur['zone_id'])}.",
                )
            if soumission.latitude is None:
                return _probleme("Aucune position reçue")
            if not soumission.membre_id:
                return _probleme("Agent inconnu", "Aucune zone à comparer.")
            if not jour:
                return _probleme("Jour inconnu", "La zone du jour ne peut pas être choisie.")
            return _probleme("Agent sans zone", "Aucune zone n'était affectée ce jour-là.")
        if regle == TypeRegle.max_par_jour.value:
            maximum = f"Maximum : {parametres.get('maximum')} par jour."
            if valeur.get("rang"):
                return _probleme(f"{valeur['rang']}e fiche du jour", maximum)
            if valeur:
                return _probleme(
                    "Rang inconnu dans la journée",
                    f"Heure de début absente, {valeur['total']} fiches ce jour-là. {maximum}",
                )
            return _probleme("Agent ou jour inconnu", "Le maximum par jour ne peut pas être vérifié.")
        if regle == TypeRegle.doublon.value:
            premiere = valeur.get("soumission_id")
            autre = f"la fiche {numero(premiere)}" if premiere in accessibles else "une autre fiche"
            return _probleme("Doublon", f"Mêmes réponses que {autre}.")
        return _probleme("Autre problème")

    def _rayon(self, zone_id: int, soumission) -> int:
        jour = jour_entretien(soumission, self.fuseau)
        for zone in self.zonage.zones(soumission.membre_id, jour):
            if zone.id == zone_id:
                return zone.rayon_metres
        return 0
