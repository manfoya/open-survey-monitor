"""
Fiches fictives pour le CSWeb de test, et de quoi les y envoyer.

Les fiches suivent l'écriture de CSPro 8 (zCaseO/CaseJsonSerializer.cpp) : « key »,
« uuid », « label », « deleted », « partialSave », le niveau sous son nom, « clock ».
Chaque réponse est {"code": ...} ; une réponse vide est {} ; un enregistrement est
toujours une liste, absente s'il n'a aucune occurrence.
"""

import uuid
from pathlib import Path

import requests

ADRESSE = "http://localhost:8083"
DICTIONNAIRE = "PSC_HOUSEHOLD_DICT"
EXEMPLES = Path(__file__).parent / "exemples"
# Comptes créés par tests/csweb/preparer.php, fictifs.
ADMIN = {"username": "admin", "password": "Admin-fictif-1"}
LECTEUR = {"username": "lecteur", "password": "Lecture-fictive-1"}
SANS_DONNEES = {"username": "sans_donnees", "password": "Sans-donnees-fictif-1"}


def codes(**reponses) -> dict:
    return {nom: {} if v is None else {"code": v} for nom, v in reponses.items()}


def fiche(numero: int, *, partielle=False, supprimee=False, revision=1, **reponses) -> dict:
    """Une fiche de ménage. Le même numéro donne toujours le même identifiant."""
    valeurs = {
        "HH_INTERVIEWER_CODE": "A1", "HH_START_INTERVIEW_TIME": 1767603600,
        "HH_END_INTERVIEW_TIME": 1767605400, "HH_GPS_LATITUDE": 6.37,
        "HH_GPS_LONGITUDE": 2.42, "HH_TENURE": 1, **reponses,
    }
    metadonnees = {n: valeurs.pop(n) for n in list(valeurs) if n != "HH_TENURE"}
    resultat = {
        "key": f"0101001A{numero:05d}",
        "uuid": str(uuid.uuid5(uuid.NAMESPACE_URL, f"fiche-fictive-{numero}")),
        "label": f"Ménage fictif {numero}",
    }
    if supprimee:
        resultat["deleted"] = True
    if partielle:
        resultat["partialSave"] = {"mode": "add", "name": "HH_TENURE"}
    resultat["HOUSEHOLD_QUEST"] = {
        **codes(HH_PROVINCE=1, HH_DISTRICT=1, HH_EA=1, HH_SEGMENT="A", HH_NUMBER=numero),
        "POPULATION_RECORD": [
            codes(HH_NAME="Awa Fictive", HH_SEX=2, HH_AGE=30),
            codes(HH_NAME="Koffi Fictif", HH_SEX=1, HH_AGE=None),
        ],
        "DWELLING_UNIT_RECORD": [codes(**valeurs)],
        "METADATA_RECORD": [codes(**metadonnees)],
    }
    resultat["clock"] = [{"deviceId": "0a0027000009", "revision": revision}]
    return resultat


class ServeurDeTest:
    """Ce que fait l'administrateur du CSWeb de test : jamais le connecteur."""

    def __init__(self, adresse: str = ADRESSE):
        self.api = f"{adresse}/api"
        reponse = requests.post(f"{self.api}/token", json={
            "client_id": "cspro_android", "client_secret": "cspro",
            "grant_type": "password", **ADMIN,
        }, timeout=30)
        reponse.raise_for_status()
        self.entetes = {
            "Authorization": f"Bearer {reponse.json()['credentials']['access_token']}",
            "x-csw-device": "0" * 32,
        }

    def _appeler(self, methode: str, chemin: str, **arguments):
        entetes = {**self.entetes, **arguments.pop("headers", {})}
        reponse = requests.request(
            methode, self.api + chemin, headers=entetes, timeout=300, **arguments
        )
        reponse.raise_for_status()
        return reponse

    def publier(self, dictionnaire: str):
        self._appeler("POST", "/dictionaries/", data=dictionnaire.encode(),
                      headers={"Content-Type": "text/plain"})

    def envoyer(self, fiches: list, nom: str = DICTIONNAIRE):
        for debut in range(0, len(fiches), 500):
            self._appeler("POST", f"/dictionaries/{nom}/cases", json=fiches[debut:debut + 500])

    def vider(self, nom: str = DICTIONNAIRE):
        self._appeler("DELETE", f"/dictionaries/{nom}/data",
                      headers={"x-csw-data-delete-dashboard": "true"})

    def revision(self, nom: str = DICTIONNAIRE):
        """Dernière entrée de l'historique des synchronisations de CSWeb."""
        return self._appeler("GET", f"/dictionaries/{nom}/metadata").json().get("maxRevision")
