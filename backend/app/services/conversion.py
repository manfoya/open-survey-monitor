# backend/app/services/conversion.py
"""
Conversion des réponses brutes en colonnes communes, d'après la fonction de chaque
variable. Une valeur illisible devient vide : rien n'est deviné.
"""

import math
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timezone
from typing import Optional
from zoneinfo import ZoneInfo

# "14:30", "930", "1430", "25616" (H MM SS) ou "105854".
HEURE_AVEC_DEUX_POINTS = re.compile(r"(\d{1,2}):(\d{2})(?::(\d{2}))?")
HEURE_COMPACTE = re.compile(r"\d{3,6}")
DATE_SANS_FORMAT = re.compile(r"\d{4}-\d{2}-\d{2}|\d{8}")
# Date et heure ISO, séparées par "T" ou une espace, avec ou sans fuseau.
HORODATAGE_ISO = re.compile(
    r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}(:?\d{2})?)?"
)


INTERDITS = re.compile("[\x00\ud800-\udfff]")


def sans_caracteres_nuls(valeur):
    """
    PostgreSQL refuse U+0000 et les demi-caractères Unicode isolés (surrogates) :
    on les retire des textes, à toute profondeur.
    """
    if isinstance(valeur, str):
        return INTERDITS.sub("", valeur)
    if isinstance(valeur, dict):
        return {sans_caracteres_nuls(c): sans_caracteres_nuls(v) for c, v in valeur.items()}
    if isinstance(valeur, (list, tuple)):
        return [sans_caracteres_nuls(element) for element in valeur]
    return valeur


def en_texte(valeur) -> Optional[str]:
    """Valeur simple sous forme de texte, ou None si elle est absente."""
    if valeur is None:
        return None
    if isinstance(valeur, float) and valeur.is_integer():
        valeur = int(valeur)
    return str(valeur).strip() or None


def lire_heure(texte: str) -> Optional[time]:
    morceaux = HEURE_AVEC_DEUX_POINTS.fullmatch(texte)
    if morceaux:
        heures, minutes, secondes = (int(m or 0) for m in morceaux.groups())
    elif HEURE_COMPACTE.fullmatch(texte):
        chiffres = texte.zfill(4 if len(texte) <= 4 else 6).ljust(6, "0")
        heures, minutes, secondes = (int(chiffres[i:i + 2]) for i in (0, 2, 4))
    else:
        return None
    try:
        return time(heures, minutes, secondes)
    except ValueError:
        return None


# Choisi par le responsable : secondes depuis 1970, en UTC. Jamais deviné.
FORMAT_UNIX = "unix"
SECONDES = re.compile(r"\d+(\.\d+)?")

# Choisis par le responsable pour une heure en chiffres qui a perdu ses zéros de tête.
FORMATS_COMPACTS = {"HHMM": 4, "HHMMSS": 6}
CHIFFRES = re.compile(r"\d+")


def lire_heure_compacte(texte: str, format_date: str) -> Optional[time]:
    largeur = FORMATS_COMPACTS[format_date]
    if not CHIFFRES.fullmatch(texte) or len(texte) > largeur:
        return None
    return lire_heure(texte.zfill(largeur))


def _lire_unix(texte: str, fuseau: ZoneInfo) -> Optional[datetime]:
    if not SECONDES.fullmatch(texte):
        return None
    try:
        return datetime.fromtimestamp(float(texte), timezone.utc).astimezone(fuseau)
    except (ValueError, OverflowError, OSError):
        return None


def _lire_iso(texte: str, fuseau: ZoneInfo) -> Optional[datetime]:
    if not HORODATAGE_ISO.fullmatch(texte):
        return None
    try:
        moment = datetime.fromisoformat(texte)
    except ValueError:
        return None
    # Sans fuseau, l'heure est celle de l'enquête.
    return moment.astimezone(fuseau) if moment.tzinfo else moment.replace(tzinfo=fuseau)


def lire_date(texte: str, format_date: Optional[str], fuseau: ZoneInfo) -> Optional[date]:
    try:
        if format_date:
            moment = datetime.strptime(texte, format_date)
            return (moment.astimezone(fuseau) if moment.tzinfo else moment).date()
        if DATE_SANS_FORMAT.fullmatch(texte):
            return date.fromisoformat(texte)
    except ValueError:
        return None
    moment = _lire_iso(texte, fuseau)
    return moment.date() if moment else None


def lire_moment(
    texte: str, format_date: Optional[str], fuseau: ZoneInfo, jour: Optional[date]
) -> Optional[datetime]:
    """Début ou fin. Une heure seule prend le jour de l'entretien, s'il est connu."""
    if format_date == FORMAT_UNIX:
        return _lire_unix(texte, fuseau)
    if format_date in FORMATS_COMPACTS:
        heure = lire_heure_compacte(texte, format_date)
        return datetime.combine(jour, heure, fuseau) if heure and jour else None
    if format_date:
        try:
            moment = datetime.strptime(texte, format_date)
        except ValueError:
            return None
        # Format sans année : c'est une heure seule.
        if "%Y" not in format_date and "%y" not in format_date:
            return datetime.combine(jour, moment.time(), fuseau) if jour else None
        return moment if moment.tzinfo else moment.replace(tzinfo=fuseau)
    moment = _lire_iso(texte, fuseau)
    if moment:
        return moment
    heure = lire_heure(texte)
    return datetime.combine(jour, heure, fuseau) if heure and jour else None


def lire_coordonnee(texte: str, limite: int) -> Optional[float]:
    try:
        nombre = float(texte)
    except ValueError:
        return None
    return nombre if math.isfinite(nombre) and abs(nombre) <= limite else None


@dataclass
class Conversion:
    colonnes: dict
    # Parmi : statut_non_declare, date_illisible, gps_illisible.
    anomalies: set = field(default_factory=set)


def convertir(
    reponses: dict, variables: list, fuseau: str, partielle: bool = False
) -> Conversion:
    zone = ZoneInfo(fuseau)
    par_fonction = {v.fonction: v for v in variables if v.fonction}
    anomalies = set()

    def brut(fonction):
        variable = par_fonction.get(fonction)
        # Devenue répétée après le réglage : on ne choisit pas une réponse au hasard.
        if not variable or variable.repetee:
            return None
        return en_texte(reponses.get(variable.nom_source))

    def lire(fonction, lecteur, *arguments):
        texte = brut(fonction)
        if texte is None:
            return None
        valeur = lecteur(texte, par_fonction[fonction].format_date, zone, *arguments)
        if valeur is None:
            anomalies.add("date_illisible")
        return valeur

    jour = lire("date", lire_date)
    debut = lire("debut", lire_moment, jour)
    fin = lire("fin", lire_moment, jour)
    # Sans variable de date, le jour de l'entretien est celui du début.
    if "date" not in par_fonction and debut:
        jour = debut.astimezone(zone).date()
    colonnes = {
        "date_entretien": jour,
        "debut": debut,
        "fin": fin,
        "code_agent": brut("agent"),
        "statut": "complet",
        "latitude": None,
        "longitude": None,
    }

    statut = par_fonction.get("statut")
    if statut:
        texte = brut("statut")
        colonnes["statut"] = next(
            (nom for nom, valeurs in (statut.valeurs_statut or {}).items() if texte in valeurs),
            None,
        )
        if colonnes["statut"] is None:
            anomalies.add("statut_non_declare")
    # La marque de la source l'emporte, sauf sur un refus déclaré.
    if partielle and colonnes["statut"] != "refus":
        colonnes["statut"] = "partiel"

    textes = brut("latitude"), brut("longitude")
    if textes != (None, None):
        latitude = lire_coordonnee(textes[0], 90) if textes[0] else None
        longitude = lire_coordonnee(textes[1], 180) if textes[1] else None
        if latitude is None or longitude is None:
            anomalies.add("gps_illisible")
        elif (latitude, longitude) != (0, 0):
            colonnes["latitude"], colonnes["longitude"] = latitude, longitude

    return Conversion(colonnes, anomalies)
