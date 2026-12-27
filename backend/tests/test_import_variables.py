import pytest
from fastapi.testclient import TestClient

from app.connecteurs import ErreurSource, VariableSource
from app.main import app
from app.models.donnees import Synchro, VariableEnquete
from app.models.enquetes import StatutEnquete
from tests.fabriques import ADMIN_URL, admin, enquete, entetes, membre, url
from tests.source_fictive import ADRESSE, SECRET, regler, source  # noqa: F401

client = TestClient(app)


@pytest.fixture
def base(db, source):
    objet = regler(db, enquete(db))
    chef = membre(db, objet, "principale.fictive", 1)
    agent = membre(db, objet, "agent.fictif", 2, chef)
    return objet, chef, agent, admin(db)


def importer(objet, user):
    racine = f"{ADMIN_URL}/{objet.id}" if user.est_admin else url(objet)
    return client.post(f"{racine}/variables/importer", headers=entetes(user))


@pytest.mark.parametrize("qui", ["admin", "responsable"])
def test_variables_are_imported_in_preparation_without_a_sync(db, base, source, qui):
    objet, chef, _, moi = base
    source.variables = [VariableSource("q1", "Question", "liste", [("1", "Oui"), ("2", "Non")])]

    reponse = importer(objet, moi if qui == "admin" else chef.user)

    assert reponse.json() == {"importees": 1, "nouvelles": ["q1"], "absentes": []}
    assert SECRET["password"] not in reponse.text and ADRESSE not in reponse.text
    assert db.query(Synchro).count() == 0
    variables = client.get(url(objet, "/variables"), headers=entetes(chef.user)).json()
    assert variables[0]["modalites"][1] == {"valeur": "2", "libelle": "Non"}


def test_import_requires_the_right_to_manage_rules(base):
    objet, _, agent, _ = base

    assert importer(objet, agent.user).status_code == 403
    assert client.get(url(objet, "/variables"), headers=entetes(agent.user)).status_code == 403


def test_missing_variable_is_flagged_and_settings_are_kept(db, base, source):
    objet, chef, _, _ = base
    importer(objet, chef.user)
    q1 = db.query(VariableEnquete).filter_by(nom_source="q1").one()
    q1.libelle = "Mon libellé"
    db.commit()
    complet = list(source.variables)

    source.variables = [v for v in complet if v.nom != "q1"]
    assert importer(objet, chef.user).json()["absentes"] == ["q1"]
    db.refresh(q1)
    assert (q1.absente_de_la_source, q1.libelle) == (True, "Mon libellé")

    source.variables = complet
    assert importer(objet, chef.user).json()["absentes"] == []
    db.refresh(q1)
    assert (q1.absente_de_la_source, q1.libelle) == (False, "Mon libellé")


def test_member_gets_no_detail_about_the_source(base, source):
    objet, chef, _, moi = base
    source.erreur = ErreurSource("Dictionnaire introuvable sur le serveur")

    pour_membre = importer(objet, chef.user)
    pour_admin = importer(objet, moi)

    assert (pour_membre.status_code, pour_admin.status_code) == (502, 502)
    assert "Dictionnaire" not in pour_membre.text
    assert "Dictionnaire" in pour_admin.text


def test_finished_survey_cannot_import(db, base):
    objet, chef, _, moi = base
    objet.statut = StatutEnquete.terminee
    db.commit()

    assert importer(objet, chef.user).status_code == 409
    assert importer(objet, moi).status_code == 409
