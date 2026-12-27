from datetime import date, datetime, time, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from app.services.conversion import convertir, lire_date, lire_heure, lire_moment

FUSEAU = ZoneInfo("Africa/Porto-Novo")  # UTC+1


def utc(*valeurs):
    return datetime(*valeurs, tzinfo=timezone.utc)


@pytest.mark.parametrize("texte, attendu", [
    ("1430", time(14, 30)), ("930", time(9, 30)), ("14:30", time(14, 30)),
    ("9:05:07", time(9, 5, 7)), ("105854", time(10, 58, 54)), ("25616", time(2, 56, 16)),
    ("2500", None), ("1275", None), ("30", None), ("midi", None),
])
def test_read_time(texte, attendu):
    assert lire_heure(texte) == attendu


@pytest.mark.parametrize("texte, format_date, attendu", [
    ("2026-01-05", None, date(2026, 1, 5)),
    ("20260105", None, date(2026, 1, 5)),
    ("2026-01-05 10:00:00", None, date(2026, 1, 5)),
    # Le jour est celui du fuseau de l'enquête.
    ("2026-01-05T23:30:00Z", None, date(2026, 1, 6)),
    ("03/04/2026", "%d/%m/%Y", date(2026, 4, 3)),
    ("03/04/2026", "%m/%d/%Y", date(2026, 3, 4)),
    ("03/04/2026", None, None),
    ("2026-13-01", None, None),
])
def test_read_date(texte, format_date, attendu):
    assert lire_date(texte, format_date, FUSEAU) == attendu


@pytest.mark.parametrize("texte, format_date, jour, attendu", [
    ("2026-01-05 10:00:00", None, None, utc(2026, 1, 5, 9)),
    ("2026-01-05T10:00:00+03:00", None, None, utc(2026, 1, 5, 7)),
    ("2026-01-05T10:00:00.250Z", None, None, utc(2026, 1, 5, 10, 0, 0, 250000)),
    ("1430", None, date(2026, 1, 5), utc(2026, 1, 5, 13, 30)),
    ("1430", None, None, None),
    ("2026-01-05", None, None, None),
    ("05/01/2026 10h00", "%d/%m/%Y %Hh%M", None, utc(2026, 1, 5, 9)),
    ("10h00", "%Hh%M", date(2026, 1, 5), utc(2026, 1, 5, 9)),
])
def test_read_start_or_end(texte, format_date, jour, attendu):
    assert lire_moment(texte, format_date, FUSEAU, jour) == attendu


def variables(statuts=None, **fonctions):
    return [
        SimpleNamespace(nom_source=nom, fonction=nom, format_date=None, valeurs_statut=statuts, repetee=False)
        for nom in ["date", "debut", "fin", "latitude", "longitude", "agent", "statut"]
        if fonctions.get(nom, True)
    ]


def convertit(reponses, **options):
    return convertir(reponses, variables(**options), "Africa/Porto-Novo")


@pytest.mark.parametrize("latitude, longitude, attendu, anomalie", [
    ("6.37", 2.42, (6.37, 2.42), False),
    ("0", "0.0", (None, None), False),
    (None, None, (None, None), False),
    ("6,37", "2.42", (None, None), True),
    ("91", "2", (None, None), True),
    ("nan", "2", (None, None), True),
    ("6.37", None, (None, None), True),
])
def test_read_gps(latitude, longitude, attendu, anomalie):
    resultat = convertit({"latitude": latitude, "longitude": longitude}, statut=False)

    assert (resultat.colonnes["latitude"], resultat.colonnes["longitude"]) == attendu
    assert ("gps_illisible" in resultat.anomalies) is anomalie


@pytest.mark.parametrize("valeur, attendu", [
    (1, "complet"), ("2", "partiel"), (3.0, "refus"), ("9", None), (None, None),
])
def test_status_values_are_declared(valeur, attendu):
    statuts = {"complet": ["1"], "partiel": ["2"], "refus": ["3"]}

    resultat = convertit({"statut": valeur}, statuts=statuts)

    assert resultat.colonnes["statut"] == attendu
    assert ("statut_non_declare" in resultat.anomalies) is (attendu is None)


def test_without_status_variable_everything_is_complete():
    resultat = convertit({}, statut=False)

    assert resultat.colonnes["statut"] == "complet"
    assert not resultat.anomalies


def test_unreadable_values_are_empty_and_flagged():
    reponses = {"date": "hier", "debut": "1430", "fin": "tard", "agent": " A01 "}

    resultat = convertit(reponses, statut=False)

    assert resultat.colonnes["date_entretien"] is None
    assert (resultat.colonnes["debut"], resultat.colonnes["fin"]) == (None, None)
    assert resultat.colonnes["code_agent"] == "A01"
    assert resultat.anomalies == {"date_illisible"}


def test_end_before_start_is_not_corrected():
    resultat = convertit({"date": "2026-01-05", "debut": "2350", "fin": "0010"}, statut=False)

    assert resultat.colonnes["fin"] < resultat.colonnes["debut"]
