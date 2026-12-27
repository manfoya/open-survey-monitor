# backend/app/connecteurs/cspro.py
"""
Connecteur CSPro : lit un serveur CSWeb et n'y écrit jamais.

Réglages : « adresse » et « dictionnaire » dans la configuration, « username » et
« password » dans le secret. Aucun message ne reprend ce que les bibliothèques
disent, qui peut contenir l'adresse.
"""

import json
import os
import re
import time
from urllib.parse import urlsplit

import requests

from app.connecteurs import Connecteur, ErreurSource
from app.connecteurs.cspro_format import NOM_CSPRO, lire_dictionnaire, lire_fiche

# Identifiants publics de l'application cliente, fixés par l'installation de CSWeb.
CLIENT = {"client_id": "cspro_android", "client_secret": "cspro"}
HOTES_LOCAUX = {"localhost", "127.0.0.1", "::1"}
PANNES_PASSAGERES = {500, 502, 503, 504}

FORME_INATTENDUE = (
    "CSWeb renvoie une réponse qui n'a pas la forme attendue (sa version a peut-être "
    "changé) : rien n'est lu."
)


class ConnecteurCSPro(Connecteur):
    DELAI_CONNEXION = 10
    DELAI_LECTURE = 60
    ESSAIS = 3
    PAUSE = 2
    # CSWeb ne renvoie jamais plus de 1 000 fiches à la fois.
    TAILLE_PAGE = 1000

    def __init__(self, config: dict, secret: dict):
        super().__init__(config, secret)
        self.session = requests.Session()
        self._jeton = None
        self._dictionnaire = None

    def tester_connexion(self) -> bool:
        # Le dictionnaire puis un comptage : les deux droits nécessaires.
        dictionnaire = self._lire_dictionnaire()
        self._compter(dictionnaire.nom, 0)
        return True

    def lister_variables(self) -> list:
        return self._lire_dictionnaire().variables()

    def lire_soumissions(self):
        """
        Par position croissante. Des fiches peuvent arriver ou changer pendant la
        lecture : on échoue seulement s'il en manque jusqu'à la dernière position lue.
        Les suivantes viendront à la synchro d'après.
        """
        dictionnaire = self._lire_dictionnaire()
        position, lues = 0, 0
        while True:
            positions, fiches = self._page(dictionnaire.nom, position)
            if not fiches:
                break
            yield [lire_fiche(dictionnaire, fiche) for fiche in fiches]
            position, lues = positions[-1], lues + len(fiches)
        if lues:
            total = self._compter(dictionnaire.nom, position)
            if lues < total:
                raise ErreurSource(
                    f"CSWeb annonce {total} fiches mais n'en a renvoyé que {lues} : "
                    "lecture incomplète."
                )

    # Lecture des fiches

    def _page(self, nom: str, apres: int):
        return self._demander_fiches(nom, {
            "content": "cases",
            "requestMetadata": True,
            "status": "notDeletedOnly",
            "limit": self.TAILLE_PAGE,
            "sort": {"order": "position", "ascending": True},
            "filter": {"type": "position", "operator": ">", "value": apres},
        })

    def _compter(self, nom: str, jusqua: int) -> int:
        return self._demander_fiches(nom, {
            "content": "count",
            "status": "notDeletedOnly",
            "filter": {"type": "position", "operator": "<=", "value": jusqua},
        })

    def _demander_fiches(self, nom: str, options: dict):
        """
        Seul usage de l'en-tête x-csw-cases-options. CSWeb le traite sans rien écrire,
        mais ne le documente pas : chaque réponse est vérifiée.
        Renvoie le nombre pour un comptage, sinon (positions, fiches).
        """
        corps = self._lire(
            f"/dictionaries/{nom}/cases", {"x-csw-cases-options": json.dumps(options)}
        )
        contenu = options["content"]
        try:
            corps = corps.json()
            if set(corps) - {"resultLimit", "metadata", contenu}:
                raise ValueError
            resultat = corps[contenu]
            if contenu == "count":
                if type(resultat) is not int or resultat < 0:
                    raise ValueError
                return resultat
            positions = [ligne["position"] for ligne in corps["metadata"]]
            if not isinstance(resultat, list) or len(resultat) != len(positions):
                raise ValueError
            # Un filtre ou un tri ignoré ferait tourner sans fin ou sauter des fiches.
            precedente = options["filter"]["value"]
            for position in positions:
                if type(position) is not int or position <= precedente:
                    raise ValueError
                precedente = position
            return positions, resultat
        except (ValueError, KeyError, TypeError):
            raise ErreurSource(FORME_INATTENDUE) from None

    def _lire_dictionnaire(self):
        if not self._dictionnaire:
            nom = self._reglage(self.config, "dictionnaire")
            if not NOM_CSPRO.fullmatch(nom):
                raise ErreurSource(
                    "Nom de dictionnaire invalide : lettres, chiffres et « _ » seulement."
                )
            reponse = self._lire(f"/dictionaries/{nom}")
            self._dictionnaire = lire_dictionnaire(reponse.content.decode("utf-8", "replace"))
        return self._dictionnaire

    # Échanges avec CSWeb

    def _reglage(self, source: dict, cle: str) -> str:
        valeur = source.get(cle)
        if not isinstance(valeur, str) or not valeur.strip():
            raise ErreurSource(
                "La source CSWeb n'est pas réglée : il faut l'adresse, le nom du "
                "dictionnaire, le nom d'utilisateur et le mot de passe."
            )
        return valeur if source is self.secret else valeur.strip()

    def _base(self) -> str:
        adresse = self._reglage(self.config, "adresse").rstrip("/")
        try:
            morceaux = urlsplit(adresse)
            morceaux.port
        except ValueError:
            raise ErreurSource("Adresse de CSWeb invalide.") from None
        local = (
            morceaux.scheme == "http" and morceaux.hostname in HOTES_LOCAUX
            # Réservé aux tests.
            and os.getenv("CSWEB_HTTP_LOCAL") == "1"
        )
        if morceaux.scheme != "https" and not local:
            raise ErreurSource("L'adresse de CSWeb doit commencer par https://.")
        if not morceaux.hostname or "@" in morceaux.netloc or morceaux.query or morceaux.fragment:
            raise ErreurSource("Adresse de CSWeb invalide.")
        return adresse if re.search(r"/api$", morceaux.path) else f"{adresse}/api"

    def _envoyer(self, methode: str, chemin: str, **arguments) -> requests.Response:
        """Un appel, avec des délais maximum et quelques essais sur panne passagère."""
        url = self._base() + chemin
        for essai in range(1, self.ESSAIS + 1):
            try:
                reponse = self.session.request(
                    methode, url, allow_redirects=False,
                    timeout=(self.DELAI_CONNEXION, self.DELAI_LECTURE), **arguments,
                )
            except requests.exceptions.SSLError:
                raise ErreurSource("Le certificat HTTPS du serveur CSWeb est refusé.") from None
            except requests.exceptions.Timeout:
                message = "Serveur CSWeb injoignable : il ne répond pas à temps."
            except requests.exceptions.RequestException:
                message = "Serveur CSWeb injoignable : vérifiez l'adresse et le réseau."
            else:
                if reponse.status_code not in PANNES_PASSAGERES:
                    if 300 <= reponse.status_code < 400:
                        raise ErreurSource(
                            "Le serveur redirige vers une autre adresse : "
                            "indiquez l'adresse définitive de CSWeb."
                        )
                    return reponse
                # CSWeb répond aussi 500 à certaines adresses fausses.
                message = (
                    f"CSWeb signale une erreur interne (HTTP {reponse.status_code}) : "
                    "vérifiez l'adresse, ou réessayez plus tard."
                )
            if essai < self.ESSAIS:
                time.sleep(self.PAUSE)
        raise ErreurSource(message)

    def _demander_jeton(self) -> str:
        reponse = self._envoyer("POST", "/token", json={
            **CLIENT, "grant_type": "password",
            "username": self._reglage(self.secret, "username"),
            "password": self._reglage(self.secret, "password"),
        }, headers={"Accept": "application/json"})
        if reponse.status_code in (400, 401):
            raise ErreurSource("Mauvais identifiants : CSWeb refuse ce compte ou ce mot de passe.")
        if reponse.status_code == 404:
            raise ErreurSource("Aucun serveur CSWeb à cette adresse.")
        if reponse.status_code != 200:
            raise ErreurSource(f"CSWeb répond de façon inattendue (HTTP {reponse.status_code}).")
        try:
            jeton = reponse.json()["credentials"]["access_token"]
            if not isinstance(jeton, str) or not jeton:
                raise ValueError
        except (ValueError, KeyError, TypeError):
            raise ErreurSource(FORME_INATTENDUE) from None
        return jeton

    def _lire(self, chemin: str, entetes: dict = None) -> requests.Response:
        """GET authentifié. Un jeton expiré est renouvelé une fois."""
        renouvele = False
        while True:
            self._jeton = self._jeton or self._demander_jeton()
            reponse = self._envoyer("GET", chemin, headers={
                "Authorization": f"Bearer {self._jeton}", "Accept": "application/json",
                **(entetes or {}),
            })
            if reponse.status_code != 401 or renouvele:
                break
            self._jeton, renouvele = None, True

        if reponse.status_code == 200:
            return reponse
        if reponse.status_code == 401:
            raise ErreurSource("CSWeb refuse le jeton qu'il vient de donner.")
        if reponse.status_code == 403:
            raise ErreurSource(
                "Droits insuffisants : le compte CSWeb doit pouvoir lire les dictionnaires "
                "et les données de ce dictionnaire."
            )
        if reponse.status_code == 404:
            try:
                inconnu = reponse.json()["code"] == "dictionary_not_found"
            except (ValueError, KeyError, TypeError):
                inconnu = False
            if inconnu:
                raise ErreurSource(
                    "Dictionnaire inconnu sur ce serveur CSWeb : vérifiez son nom."
                )
            raise ErreurSource("Aucun serveur CSWeb à cette adresse.")
        raise ErreurSource(f"CSWeb répond de façon inattendue (HTTP {reponse.status_code}).")
