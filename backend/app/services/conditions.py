# backend/app/services/conditions.py
"""
Conditions de quota, au format de l'interface : des groupes and/or de règles
{field, operator, value}. field est le nom_source d'une variable de l'enquête.

Les réponses sont lues selon le type de la variable ; les dates et heures avec son
format. Les valeurs d'une condition s'écrivent AAAA-MM-JJ et HH:MM.
"""

import math
import operator
import re
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from app.models.donnees import TypeVariable
from app.services.conversion import (
    FORMAT_UNIX, FORMATS_COMPACTS, en_texte, lire_date, lire_heure, lire_heure_compacte,
    lire_moment, sans_caracteres_nuls,
)

PROFONDEUR_MAX = 10
REGLES_MAX = 200

NOMBRE = re.compile(r"[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d{1,3})?")

SANS_VALEUR = {"is_null", "is_not_null"}
EGALITES = {"equals", "not_equals", "in_list", "not_in_list"}
LISTES = {"in_list", "not_in_list"}
COMPARAISONS = {
    "greater_than": operator.gt, "less_than": operator.lt,
    "greater_equal": operator.ge, "less_equal": operator.le,
}
TEXTUELS = {
    "contains": lambda reponse, valeur: valeur in reponse,
    "begins_with": str.startswith,
    "ends_with": str.endswith,
}

_COMMUNS = EGALITES | SANS_VALEUR
OPERATEURS = {
    TypeVariable.texte.value: _COMMUNS | set(TEXTUELS),
    TypeVariable.nombre.value: _COMMUNS | set(COMPARAISONS),
    TypeVariable.liste.value: _COMMUNS,
    TypeVariable.choix_multiple.value: _COMMUNS,
    TypeVariable.date.value: _COMMUNS | set(COMPARAISONS),
    TypeVariable.heure.value: _COMMUNS | set(COMPARAISONS),
}
TOUS_LES_OPERATEURS = set().union(*OPERATEURS.values())


class ConditionInvalide(ValueError):
    """Message destiné à l'utilisateur."""


def _texte(brut):
    return None if isinstance(brut, (dict, list)) else en_texte(brut)


def _nombre(brut):
    texte = _texte(brut)
    return Decimal(texte) if texte and NOMBRE.fullmatch(texte) else None


def code_comparable(brut):
    """Un code qui ressemble à un nombre se compare comme un nombre : 1 = "01"."""
    nombre = _nombre(brut)
    return _texte(brut) if nombre is None else nombre


def _choix(brut):
    if not isinstance(brut, list) or any(isinstance(e, (dict, list)) for e in brut):
        return None
    return frozenset(code_comparable(e) for e in brut if _texte(e) is not None) or None


def _minute(moment):
    return moment.replace(second=0, microsecond=0, tzinfo=None) if moment else None


def _date(brut, format_date, fuseau: ZoneInfo):
    texte = _texte(brut)
    if texte is None:
        return None
    if format_date == FORMAT_UNIX:
        moment = lire_moment(texte, format_date, fuseau, None)
        return moment.date() if moment else None
    return lire_date(texte, format_date, fuseau)


def _heure(brut, format_date, fuseau: ZoneInfo):
    texte = _texte(brut)
    if texte is None:
        return None
    if format_date in FORMATS_COMPACTS:
        return _minute(lire_heure_compacte(texte, format_date))
    try:
        if format_date and format_date != FORMAT_UNIX:
            moment = datetime.strptime(texte, format_date)
            if moment.tzinfo and ("%Y" in format_date or "%y" in format_date):
                moment = moment.astimezone(fuseau)
            return _minute(moment.time())
        if not format_date:
            heure = lire_heure(texte)
            if heure:
                return _minute(heure)
    except ValueError:
        return None
    # Date et heure ISO, ou secondes depuis 1970.
    moment = lire_moment(texte, format_date, fuseau, None)
    return _minute(moment.astimezone(fuseau).time()) if moment else None


def _lecteurs(variable, fuseau: ZoneInfo):
    """(lecture d'une réponse, lecture d'une valeur de la condition)."""
    if variable.type == TypeVariable.date.value:
        return (
            lambda brut: _date(brut, variable.format_date, fuseau),
            lambda brut: _date(brut, None, fuseau),
        )
    if variable.type == TypeVariable.heure.value:
        return (
            lambda brut: _heure(brut, variable.format_date, fuseau),
            lambda brut: _heure(brut, None, fuseau),
        )
    if variable.type == TypeVariable.nombre.value:
        return _nombre, _nombre
    if variable.type == TypeVariable.liste.value:
        return code_comparable, code_comparable
    if variable.type == TypeVariable.choix_multiple.value:
        return _choix, code_comparable
    return _texte, _texte


def _valeurs(regle: dict, variable, lire) -> list:
    """Les valeurs de la règle, lues selon le type de la variable."""
    nom, operateur, valeur = variable.nom_source, regle["operator"], regle.get("value")
    if operateur in LISTES and isinstance(valeur, str):
        valeur = valeur.split(",")
    if not isinstance(valeur, list):
        valeur = [valeur]
    elif operateur not in LISTES:
        raise ConditionInvalide(f"« {operateur} » attend une seule valeur pour « {nom} ».")
    lues = [None if isinstance(v, bool) else lire(v) for v in valeur]
    if not lues or None in lues:
        raise ConditionInvalide(f"Valeur absente ou illisible pour « {nom} ».")
    return lues


def _predicat(regle: dict, variable, fuseau: ZoneInfo, verifier_modalites: bool):
    operateur, champ = regle["operator"], variable.nom_source
    if operateur not in OPERATEURS.get(variable.type, set()):
        raise ConditionInvalide(
            f"« {operateur} » est impossible sur « {champ} », de type {variable.type}."
        )
    lire_reponse, lire_valeur = _lecteurs(variable, fuseau)

    if operateur in SANS_VALEUR:
        absente = operateur == "is_null"
        return lambda reponses: (lire_reponse(reponses.get(champ)) is None) == absente

    valeurs = _valeurs(regle, variable, lire_valeur)
    if operateur in EGALITES and verifier_modalites and variable.modalites:
        modalites = {lire_valeur(m.valeur) for m in variable.modalites}
        if not set(valeurs) <= modalites:
            raise ConditionInvalide(f"Valeur hors des modalités de « {champ} ».")

    attendues, attendue = frozenset(valeurs), valeurs[0]
    if operateur in EGALITES:
        negatif = operateur.startswith("not_")
        if variable.type == TypeVariable.choix_multiple.value:
            def comparer(reponse):
                return bool(reponse & attendues) != negatif
        else:
            def comparer(reponse):
                return (reponse in attendues) != negatif
    elif operateur in TEXTUELS:
        fonction, cherche = TEXTUELS[operateur], attendue.casefold()

        def comparer(reponse):
            return fonction(reponse.casefold(), cherche)
    else:
        fonction = COMPARAISONS[operateur]

        def comparer(reponse):
            return fonction(reponse, attendue)

    def predicat(reponses):
        reponse = lire_reponse(reponses.get(champ))
        # Absente ou illisible : seul is_null est vrai, les négations aussi sont fausses.
        return reponse is not None and comparer(reponse)

    return predicat


def _est_groupe(noeud: dict) -> bool:
    return "rules" in noeud or "combinator" in noeud


def _verifier_structure(noeud, profondeur: int, compte: list):
    if not isinstance(noeud, dict) or not isinstance(noeud.get("id", ""), str):
        raise ConditionInvalide("Condition mal formée.")
    if _est_groupe(noeud):
        if set(noeud) - {"id", "combinator", "rules"}:
            raise ConditionInvalide("Un groupe contient seulement combinator et rules.")
        if noeud.get("combinator") not in ("and", "or"):
            raise ConditionInvalide("Un groupe se combine avec « and » ou « or ».")
        if not isinstance(noeud.get("rules"), list) or not noeud["rules"]:
            raise ConditionInvalide("Un groupe ne peut pas être vide.")
        if profondeur >= PROFONDEUR_MAX:
            raise ConditionInvalide(f"{PROFONDEUR_MAX} groupes imbriqués au maximum.")
        for enfant in noeud["rules"]:
            _verifier_structure(enfant, profondeur + 1, compte)
        return
    if set(noeud) - {"id", "field", "operator", "value"}:
        raise ConditionInvalide("Une règle contient seulement field, operator et value.")
    if not isinstance(noeud.get("field"), str) or not isinstance(noeud.get("operator"), str):
        raise ConditionInvalide("Une règle indique un champ (field) et un opérateur (operator).")
    if noeud["operator"] not in TOUS_LES_OPERATEURS:
        raise ConditionInvalide(f"Opérateur inconnu : « {noeud['operator']} ».")
    valeur = noeud.get("value")
    for element in valeur if isinstance(valeur, list) else [valeur]:
        if element is not None and not isinstance(element, (str, int, float)):
            raise ConditionInvalide("Une valeur est un texte, un nombre ou une liste.")
        if isinstance(element, float) and not math.isfinite(element):
            raise ConditionInvalide("Valeur illisible.")
    compte.append(noeud)
    if len(compte) > REGLES_MAX:
        raise ConditionInvalide(f"{REGLES_MAX} règles au maximum.")


def _assembler(noeud: dict, regle):
    if not _est_groupe(noeud):
        return regle(noeud)
    enfants = [_assembler(enfant, regle) for enfant in noeud["rules"]]
    combiner = any if noeud["combinator"] == "or" else all
    return lambda reponses: combiner(enfant(reponses) for enfant in enfants)


def valider(definition: dict, variables: list, fuseau: str) -> dict:
    """
    Pour une condition qu'on enregistre : refuse tout problème avec ConditionInvalide.
    Renvoie la définition, sans les caractères que PostgreSQL refuse.
    """
    _verifier_structure(definition, 0, [])
    definition = sans_caracteres_nuls(definition)
    if not _est_groupe(definition):
        raise ConditionInvalide("La condition doit être un groupe.")
    zone = ZoneInfo(fuseau)
    par_nom = {v.nom_source: v for v in variables}

    def regle(noeud):
        variable = par_nom.get(noeud["field"])
        if not variable or variable.absente_de_la_source:
            raise ConditionInvalide(f"Variable inconnue : « {noeud['field']} ».")
        if variable.repetee:
            raise ConditionInvalide(
                f"« {variable.nom_source} » est répétée dans un questionnaire : "
                "elle n'est pas encore acceptée dans un quota."
            )
        return _predicat(noeud, variable, zone, verifier_modalites=True)

    _assembler(definition, regle)
    return definition


def compiler(definition: dict, variables: list, fuseau: str):
    """
    Pour compter avec une condition enregistrée. Renvoie (predicat(reponses),
    signalements) : les variables ont pu changer depuis. Une variable disparue ne
    change pas le comptage ; une règle devenue inapplicable est toujours fausse.
    """
    zone = ZoneInfo(fuseau)
    par_nom = {v.nom_source: v for v in variables}
    signalements = []

    def regle(noeud):
        champ = noeud["field"]
        variable = par_nom.get(champ)
        if variable and variable.absente_de_la_source:
            signalements.append(f"La variable « {champ} » a disparu de la source.")
        try:
            if not variable:
                raise ConditionInvalide(f"Variable inconnue : « {champ} ».")
            if variable.repetee:
                raise ConditionInvalide(f"La variable « {champ} » est devenue répétée.")
            return _predicat(noeud, variable, zone, verifier_modalites=False)
        except ConditionInvalide as erreur:
            message = str(erreur)
            if variable and "est impossible sur" in message:
                message = (
                    f"La condition sur « {champ} » ne s'applique plus à son type : "
                    "elle n'est jamais vraie."
                )
            signalements.append(message)
            return lambda reponses: False

    predicat = _assembler(definition, regle)
    return predicat, list(dict.fromkeys(signalements))


MOIS = (
    "janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
    "octobre", "novembre", "décembre",
)
# (pour un nombre, pour une date ou une heure) ; {} reçoit la valeur.
PHRASES_COMPARAISON = {
    "greater_than": ("plus de {}", "après {}"),
    "less_than": ("moins de {}", "avant {}"),
    "greater_equal": ("{} ou plus", "{} ou après"),
    "less_equal": ("{} ou moins", "{} ou avant"),
}
PHRASES_TEXTE = {
    "contains": "contient « {} »",
    "begins_with": "commence par « {} »",
    "ends_with": "finit par « {} »",
}


def _enumerer(elements: list, liaison: str) -> str:
    if len(elements) < 2:
        return "".join(elements)
    return f"{', '.join(elements[:-1])} {liaison} {elements[-1]}"


def _ecrire_valeur(valeur, variable) -> str:
    texte = en_texte(valeur) or ""
    if not variable:
        return texte
    cherche = code_comparable(texte)
    for modalite in variable.modalites:
        if code_comparable(modalite.valeur) == cherche:
            return modalite.libelle
    if variable.type == TypeVariable.date.value:
        jour = lire_date(texte, None, ZoneInfo("UTC"))
        if jour:
            numero = "1er" if jour.day == 1 else str(jour.day)
            return f"le {numero} {MOIS[jour.month - 1]} {jour.year}"
    return texte


def _ecrire_regle(regle: dict, variable) -> str:
    operateur, valeur = regle["operator"], regle.get("value")
    nom = variable.libelle if variable else regle["field"]
    if operateur in SANS_VALEUR:
        return f"{nom} : {'sans' if operateur == 'is_null' else 'avec une'} réponse"
    if operateur in LISTES and isinstance(valeur, str):
        valeur = valeur.split(",")
    valeurs = [
        _ecrire_valeur(v, variable) for v in (valeur if isinstance(valeur, list) else [valeur])
    ]
    if operateur in ("equals", "in_list"):
        phrase = _enumerer(valeurs, "ou")
    elif operateur in ("not_equals", "not_in_list"):
        phrase = (
            f"autre que {valeurs[0]}" if len(valeurs) == 1
            else ", ".join(f"ni {v}" for v in valeurs)
        )
    elif operateur in PHRASES_TEXTE:
        phrase = PHRASES_TEXTE[operateur].format(valeurs[0])
    elif operateur in PHRASES_COMPARAISON:
        nombre, moment = PHRASES_COMPARAISON[operateur]
        temporel = variable and variable.type in (
            TypeVariable.date.value, TypeVariable.heure.value
        )
        phrase = (moment if temporel else nombre).format(valeurs[0])
    else:
        phrase = f"{operateur} {', '.join(valeurs)}"
    return f"{nom} : {phrase}"


def decrire(definition: dict, variables: list) -> str:
    """La condition en français simple : « Sexe : Femme et Âge : 60 ou plus »."""
    par_nom = {v.nom_source: v for v in variables}

    def ecrire(noeud: dict, imbrique: bool) -> str:
        if not _est_groupe(noeud):
            return _ecrire_regle(noeud, par_nom.get(noeud["field"]))
        liaison = " ou " if noeud["combinator"] == "or" else " et "
        texte = liaison.join(ecrire(enfant, True) for enfant in noeud["rules"])
        return f"({texte})" if imbrique and len(noeud["rules"]) > 1 else texte

    return ecrire(definition, False)
