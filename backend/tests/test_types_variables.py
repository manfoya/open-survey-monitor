"""Liste fixe des types, format des dates et heures, variables répétées."""

import pytest
from fastapi.testclient import TestClient

from app.connecteurs import ErreurSource, VariableSource
from app.main import app
from app.models.donnees import EtatSynchro, TypeVariable, VariableEnquete
from tests import fabriques
from tests.fabriques import entetes, url
from tests.source_fictive import enquete_prete, ligne, source, synchroniser  # noqa: F401

client = TestClient(app)


@pytest.mark.parametrize("type_variable", [t.value for t in TypeVariable])
def test_the_common_types_are_accepted(type_variable):
    assert VariableSource("q", "Question", type_variable).type == type_variable


def test_another_type_is_refused():
    with pytest.raises(ErreurSource, match="type inconnu"):
        VariableSource("q", "Question", "entier")


def test_sync_records_the_type_and_the_repetition(db, source):
    objet = enquete_prete(db)[0]
    source.variables = [VariableSource("age", "Âge", "nombre", repetee=True)]
    source.lignes = [ligne("a")]

    assert synchroniser(db, objet).etat == EtatSynchro.reussie

    variable = db.query(VariableEnquete).filter_by(enquete_id=objet.id, nom_source="age").one()
    assert (variable.type, variable.repetee) == ("nombre", True)


@pytest.mark.parametrize("type_variable, format_date, code", [
    ("date", "%d/%m/%Y", 200),
    ("date", "%H:%M", 400),
    ("date", "unix", 400),
    ("heure", "%Hh%M", 200),
    ("heure", "%d/%m/%Y", 400),
    ("heure", "unix", 400),
    ("texte", "%d/%m/%Y", 400),
])
def test_format_of_a_date_or_time_variable(db, type_variable, format_date, code):
    objet = fabriques.enquete(db)
    chef = fabriques.membre(db, objet, "principale.fictive", 1)
    variable = VariableEnquete(
        enquete_id=objet.id, nom_source="q", libelle="q", type=type_variable
    )
    db.add(variable)
    db.commit()

    reponse = client.patch(url(objet, f"/variables/{variable.id}"), headers=entetes(chef.user),
                           json={"format_date": format_date})

    assert reponse.status_code == code
    if code == 200:
        assert reponse.json()["format_date"] == format_date
