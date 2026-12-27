import threading

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.main import app
from app.models.users import User
from app.services import comptes as regles_comptes
from tests.fabriques import MOT_DE_PASSE, admin, compte, enquete, entetes, membre

client = TestClient(app)
URL = "/api/v1/admin/comptes"


def test_an_admin_cannot_deactivate_or_delete_itself(db):
    moi = admin(db)
    admin(db, "second.fictif")
    url = f"{URL}/{moi.id}"

    assert client.patch(url, headers=entetes(moi), json={"est_actif": False}).status_code == 409
    assert client.delete(url, headers=entetes(moi)).status_code == 409


def test_two_admins_deactivating_each_other_leave_one_active(db):
    premier, second = admin(db), admin(db, "second.fictif")
    refus = []

    def en_meme_temps():
        with SessionLocal() as autre:
            try:
                regles_comptes.verrouiller_admins(autre, autre.get(User, second.id))
                autre.get(User, premier.id).est_actif = False
                autre.commit()
            except Exception as erreur:
                refus.append(getattr(erreur, "status_code", erreur))

    with SessionLocal() as session:
        regles_comptes.verrouiller_admins(session, session.get(User, premier.id))
        fil = threading.Thread(target=en_meme_temps)
        fil.start()
        fil.join(0.5)
        # Le second attend le verrou.
        assert fil.is_alive()
        session.get(User, second.id).est_actif = False
        session.commit()
    fil.join(10)

    assert refus == [403]
    db.expire_all()
    assert [u.username for u in db.query(User).filter(User.est_actif)] == ["admin.fictif"]


def test_an_unused_account_is_deleted(db):
    moi = admin(db)
    libre, autre_admin = compte(db, "libre"), admin(db, "second.fictif")

    liste = {c["username"]: c["supprimable"] for c in client.get(URL, headers=entetes(moi)).json()}
    assert liste["libre"] and liste["second.fictif"]
    for cible in [libre, autre_admin]:
        assert client.delete(f"{URL}/{cible.id}", headers=entetes(moi)).status_code == 204

    db.expire_all()
    assert [u.username for u in db.query(User)] == ["admin.fictif"]


def test_a_used_account_is_kept(db):
    moi = admin(db)
    objet = enquete(db)
    participant = membre(db, objet, "principale", 1).user
    acteur = admin(db, "second.fictif")
    client.post(
        URL, headers=entetes(acteur), json={"username": "recrue", "password": MOT_DE_PASSE}
    )
    ancien = admin(db, "ancien.fictif")
    ancien.anterieur_historique = True
    db.commit()

    for cible in [participant, acteur, ancien]:
        reponse = client.delete(f"{URL}/{cible.id}", headers=entetes(moi))
        assert reponse.status_code == 409, cible.username
    liste = {c["username"]: c["supprimable"] for c in client.get(URL, headers=entetes(moi)).json()}
    assert [nom for nom, oui in liste.items() if oui] == ["admin.fictif", "recrue"]
