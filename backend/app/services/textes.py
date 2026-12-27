# backend/app/services/textes.py
"""Règles communes des textes saisis : identifiants et textes libres."""

import re
import unicodedata

from app.services.conversion import sans_caracteres_nuls

IDENTIFIANT = re.compile(r"[A-Za-z][A-Za-z0-9._-]{2,29}")
REGLE_IDENTIFIANT = (
    "L'identifiant fait 3 à 30 caractères : lettres sans accent, chiffres, point, tiret "
    "ou tiret bas, en commençant par une lettre."
)
# Ne s'affichent pas, bien qu'Unicode les range avec les lettres, les signes ou les accents.
VIDES = set("\u034f\u115f\u1160\u17b4\u17b5\u2800\u3164\uffa0")


def nouvel_identifiant(valeur: str) -> str:
    """Un identifiant à créer, tel qu'il sera enregistré."""
    valeur = valeur.strip()
    if not IDENTIFIANT.fullmatch(valeur):
        raise ValueError(REGLE_IDENTIFIANT)
    return valeur.lower()


def _invisible(c: str) -> bool:
    return c.isspace() or c in VIDES or unicodedata.category(c) in ("Cc", "Cf", "Cs", "Co")


def _selecteur(c: str) -> bool:
    """Change le dessin du caractère qui précède : à garder à la fin d'un texte."""
    return "\ufe00" <= c <= "\ufe0f" or "\U000e0100" <= c <= "\U000e01ef"


def _nettoyer(valeur: str) -> str:
    valeur = sans_caracteres_nuls(valeur)
    debut, fin = 0, len(valeur)
    while debut < fin and (_invisible(valeur[debut]) or _selecteur(valeur[debut])):
        debut += 1
    while fin > debut and _invisible(valeur[fin - 1]):
        fin -= 1
    return valeur[debut:fin]


def texte_libre(valeur):
    """
    Noms, titres, messages : refuse un texte sans lettre ni chiffre visible, et retire
    les caractères invisibles ou de contrôle au début et à la fin.
    """
    if not isinstance(valeur, str):
        return valeur
    valeur = _nettoyer(valeur)
    if not any(unicodedata.category(c)[0] in "LN" and c not in VIDES for c in valeur):
        raise ValueError("Ce texte doit contenir au moins une lettre ou un chiffre.")
    return valeur


def texte_facultatif(valeur):
    """Comme texte_libre, mais un texte où rien ne se voit vaut une absence."""
    if isinstance(valeur, str) and not _nettoyer(valeur):
        return ""
    return texte_libre(valeur)
