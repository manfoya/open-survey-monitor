# backend/app/connecteurs/cspro_format.py
"""
Format CSPro 8 : le dictionnaire (.dcf en JSON) et les fiches en JSON.

D'après le code officiel (github.com/csprousers/cspro) : zDictO/DictItem.cpp,
zDictO/CaptureInfo.cpp et zCaseO/CaseJsonSerializer.cpp. Ce qui n'a pas la forme
attendue est refusé : mieux vaut un échec qu'une donnée fausse.
"""

import json
import math
import re
from dataclasses import dataclass, field
from typing import Optional

from app.connecteurs import ErreurSource, SoumissionSource, VariableSource

TYPES_BINAIRES = {"audio", "document", "geometry", "image"}
# Valeurs spéciales qu'une fiche peut porter à la place d'un nombre. NOTAPPL = vide.
VALEURS_SPECIALES = {"MISSING", "REFUSED", "DEFAULT"}
CLES_REPONSE = {"code", "label", "entryStatus"}
NOM_CSPRO = re.compile(r"[A-Za-z0-9_]+")

ANCIEN_DICTIONNAIRE = (
    "Ce dictionnaire vient d'une version de CSPro antérieure à 8.0 : "
    "ouvrez-le avec CSPro 8 et publiez-le à nouveau sur CSWeb."
)


@dataclass
class Champ:
    nom: str
    libelle: str
    nature: str
    # Nombre d'occurrences de l'item lui-même, ou de l'item dont il fait partie.
    occurrences: int
    type: str = "texte"
    modalites: list = field(default_factory=list)
    # Case à cocher : longueur d'un code dans la réponse collée.
    longueur_code: int = 0
    # Nombre entier à compléter de zéros (zeroFill) : sa longueur.
    largeur: int = 0
    repetee: bool = False


@dataclass
class Enregistrement:
    nom: str
    maximum: int
    champs: list


@dataclass
class Niveau:
    nom: str
    identifiants: list
    enregistrements: list
    sous_niveau: Optional["Niveau"] = None


@dataclass
class Dictionnaire:
    nom: str
    racine: Niveau

    def champs(self):
        niveau = self.racine
        while niveau:
            yield from niveau.identifiants
            for enregistrement in niveau.enregistrements:
                yield from enregistrement.champs
            niveau = niveau.sous_niveau

    def variables(self) -> list:
        # Les photos, sons et documents ne sont ni des variables ni des réponses.
        return [
            VariableSource(c.nom, c.libelle, c.type, c.modalites, c.repetee)
            for c in self.champs() if c.nature != "binaire"
        ]


# Dictionnaire

def lire_dictionnaire(texte: str) -> Dictionnaire:
    texte = texte.lstrip("\ufeff \t\r\n")
    if texte.startswith("["):
        raise ErreurSource(ANCIEN_DICTIONNAIRE)
    try:
        contenu = json.loads(texte)
        if contenu["fileType"] != "dictionary" or contenu["software"] != "CSPro":
            raise ValueError
        version = float(contenu["version"])
        if version < 8:
            raise ErreurSource(ANCIEN_DICTIONNAIRE)
        if version >= 9:
            raise ErreurSource(
                "Ce dictionnaire vient d'une version de CSPro plus récente que la version 8, "
                "pas encore prise en charge."
            )
        nom = contenu["name"]
        if not NOM_CSPRO.fullmatch(nom) or not contenu["levels"]:
            raise ValueError
        liees = _valeurs_liees(contenu["levels"])
        zeros = bool(contenu.get("defaults", {}).get("zeroFill", False))
        racine = None
        for profondeur, niveau in reversed(list(enumerate(contenu["levels"]))):
            racine = _niveau(niveau, liees, zeros, profondeur > 0, racine)
        return Dictionnaire(nom, racine)
    except (KeyError, TypeError, ValueError, AttributeError, IndexError):
        raise ErreurSource(
            "Le dictionnaire renvoyé par CSWeb n'a pas la forme attendue."
        ) from None


def _items(niveaux: list):
    for niveau in niveaux:
        yield from niveau["ids"]["items"]
        for enregistrement in niveau["records"]:
            yield from enregistrement["items"]


def _valeurs_liees(niveaux: list) -> dict:
    """Des listes de modalités partagées ne sont écrites que la première fois."""
    liees = {}
    for item in _items(niveaux):
        for liste in item.get("valueSets", []):
            if "link" in liste and "values" in liste:
                liees[liste["link"]] = liste["values"]
    return liees


def _niveau(niveau: dict, liees: dict, zeros: bool, repete: bool, sous_niveau) -> Niveau:
    identifiants = _champs(niveau["ids"]["items"], liees, zeros, repete)
    enregistrements = []
    for enregistrement in niveau["records"]:
        maximum = int(enregistrement.get("occurrences", {}).get("maximum", 1))
        champs = _champs(enregistrement["items"], liees, zeros, repete or maximum > 1)
        enregistrements.append(Enregistrement(enregistrement["name"], maximum, champs))
    return Niveau(niveau["name"], identifiants, enregistrements, sous_niveau)


def _champs(items: list, liees: dict, zeros: bool, repete: bool) -> list:
    champs, occurrences_parent = [], 1
    for item in items:
        occurrences = int(item.get("occurrences", {}).get("maximum", 1))
        if item.get("subitem"):
            occurrences = max(occurrences, occurrences_parent)
        else:
            occurrences_parent = occurrences
        champ = _champ(item, liees, zeros, occurrences)
        champ.repetee = repete or occurrences > 1
        champs.append(champ)
    return champs


def _champ(item: dict, liees: dict, zeros: bool, occurrences: int) -> Champ:
    nom, nature = item["name"], item["contentType"]
    libelle = _libelle(item, nom)
    if nature in TYPES_BINAIRES:
        return Champ(nom, libelle, "binaire", occurrences)
    if nature not in ("numeric", "alpha"):
        raise ValueError
    champ = Champ(nom, libelle, nature, occurrences, "nombre" if nature == "numeric" else "texte")
    # Un nombre à virgule garde sa valeur : ses zéros de tête ne veulent rien dire.
    if nature == "numeric" and item.get("zeroFill", zeros) and not item.get("decimals"):
        champ.largeur = int(item["length"])

    listes = item.get("valueSets", [])
    if not listes:
        return champ
    # Comme CSPro, la première liste fait foi.
    valeurs = listes[0].get("values")
    if valeurs is None:
        valeurs = liees[listes[0]["link"]]
    modalites, intervalles, ordinaires = {}, False, False
    for valeur in valeurs:
        speciale = valeur.get("special")
        codes = []
        for paire in valeur.get("pairs", []):
            if "range" in paire:
                intervalles = intervalles or not speciale
            elif paire.get("value", "").strip():
                codes.append(_completer(_code(paire["value"], nature), champ.largeur))
        ordinaires = ordinaires or bool(codes and not speciale)
        # Une valeur spéciale sans code propre est écrite par son nom dans les fiches.
        if speciale and not codes and speciale.upper() != "NOTAPPL":
            codes = [speciale.upper()]
        for code in codes:
            modalites.setdefault(code, _libelle(valeur, code))

    # Avec des intervalles, les modalités ne disent pas toutes les réponses possibles.
    if intervalles or not ordinaires:
        return champ
    champ.type, champ.modalites = "liste", list(modalites.items())
    if nature == "alpha":
        champ.longueur_code = _case_a_cocher(item, valeurs)
        if champ.longueur_code:
            champ.type = "choix_multiple"
    return champ


def _case_a_cocher(item: dict, valeurs: list) -> int:
    """
    Longueur d'un code si l'item est une case à cocher, sinon 0. Sans saisie déclarée,
    c'est la règle par défaut de CSPro (CaptureInfo::GetDefaultCaptureInfo).
    """
    saisie = (item.get("capture") or {}).get("type")
    if saisie and saisie.lower() != "checkbox":
        return 0
    longueurs = {len(v["pairs"][0].get("value", "").strip()) for v in valeurs}
    if len(longueurs) != 1:
        return 0
    longueur, total = longueurs.pop(), int(item["length"])
    if not longueur or total % longueur:
        return 0
    if not saisie and (len(valeurs) < 2 or longueur == total):
        return 0
    return longueur


def _code(valeur: str, nature: str) -> str:
    """Le code tel qu'il apparaîtra dans les réponses converties en texte."""
    if nature == "alpha":
        return valeur.rstrip()
    nombre = float(valeur)
    return str(int(nombre)) if nombre.is_integer() else str(nombre)


def _completer(code: str, largeur: int) -> str:
    """Zéros de tête d'un nombre entier, comme dans les données CSPro : « 007 »."""
    return code.zfill(largeur) if largeur and code.lstrip("-").isdigit() else code


def _libelle(objet: dict, defaut: str) -> str:
    libelles = objet.get("labels") or []
    return (libelles[0].get("text") if libelles else None) or defaut


# Fiches

class _Invalide(Exception):
    """La raison, qui nomme un élément du dictionnaire mais jamais sa réponse."""


def lire_fiche(dictionnaire: Dictionnaire, fiche) -> SoumissionSource:
    """
    Seules les réponses aux variables du dictionnaire sont gardées. Une fiche qui n'a
    pas la forme attendue est signalée illisible, avec son identifiant.
    """
    identifiant = fiche.get("uuid") if isinstance(fiche, dict) else None
    if not isinstance(identifiant, str) or not identifiant:
        raise ErreurSource("CSWeb renvoie une fiche sans identifiant.")
    if fiche.get("deleted"):
        # Le filtre n'est plus respecté : c'est CSWeb qui a changé, pas la fiche.
        raise ErreurSource("CSWeb renvoie une fiche supprimée : sa version a peut-être changé.")
    try:
        partielle = fiche.get("partialSave")
        if partielle is not None and (
            not isinstance(partielle, dict)
            or partielle.get("mode") not in ("add", "modify", "verify")
        ):
            raise _Invalide("état d'enregistrement partiel inconnu")
        niveau = dictionnaire.racine
        if niveau.nom not in fiche:
            if "level-1" in fiche or "caseids" in fiche:
                raise _Invalide(
                    "envoyée par une version de CSEntry antérieure à 8.0, "
                    "dont le format n'est pas pris en charge"
                )
            raise _Invalide(f"le niveau {niveau.nom} est absent")
        racine = _objet(fiche[niveau.nom], niveau.nom)
        connus = {c.nom for c in niveau.identifiants} | {e.nom for e in niveau.enregistrements}
        # Aucun nom connu : le format a changé, la fiche n'est pas vide pour autant.
        if not connus & set(racine):
            raise _Invalide(f"le niveau {niveau.nom} ne contient rien du dictionnaire")
        valeurs = {}
        _lire_niveau(niveau, racine, valeurs)
    except _Invalide as raison:
        return SoumissionSource(identifiant, {}, illisible=str(raison))

    reponses = {
        nom: valeur for nom, valeur in valeurs.items()
        if (any(v is not None for v in valeur) if isinstance(valeur, list) else valeur is not None)
    }
    return SoumissionSource(identifiant, reponses, partielle is not None)


def _objet(valeur, nom: str) -> dict:
    # CSWeb (PHP) rend un objet vide sous la forme d'une liste vide.
    if valeur == []:
        return {}
    if not isinstance(valeur, dict):
        raise _Invalide(f"{nom} : forme inattendue")
    return valeur


def _liste(valeur, nom: str, maximum: int = None) -> list:
    if not isinstance(valeur, list):
        raise _Invalide(f"{nom} : forme inattendue")
    if maximum is not None and len(valeur) > maximum:
        raise _Invalide(f"{nom} : plus d'occurrences que le dictionnaire n'en prévoit")
    return valeur


def _lire_niveau(niveau: Niveau, objet: dict, valeurs: dict):
    _lire_champs(niveau.identifiants, objet, valeurs)
    for enregistrement in niveau.enregistrements:
        nom = enregistrement.nom
        for occurrence in _liste(objet.get(nom, []), nom, enregistrement.maximum):
            _lire_champs(enregistrement.champs, _objet(occurrence, nom), valeurs)
    if niveau.sous_niveau:
        nom = niveau.sous_niveau.nom
        for enfant in _liste(objet.get(nom, []), nom):
            _lire_niveau(niveau.sous_niveau, _objet(enfant, nom), valeurs)


def _lire_champs(champs: list, objet: dict, valeurs: dict):
    for champ in champs:
        if champ.nature == "binaire":
            continue
        if champ.occurrences > 1:
            recues = _liste(objet.get(champ.nom, []), champ.nom, champ.occurrences)
            lues = [_reponse(champ, r) for r in recues]
            lues += [None] * (champ.occurrences - len(lues))
        else:
            lues = [_reponse(champ, objet.get(champ.nom, []))]
        if champ.repetee:
            valeurs.setdefault(champ.nom, []).extend(lues)
        else:
            valeurs[champ.nom] = lues[0]


def _reponse(champ: Champ, recue):
    recue = _objet(recue, champ.nom)
    if set(recue) - CLES_REPONSE:
        raise _Invalide(f"{champ.nom} : forme inattendue")
    code = recue.get("code")
    if code is None:
        return None
    if champ.nature == "numeric":
        if isinstance(code, (int, float)) and not isinstance(code, bool):
            if isinstance(code, float) and not math.isfinite(code):
                raise _Invalide(f"{champ.nom} : nombre illisible")
            if champ.largeur and code == int(code):
                return _completer(str(int(code)), champ.largeur)
            return code
        if isinstance(code, str) and code.upper() == "NOTAPPL":
            return None
        if isinstance(code, str) and code.upper() in VALEURS_SPECIALES:
            return code.upper()
        raise _Invalide(f"{champ.nom} : nombre attendu")
    if not isinstance(code, str):
        raise _Invalide(f"{champ.nom} : texte attendu")
    if champ.longueur_code:
        morceaux = (
            code[i:i + champ.longueur_code].rstrip()
            for i in range(0, len(code), champ.longueur_code)
        )
        return [m for m in morceaux if m.strip()] or None
    return code or None
