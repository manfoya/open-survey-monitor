# backend/app/connecteurs/__init__.py
"""
Interface commune des connecteurs et registre par type de source.

Un connecteur lit une source et n'y écrit jamais. Le reste de l'application ne
connaît que cette interface.
"""

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Iterator

from app.core.secret_source import dechiffrer
from app.models.donnees import TypeVariable

logger = logging.getLogger(__name__)


class ErreurSource(Exception):
    """Problème de lecture, avec un message destiné à l'utilisateur."""


@dataclass
class VariableSource:
    nom: str
    libelle: str
    type: str = "texte"
    # Couples (valeur, libellé).
    modalites: list = field(default_factory=list)
    # Vrai si un questionnaire en contient plusieurs réponses.
    repetee: bool = False

    def __post_init__(self):
        if self.type not in [t.value for t in TypeVariable]:
            raise ErreurSource(
                f"La variable « {self.nom} » a un type inconnu : « {self.type} »."
            )


@dataclass
class SoumissionSource:
    id_source: str
    reponses: dict
    # Vrai si la source dit que le questionnaire n'est pas terminé.
    partielle: bool = False
    # Rempli si la source ne sait pas lire ce questionnaire : la raison, sans aucune réponse.
    illisible: str = ""


class Connecteur(ABC):
    def __init__(self, config: dict, secret: dict):
        self.config = config
        self.secret = secret

    @abstractmethod
    def tester_connexion(self) -> bool:
        """Dit si la source répond."""

    @abstractmethod
    def lister_variables(self) -> list:
        """Les VariableSource du questionnaire."""

    @abstractmethod
    def lire_soumissions(self) -> Iterator[list]:
        """Toutes les SoumissionSource, brutes, par lots et dans un ordre fixe."""


# {type_source: classe de Connecteur}
REGISTRE: dict = {}


def creer_connecteur(enquete) -> Connecteur:
    classe = REGISTRE.get(enquete.type_source.value)
    if not classe:
        raise ErreurSource("Aucun connecteur n'est disponible pour ce type de source.")
    if enquete.config_source is None and enquete.secret_source is None:
        raise ErreurSource("La source de cette enquête n'est pas réglée.")
    try:
        secret = dechiffrer(enquete.secret_source) if enquete.secret_source else {}
    except ValueError as erreur:
        raise ErreurSource(str(erreur)) from None
    return classe(enquete.config_source or {}, secret)


def message_sans_source(enquete, erreur: Exception) -> str:
    """
    Message d'une erreur, sans rien de la source. Une erreur imprévue peut contenir
    n'importe quoi : on ne garde que son type, y compris dans le journal.
    """
    if not isinstance(erreur, ErreurSource):
        logger.error("Erreur interne sur l'enquête %s : %s", enquete.id, type(erreur).__name__)
        return f"Erreur interne ({type(erreur).__name__})."

    message = str(erreur)
    sensibles = list(_textes(enquete.config_source or {}))
    if enquete.secret_source:
        try:
            sensibles += _textes(dechiffrer(enquete.secret_source))
        except ValueError:
            pass
    for valeur in sorted(sensibles, key=len, reverse=True):
        message = message.replace(valeur, "***")
    return message


def _textes(valeur):
    if isinstance(valeur, dict):
        valeur = list(valeur.values())
    if isinstance(valeur, list):
        for element in valeur:
            yield from _textes(element)
    elif isinstance(valeur, str) and len(valeur) >= 3:
        yield valeur


# En fin de module : les connecteurs s'appuient sur ce qui précède.
from app.connecteurs.cspro import ConnecteurCSPro  # noqa: E402

REGISTRE["cspro"] = ConnecteurCSPro
