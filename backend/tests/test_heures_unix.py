from datetime import date, datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.conversion import convertir
from tests.fabriques import enquete, entetes, membre, url, variable

client = TestClient(app)
FUSEAU = "Africa/Porto-Novo"  # UTC+1


def variables(format_date, avec_date=False):
    lignes = [SimpleNamespace(nom_source="debut", fonction="debut", format_date=format_date, repetee=False)]
    if avec_date:
        lignes.append(SimpleNamespace(nom_source="date", fonction="date", format_date=None, repetee=False))
    return lignes


def convertit(valeur, format_date="unix", **options):
    return convertir({"debut": valeur, "date": "hier"}, variables(format_date, **options), FUSEAU)


@pytest.mark.parametrize("valeur", ["1560777888", 1560777888, 1560777888.0])
def test_unix_seconds_are_utc(valeur):
    colonnes = convertit(valeur).colonnes

    assert colonnes["debut"] == datetime(2019, 6, 17, 13, 24, 48, tzinfo=timezone.utc)
    assert colonnes["date_entretien"] == date(2019, 6, 17)


def test_day_near_midnight_is_the_one_of_the_survey_timezone():
    # 23:30 UTC le 4 janvier : déjà le 5 à Porto-Novo.
    secondes = int(datetime(2026, 1, 4, 23, 30, tzinfo=timezone.utc).timestamp())

    assert convertit(secondes).colonnes["date_entretien"] == date(2026, 1, 5)


@pytest.mark.parametrize("valeur, format_date", [
    ("1560777888", None),            # jamais deviné
    ("1560777888000", "unix"),       # millisecondes
    ("-5", "unix"), ("midi", "unix"),
])
def test_unix_is_never_guessed(valeur, format_date):
    resultat = convertit(valeur, format_date)

    assert resultat.colonnes["debut"] is None
    assert "date_illisible" in resultat.anomalies


def test_an_unreadable_date_variable_is_not_replaced_by_the_start():
    assert convertit("1560777888", avec_date=True).colonnes["date_entretien"] is None


@pytest.mark.parametrize("fonction, code", [("debut", 200), ("fin", 200), ("date", 400)])
def test_the_manager_chooses_unix_for_start_and_end_only(db, fonction, code):
    objet = enquete(db)
    chef = membre(db, objet, "principale.fictive", 1)
    ligne = variable(db, objet, "moment")

    reponse = client.patch(
        url(objet, f"/variables/{ligne.id}"), headers=entetes(chef.user),
        json={"fonction": fonction, "format_date": "unix"},
    )

    assert reponse.status_code == code
