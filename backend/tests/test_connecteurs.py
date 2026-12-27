import logging

import pytest
from fastapi.testclient import TestClient

from app.connecteurs import ErreurSource
from app.main import app
from tests.fabriques import ADMIN_URL, admin, enquete, entetes, membre
from tests.source_fictive import ADRESSE, SECRET, regler, source  # noqa: F401

client = TestClient(app)


@pytest.fixture
def base(db):
    objet = regler(db, enquete(db))
    return objet, admin(db)


def appeler_test(objet, user):
    return client.post(f"{ADMIN_URL}/{objet.id}/source/tester", headers=entetes(user))


def test_admin_tests_the_connection_of_a_survey_in_preparation(base, source):
    assert appeler_test(*base).json() == {"ok": True, "message": None}


def test_only_the_admin_tests_the_connection(db, base, source):
    chef = membre(db, base[0], "principale.fictive", 1)

    assert appeler_test(base[0], chef.user).status_code == 403


def test_failure_message_hides_the_source(base, source):
    source.erreur = ErreurSource(f"Refus de {ADRESSE} avec {SECRET['password']}")

    reponse = appeler_test(*base).json()

    assert reponse == {"ok": False, "message": "Refus de *** avec ***"}


def test_unexpected_error_keeps_only_its_type(base, source, caplog):
    source.erreur = RuntimeError(SECRET["password"])

    with caplog.at_level(logging.ERROR):
        reponse = appeler_test(*base)

    assert reponse.json()["message"] == "Erreur interne (RuntimeError)."
    assert SECRET["password"] not in reponse.text + caplog.text


def test_without_connector_the_test_fails_cleanly(db, base):
    base[0].type_source = "kobo"
    db.commit()

    assert "Aucun connecteur" in appeler_test(*base).json()["message"]


def test_source_not_set(db, source):
    assert "pas réglée" in appeler_test(enquete(db), admin(db)).json()["message"]
