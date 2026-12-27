"""Nombres complétés de zéros et heures qui ont perdu les leurs."""

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.conditions import compiler, valider
from app.services.conversion import convertir
from tests.fabriques import enquete, entetes, membre, soumission, url, variable

client = TestClient(app)


def variables(format_date):
    return [
        SimpleNamespace(nom_source=n, fonction=n, format_date=f, repetee=False, valeurs_statut=None)
        for n, f in [("date", None), ("debut", format_date)]
    ]


def debut(valeur, format_date):
    return convertir(
        {"date": "2026-01-05", "debut": valeur}, variables(format_date), "UTC"
    ).colonnes["debut"]


@pytest.mark.parametrize("valeur, format_date, attendu", [
    (30, "HHMM", (0, 30, 0)),
    (5, "HHMM", (0, 5, 0)),
    ("0030", "HHMM", (0, 30, 0)),
    (930, "HHMM", (9, 30, 0)),
    (3000, "HHMMSS", (0, 30, 0)),
    (5, "HHMMSS", (0, 0, 5)),
    (93000, "HHMMSS", (9, 30, 0)),
    (235959, "HHMMSS", (23, 59, 59)),
])
def test_compact_formats_complete_the_zeros(valeur, format_date, attendu):
    assert debut(valeur, format_date) == datetime(2026, 1, 5, *attendu, tzinfo=timezone.utc)


@pytest.mark.parametrize("valeur, format_date", [
    (12345, "HHMM"), (2400, "HHMM"), (975, "HHMM"), ("9:30", "HHMM"), (-30, "HHMM"),
    (1234567, "HHMMSS"), ("MISSING", "HHMMSS"),
])
def test_unreadable_hours_stay_empty(valeur, format_date):
    assert debut(valeur, format_date) is None


def test_without_a_format_a_short_number_is_not_guessed():
    assert debut(30, None) is None
    # Complétée par la source (zeroFill), elle se lit sans réglage.
    assert debut("0030", None) == datetime(2026, 1, 5, 0, 30, tzinfo=timezone.utc)


@pytest.fixture
def base(db):
    objet = enquete(db)
    chef = membre(db, objet, "principale.fictive", 1)
    champs = {n: variable(db, objet, n) for n in ["jour", "h"]}
    champs["h"].type = "nombre"
    db.commit()
    ligne = soumission(db, objet, "s1", reponses={"jour": "2026-01-05", "h": 30})
    return objet, chef, champs, ligne


def regler(base, nom, **champs):
    objet, chef, variables_, _ = base
    return client.patch(
        url(objet, f"/variables/{variables_[nom].id}"), headers=entetes(chef.user), json=champs
    )


def test_choosing_the_format_converts_again(db, base):
    ligne = base[3]
    assert regler(base, "jour", fonction="date").status_code == 200
    assert regler(base, "h", fonction="debut").status_code == 200
    db.refresh(ligne)
    assert ligne.debut is None

    assert regler(base, "h", format_date="HHMM").status_code == 200

    db.refresh(ligne)
    assert (ligne.debut.astimezone(timezone.utc).minute, ligne.date_entretien.day) == (30, 5)


@pytest.mark.parametrize("nom, champs", [
    ("jour", {"fonction": "date", "format_date": "HHMM"}),
    ("h", {"format_date": "HHMM"}),
])
def test_compact_formats_are_for_hours_only(base, nom, champs):
    assert regler(base, nom, **champs).status_code == 400


def champ(type_, format_date=None, modalites=()):
    return SimpleNamespace(
        nom_source="x", type=type_, format_date=format_date, repetee=False,
        absente_de_la_source=False, modalites=[SimpleNamespace(valeur=v) for v in modalites],
    )


def vraie(variable_, operateur, valeur, reponse):
    definition = {"combinator": "and", "rules": [
        {"field": "x", "operator": operateur, "value": valeur}
    ]}
    valider(definition, [variable_], "UTC")
    return compiler(definition, [variable_], "UTC")[0]({"x": reponse})


@pytest.mark.parametrize("operateur, valeur", [
    ("equals", 7), ("equals", "7"), ("equals", "007"), ("in_list", "5,7"),
    ("greater_than", 6), ("less_than", "10"), ("greater_equal", "0007"),
])
def test_numeric_quota_comparisons_ignore_the_zeros(operateur, valeur):
    assert vraie(champ("nombre"), operateur, valeur, "007")


def test_list_codes_compare_as_numbers():
    assert vraie(champ("liste", modalites=["01", "02"]), "equals", "1", "01")
    assert vraie(champ("liste", modalites=["01", "02"]), "not_equals", "2", "01")


def test_hour_variable_with_a_compact_format():
    heure = champ("heure", "HHMM")

    assert vraie(heure, "less_than", "01:00", 30)
    assert vraie(heure, "equals", "09:30", "930")
