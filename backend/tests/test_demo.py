"""Données de démonstration."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import demo
from app.main import app
from app.models.donnees import EtatSynchro, Soumission, Synchro
from app.models.enquetes import Enquete
from app.models.users import User
from app.services.evaluations import etat_de
from tests.fabriques import compte, enquete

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
    jours = {f.date_entretien for f in fiches}
    assert 0 < (date.today() - max(jours)).days <= 3 and (date.today() - min(jours)).days <= 8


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
