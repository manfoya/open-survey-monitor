import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.textes import texte_facultatif, texte_libre
from tests.fabriques import ADMIN_URL, admin, entetes

client = TestClient(app)


@pytest.mark.parametrize("texte", [
    "", "   ", "...", "- ?", "\u200b", "\u3164\u3164", "\u2800", "\x00\x07", "🙂", "\u0301",
])
def test_a_text_without_visible_letter_or_digit_is_refused(texte):
    with pytest.raises(ValueError, match="lettre ou un chiffre"):
        texte_libre(texte)


@pytest.mark.parametrize("saisi, garde", [
    ("\u200b\ufeff Enquête à Zé \u202e\x07\n", "Enquête à Zé"),
    ("Ligne 1\r\n\r\nLigne 2", "Ligne 1\r\n\r\nLigne 2"),
    ("e\u0301te\u0301", "e\u0301te\u0301"),
    ("\ufe0fZone 2 ✔\ufe0f", "Zone 2 ✔\ufe0f"),
    ("7", "7"),
])
def test_invisible_ends_are_removed_and_the_rest_is_kept(saisi, garde):
    assert texte_libre(saisi) == garde


def test_an_optional_text_where_nothing_shows_is_absent():
    assert texte_facultatif(" \u200b ") == ""
    with pytest.raises(ValueError):
        texte_facultatif("...")


def test_the_api_applies_the_rule_to_a_name(db):
    moi = admin(db)

    refus = client.post(
        ADMIN_URL, headers=entetes(moi), json={"nom": "\u200b...", "type_source": "cspro"}
    )
    cree = client.post(
        ADMIN_URL, headers=entetes(moi), json={"nom": "\u200bEnquête été ", "type_source": "cspro"}
    )

    assert refus.status_code == 422
    assert cree.json()["nom"] == "Enquête été"
