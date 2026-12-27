from fastapi.testclient import TestClient

from app.main import app
from tests.fabriques import ADMIN_URL, MOT_DE_PASSE, admin, compte, entetes

client = TestClient(app)
URL = "/api/v1/admin/historique"
SECRET = "secret-fictif-tres-reconnaissable"


def lire(moi, page=1):
    return client.get(URL, headers=entetes(moi), params={"page": page}).json()


def test_admin_actions_are_traced_without_any_password(db):
    moi = admin(db)
    h = entetes(moi)
    nouveau = client.post(
        "/api/v1/admin/comptes", headers=h, json={"username": "chef", "password": MOT_DE_PASSE}
    ).json()
    client.patch(
        f"/api/v1/admin/comptes/{nouveau['id']}", headers=h, json={"password": SECRET}
    )
    enquete = client.post(
        ADMIN_URL, headers=h, json={"nom": "Enquête Alpha", "type_source": "cspro"}
    ).json()
    url = f"{ADMIN_URL}/{enquete['id']}"
    client.put(f"{url}/responsable", headers=h, json={"username": "chef"})
    niveau = client.post(f"{url}/niveaux", headers=h, json={"nom": "Agent"}).json()
    client.patch(f"{url}/niveaux/{niveau['id']}", headers=h, json={"droits": ["collecter"]})
    # Rien ne change : rien n'est écrit.
    client.patch(f"{url}/niveaux/{niveau['id']}", headers=h, json={"droits": ["collecter"]})
    client.put(f"{url}/source", headers=h, json={
        "config": {"adresse": f"https://u:{SECRET}@exemple.invalid"},
        "secret": {"username": "lecteur", "password": SECRET},
    })
    client.patch(url, headers=h, json={"nom": "Enquête Beta"})

    reponse = client.get(URL, headers=h)

    actions = [e["action"] for e in reversed(reponse.json()["elements"])]
    assert actions == [
        "Compte créé", "Mot de passe changé", "Enquête créée", "Responsable principal nommé",
        "Niveau ajouté", "Niveau modifié", "Source réglée", "Enquête renommée",
    ]
    assert SECRET not in reponse.text and MOT_DE_PASSE not in reponse.text
    renommee = reponse.json()["elements"][0]
    assert renommee["acteur"] == "admin.fictif"
    assert renommee["enquete"] == "Enquête Beta"
    assert renommee["detail"] == "Ancien nom : Enquête Alpha"


def test_history_is_paged_read_only_and_for_admins(db):
    moi = admin(db)
    for i in range(51):
        client.post(ADMIN_URL, headers=entetes(moi), json={"nom": f"E {i}", "type_source": "cspro"})

    premiere, seconde = lire(moi), lire(moi, 2)

    assert (premiere["total"], len(premiere["elements"]), len(seconde["elements"])) == (51, 50, 1)
    assert client.get(URL, headers=entetes(compte(db, "personne"))).status_code == 403
    for methode in ["post", "put", "patch", "delete"]:
        assert client.request(methode, URL, headers=entetes(moi)).status_code == 405
