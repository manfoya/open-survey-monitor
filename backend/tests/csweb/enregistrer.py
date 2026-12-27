"""
Refait les réponses enregistrées des tests rapides à partir du CSWeb de test :
    cd backend && python -m tests.csweb.enregistrer
"""

import json

import requests

from tests.csweb_fictif import (
    ADRESSE, DICTIONNAIRE, EXEMPLES, LECTEUR, SANS_DONNEES, ServeurDeTest, fiche,
)

CLIENT = {"client_id": "cspro_android", "client_secret": "cspro", "grant_type": "password"}


def noter(reponse) -> dict:
    corps = reponse.json()
    if "credentials" in corps:
        corps["credentials"].update(access_token="jeton-fictif", refresh_token="jeton-fictif")
        corps["user"]["id"] = "00000000-0000-0000-0000-000000000000"
    return {"statut": reponse.status_code, "corps": corps}


def jeton(compte: dict):
    return requests.post(f"{ADRESSE}/api/token", json={**CLIENT, **compte}, timeout=30)


def demander(compte: dict, chemin: str, options: dict = None):
    entetes = {"Authorization": f"Bearer {jeton(compte).json()['credentials']['access_token']}"}
    if options:
        entetes["x-csw-cases-options"] = json.dumps(options)
    return requests.get(f"{ADRESSE}/api{chemin}", headers=entetes, timeout=30)


def page(apres: int, limite: int = 2):
    return demander(LECTEUR, f"/dictionaries/{DICTIONNAIRE}/cases", {
        "content": "cases", "requestMetadata": True, "status": "notDeletedOnly",
        "limit": limite, "sort": {"order": "position", "ascending": True},
        "filter": {"type": "position", "operator": ">", "value": apres},
    })


def main():
    serveur = ServeurDeTest()
    serveur.vider()
    serveur.envoyer([
        fiche(1), fiche(2, partielle=True), fiche(3, supprimee=True),
        fiche(4, HH_GPS_LATITUDE=None, HH_TENURE="MISSING"),
    ])
    echanges = {"jeton": noter(jeton(LECTEUR))}
    premiere = page(0)
    deuxieme = page(premiere.json()["metadata"][-1]["position"])
    derniere = deuxieme.json()["metadata"][-1]["position"]
    echanges |= {
        "page_1": noter(premiere),
        "page_2": noter(deuxieme),
        "page_vide": noter(page(derniere)),
        "comptage": noter(demander(LECTEUR, f"/dictionaries/{DICTIONNAIRE}/cases", {
            "content": "count", "status": "notDeletedOnly",
            "filter": {"type": "position", "operator": "<=", "value": derniere},
        })),
        "mauvais_identifiants": noter(jeton({**LECTEUR, "password": "Faux-mot-de-passe"})),
        "dictionnaire_inconnu": noter(demander(LECTEUR, "/dictionaries/INCONNU")),
        "droits_insuffisants": noter(
            demander(SANS_DONNEES, f"/dictionaries/{DICTIONNAIRE}/cases", {"content": "count"})
        ),
        "jeton_refuse": noter(requests.get(
            f"{ADRESSE}/api/dictionaries/{DICTIONNAIRE}",
            headers={"Authorization": "Bearer jeton-faux"}, timeout=30,
        )),
    }
    fichier = EXEMPLES / "csweb_reponses.json"
    fichier.write_text(json.dumps(echanges, indent=1, ensure_ascii=False) + "\n")
    serveur.vider()
    print(f"{fichier} : {len(echanges)} réponses enregistrées.")


if __name__ == "__main__":
    main()
