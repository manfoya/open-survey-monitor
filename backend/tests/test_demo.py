"""Données de démonstration, telles que chaque rôle les voit, et remise à zéro."""

import re
from datetime import date, time
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

from app import demo
from app.core.database import engine
from app.core.demo import RIEN_ENREGISTRE, ROLES
from app.main import app
from app.models.controles import Evaluation
from app.models.donnees import EtatSynchro, Soumission, Synchro
from app.models.enquetes import Enquete
from app.models.users import User
from app.services.evaluations import etat_de
from tests.fabriques import compte, enquete, entetes, routes

client = TestClient(app)


def photo(db):
    db.expire_all()
    return [
        (s.id_source, s.validite, s.statut, s.supprimee_le, s.reponses)
        for s in db.query(Soumission).order_by(Soumission.id)
    ]


def test_fills_an_empty_base(db):
    mots_de_passe = demo.remplir(db)

    for identifiant in demo.AFFICHES:
        reponse = client.post(
            "/api/v1/auth/login",
            data={"username": identifiant, "password": mots_de_passe[identifiant]},
        )
        assert reponse.status_code == 200
    assert len(set(mots_de_passe.values())) == len(mots_de_passe)

    fiches = db.query(Soumission).all()
    assert {etat_de(f.statut, f.validite).value for f in fiches} == {
        "valide", "invalide", "a_evaluer", "partiel", "refus", "statut_vide"
    }


def test_no_sync_is_left_to_run_and_a_manual_one_changes_nothing(db):
    demo.remplir(db)
    assert db.query(Enquete).filter(Enquete.synchro_intervalle_minutes.isnot(None)).count() == 0
    assert {s.etat for s in db.query(Synchro)} == {EtatSynchro.reussie}
    avant = photo(db)
    menages = db.query(Enquete).filter_by(nom="Ménages 2026").one()

    from tests.source_fictive import synchroniser
    synchro = synchroniser(db, menages)

    assert synchro.etat == EtatSynchro.echec
    assert photo(db) == avant


@pytest.mark.parametrize("deja", [compte, enquete])
def test_refuses_a_base_that_holds_data(db, deja):
    deja(db, "existant.fictif") if deja is compte else deja(db)
    nombre = db.query(User).count()

    with pytest.raises(demo.BaseNonVide):
        demo.remplir(db)

    assert db.query(User).count() == nombre


LUNDI, SAMEDI, DIMANCHE = date(2026, 12, 28), date(2027, 1, 2), date(2027, 1, 3)


@pytest.mark.parametrize("aujourdhui, dernier", [(LUNDI, LUNDI), (DIMANCHE, SAMEDI)])
def test_the_last_day_is_today_and_ends_at_eleven(db, aujourdhui, dernier):
    demo.remplir(db, aujourdhui)

    fiches = db.query(Soumission).all()
    assert max(f.date_entretien for f in fiches) == dernier
    fuseau = ZoneInfo(demo.FUSEAU)
    du_jour = [f for f in fiches if f.date_entretien == dernier]
    assert len({f.membre_id for f in du_jour}) == 6
    for fiche in du_jour:
        assert fiche.debut.astimezone(fuseau).time() >= time(8)
        assert fiche.fin.astimezone(fuseau).time() <= time(11)

    # La fiche de Codjo : 3 minutes, 400 m hors zone, invalide et sans décision.
    [codjo] = [f for f in fiches if f.id_source == demo.FICHE_DE_CODJO]
    assert codjo in du_jour and codjo.validite.value == "invalide"
    assert db.query(Evaluation).filter_by(soumission_id=codjo.id).count() == 0
    assert db.query(Evaluation).count() == 3
    menages = db.query(Enquete).filter_by(nom="Ménages 2026").one()
    carine = entetes(db.query(User).filter_by(username="carine").one())
    base = f"/api/v1/enquetes/{menages.id}/soumissions"
    fiche = client.get(f"{base}/{codjo.id}", headers=carine).json()
    assert fiche["agent"] == "codjo"
    assert [p["titre"] for p in fiche["problemes"]] == ["Durée trop courte", "Hors zone"]
    assert fiche["problemes"][0]["detail"].startswith("3 minutes")
    assert fiche["position"]["texte"] == "À 400 m de la zone Cadjèhoun."
    # Carine a toujours quelque chose à évaluer.
    assert client.get(f"{base}/a-evaluer", headers=carine).json()["total"] > 0


@pytest.fixture
def portail(db, monkeypatch):
    monkeypatch.setenv("DEMO", "1")
    demo.remplir(db)
    db.commit()

    def entrer(role):
        reponse = client.post("/api/v1/auth/demo", json={"role": role})
        return {"Authorization": f"Bearer {reponse.json()['access_token']}"}

    return entrer


def adresses(db):
    """Toutes les routes, avec de vrais identifiants de l'enquête Ménages."""
    menages = db.query(Enquete).filter_by(nom="Ménages 2026").one()
    fiche = db.query(Soumission).filter_by(id_source=demo.FICHE_DE_CODJO).one()
    ids = {"enquete_id": menages.id, "soumission_id": fiche.id}
    for methode, chemin in routes(app.router):
        yield methode, re.sub(r"{(\w+).*?}", lambda m: str(ids.get(m[1], 1)), chemin)


@pytest.mark.parametrize("role", ROLES)
def test_each_role_writes_nothing(db, portail, role):
    """Ni les écritures, refusées, ni aucune lecture ne changent la base."""
    jeton = portail(role)
    ecritures = []

    def noter(conn, curseur, requete, *_):
        if re.match(r"\s*(INSERT|UPDATE|DELETE|TRUNCATE)\b", requete, re.IGNORECASE):
            ecritures.append(requete)

    lues = 0
    event.listen(engine, "before_cursor_execute", noter)
    try:
        for methode, chemin in list(adresses(db)):
            if chemin in ("/openapi.json", "/api/v1/auth/demo") or methode == "HEAD":
                continue
            semaine = {"du": LUNDI, "au": SAMEDI} if chemin.endswith("agents-par-jour") else None
            reponse = client.request(methode, chemin, headers=jeton, params=semaine)
            if methode != "GET" or chemin.endswith("/export.xlsx"):
                assert reponse.status_code == 403, chemin
                assert reponse.json()["detail"] == RIEN_ENREGISTRE
            else:
                assert reponse.status_code in (200, 403, 404), (chemin, reponse.text)
                lues += reponse.status_code == 200 and "/enquetes/" in chemin
    finally:
        event.remove(engine, "before_cursor_execute", noter)
    assert ecritures == []
    assert lues >= 12


@pytest.fixture
def base_reservee(monkeypatch):
    """La base de test, prise pour une base de démonstration."""
    monkeypatch.setattr(demo, "base_reservee", lambda: True)
    monkeypatch.setenv("DEMO", "1")


def test_the_reset_needs_its_base_and_the_demo_mode(db, monkeypatch):
    compte(db, "existant.fictif")
    monkeypatch.setenv("DEMO", "1")
    with pytest.raises(SystemExit, match="doit finir par _demo"):
        demo.main(["--recommencer"])

    monkeypatch.setattr(demo, "base_reservee", lambda: True)
    monkeypatch.setenv("DEMO", "")
    with pytest.raises(SystemExit, match="il faut DEMO=1"):
        demo.main(["--recommencer"])

    assert [u.username for u in db.query(User)] == ["existant.fictif"]


def test_the_reset_gives_the_same_addresses_and_closes_sessions(db, portail, base_reservee, capsys):
    jeton = portail("agent")
    avant = [(s.id, s.id_source, s.validite) for s in db.query(Soumission).order_by(Soumission.id)]
    db.commit()

    demo.main(["--recommencer"])

    db.expire_all()
    assert avant == [
        (s.id, s.id_source, s.validite) for s in db.query(Soumission).order_by(Soumission.id)
    ]
    assert client.get("/api/v1/auth/moi", headers=jeton).status_code == 401
    assert client.get("/api/v1/auth/moi", headers=portail("agent")).status_code == 200
    # Le journal du cron ne reçoit aucun mot de passe.
    assert capsys.readouterr().out == "Démonstration remise à zéro.\n"


def test_a_failed_reset_says_so_and_running_it_again_repairs(db, base_reservee, monkeypatch):
    def panne(*_):
        raise RuntimeError("panne fictive")

    with monkeypatch.context() as patch:
        # Après la synchro, qui enregistre déjà une partie des données.
        patch.setattr(demo, "_quotas", panne)
        with pytest.raises(SystemExit) as sortie:
            demo.main(["--recommencer"])
    # Un texte : Python l'écrit sur la sortie d'erreur et finit avec le code 1.
    assert "a échoué : RuntimeError, panne fictive" in sortie.value.code
    assert "Relancez la même commande" in sortie.value.code
    assert db.query(Soumission).count() > 0
    db.commit()

    demo.main(["--recommencer"])

    assert db.query(Evaluation).count() == 3
    assert {s.etat for s in db.query(Synchro)} == {EtatSynchro.reussie}
