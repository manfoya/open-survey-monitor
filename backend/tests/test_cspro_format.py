"""Lecture du dictionnaire et des fiches CSPro, sans serveur."""

import json

import pytest

from app.connecteurs import ErreurSource
from app.connecteurs.cspro_format import lire_dictionnaire, lire_fiche
from tests.csweb_fictif import EXEMPLES, fiche

# L'exemple exact de cspro/tests/TestSync/CaseJsonWriterTest.cpp (format V3).
TROIS_NIVEAUX = json.loads((EXEMPLES / "cspro_fiche_trois_niveaux.json").read_text())


def item(nom, nature="numeric", **champs):
    return {"name": nom, "contentType": nature, "length": 1, **champs}


def dictionnaire(*niveaux, version=8.1):
    return json.dumps({
        "software": "CSPro", "version": version, "fileType": "dictionary", "name": "TEST_DICT",
        "levels": [
            {
                "name": nom, "ids": {"items": identifiants},
                "records": [
                    {"name": r, "occurrences": {"maximum": maximum}, "items": items}
                    for r, maximum, items in enregistrements
                ],
            }
            for nom, identifiants, enregistrements in niveaux
        ],
    })


def un_niveau(*items, identifiants=("ID",), **options):
    return dictionnaire(("NIVEAU", [item(i) for i in identifiants], [("REC", 1, list(items))]), **options)


def lire(texte, fiche_recue):
    return lire_fiche(lire_dictionnaire(texte), fiche_recue)


def une_fiche(**reponses):
    return {
        "uuid": "u1",
        "NIVEAU": {"ID": {"code": 1}, "REC": [{n: {"code": v} for n, v in reponses.items()}]},
    }


@pytest.fixture(scope="module")
def menages():
    return lire_dictionnaire((EXEMPLES / "Household.dcf").read_text(encoding="utf-8-sig"))


def test_variables_of_the_official_dictionary(menages):
    variables = {v.nom: v for v in menages.variables()}

    assert len(variables) == 51
    assert (variables["HH_PROVINCE"].type, variables["HH_PROVINCE"].repetee) == ("nombre", False)
    assert (variables["HH_AGE"].type, variables["HH_AGE"].repetee) == ("nombre", True)
    assert variables["HH_TENURE"].libelle == "Tenure" and variables["HH_TENURE"].type == "liste"
    assert variables["HH_TENURE"].modalites[:2] == [("1", "Owner/Family occupied"), ("2", "Rented")]
    assert not variables["HH_TENURE"].repetee
    # Un sous-élément d'un enregistrement répété est répété.
    assert variables["HH_MONTH_BORN"].repetee


def test_fictitious_household(menages):
    lue = lire_fiche(menages, fiche(7, partielle=True, HH_TENURE="MISSING", HH_GPS_LONGITUDE=None))

    assert lue.partielle
    assert lue.reponses["HH_AGE"] == ["030", None]
    assert lue.reponses["HH_NAME"] == ["Awa Fictive", "Koffi Fictif"]
    assert lue.reponses["HH_TENURE"] == "MISSING"
    assert "HH_GPS_LONGITUDE" not in lue.reponses
    # Ni horloge, ni clé, ni étiquette : la règle doublon compare les réponses seules.
    assert set(lue.reponses) <= {v.nom for v in menages.variables()}


def test_official_three_level_example():
    occurrences = {"maximum": 5}
    texte = dictionnaire(
        (
            "COMPOUND_LEVEL",
            [item(n) for n in ["PROVINCE", "DISTRICT"]] + [item("VILLAGE", "alpha"), item("EA"),
                                                           item("UR"), item("COMPOUND")],
            [("COMPOUND_INFO_REC", 1, [
                item("LATITUDE"), item("LONGITUDE"),
                item("HOUSING_UNITS", occurrences=occurrences), item("NUM_HUS"),
            ])],
        ),
        (
            "HOUSING_UNIT_LEVEL", [item("HOUSING_UNIT_NUMBER")],
            [("HOUSING_UNIT_REC", 1, [item("HU01_TYPE")])],
        ),
        (
            "HOUSEHOLD_LEVEL", [item("HOUSEHOLD_NUMBER")],
            [("HOUSEHOLD_REC", 1, [item("H06_TENURE")]), ("PERSON_REC", 20, [
                item("FIRST_NAME", "alpha"), item("P02_REL"),
                item("REPEATING_SUBITEM", occurrences={"maximum": 3}),
                item("REPEATING_PARENT", "alpha", occurrences={"maximum": 2}),
                item("SUB_ONE", subitem=True),
            ])],
        ),
    )

    lue = lire(texte, TROIS_NIVEAUX)

    assert lue.id_source == "997f1b93-b3c7-468e-ba29-7c9b799a0281" and not lue.partielle
    assert lue.reponses == {
        "PROVINCE": 1, "DISTRICT": 1, "VILLAGE": "001", "EA": 1, "UR": 1, "COMPOUND": 1,
        "LATITUDE": 234.0, "LONGITUDE": 234234.567, "NUM_HUS": 1,
        "HOUSING_UNITS": [1, 2, 3, 4, 5],
        "HOUSING_UNIT_NUMBER": [1], "HU01_TYPE": [1],
        "HOUSEHOLD_NUMBER": [1], "H06_TENURE": [1],
        "FIRST_NAME": ["newdude"], "P02_REL": [1],
        "REPEATING_SUBITEM": [1, 2, "DEFAULT"],
        "REPEATING_PARENT": [None, "2"],
        "SUB_ONE": [None, 2],
    }


def test_photos_and_audio_are_left_out():
    texte = un_niveau(item("PHOTO", "image"), item("VOIX", "audio"), item("Q1"))

    assert [v.nom for v in lire_dictionnaire(texte).variables()] == ["ID", "Q1"]
    recue = une_fiche(Q1=2)
    recue["NIVEAU"]["REC"][0]["PHOTO"] = {"metadata": {"mime": "image/jpeg"}, "signature": "x"}
    assert lire(texte, recue).reponses == {"ID": 1, "Q1": 2}


def valeurs(*codes):
    return [{"values": [
        {"labels": [{"text": f"Choix {c}"}], "pairs": [{"value": c}]} for c in codes
    ]}]


@pytest.mark.parametrize("champs, attendu", [
    # Sans saisie déclarée : règle par défaut de CSPro.
    ({"length": 3, "valueSets": valeurs("A", "B", "C")}, "choix_multiple"),
    ({"length": 1, "valueSets": valeurs("A", "B")}, "liste"),
    ({"length": 3, "valueSets": valeurs("A", "B", "C"), "capture": {"type": "textBox"}}, "liste"),
    ({"length": 1, "valueSets": valeurs("A", "B"), "capture": {"type": "checkBox"}},
     "choix_multiple"),
    ({"length": 3}, "texte"),
])
def test_check_boxes(champs, attendu):
    texte = un_niveau(item("Q", "alpha", **champs))

    variable = lire_dictionnaire(texte).variables()[-1]

    assert variable.type == attendu


def test_check_box_answers_are_a_list_of_codes():
    texte = un_niveau(item("Q", "alpha", length=6, valueSets=valeurs("01", "02", "03")))

    assert lire(texte, une_fiche(Q="0103")).reponses["Q"] == ["01", "03"]
    assert "Q" not in lire(texte, une_fiche()).reponses


def test_numeric_value_sets():
    ages = [{"values": [
        {"labels": [{"text": "Âge"}], "pairs": [{"range": ["0", "120"]}]},
        {"labels": [{"text": "Inconnu"}], "special": "MISSING", "pairs": [{"value": "999"}]},
    ]}]
    oui = [{"link": "L1", "values": [
        {"labels": [{"text": "Oui"}], "pairs": [{"value": "01"}]},
        {"labels": [{"text": "Refus"}], "special": "REFUSED", "pairs": []},
    ]}]
    texte = un_niveau(
        item("AGE", valueSets=ages), item("A", valueSets=oui), item("B", valueSets=[{"link": "L1"}]),
    )

    variables = {v.nom: v for v in lire_dictionnaire(texte).variables()}

    # Avec un intervalle, pas de modalités : un quota refuserait les âges.
    assert (variables["AGE"].type, variables["AGE"].modalites) == ("nombre", [])
    assert variables["B"].modalites == [("1", "Oui"), ("REFUSED", "Refus")]


@pytest.mark.parametrize("champs, recu, attendu", [
    ({"length": 3, "zeroFill": True}, 7, "007"),
    ({"length": 4, "zeroFill": True}, 30, "0030"),
    ({"length": 4, "zeroFill": True}, 30.0, "0030"),
    ({"length": 4, "zeroFill": True}, 0, "0000"),
    ({"length": 3, "zeroFill": True}, -7, "-07"),
    ({"length": 2, "zeroFill": True}, 12345, "12345"),
    ({"length": 4, "zeroFill": True}, "REFUSED", "REFUSED"),
    ({"length": 4, "zeroFill": False}, 30, 30),
    ({"length": 4}, 30, 30),
    ({"length": 8, "zeroFill": True, "decimals": 2}, 6.5, 6.5),
    ({"length": 3, "zeroFill": True}, 1.5, 1.5),
])
def test_zero_filled_numbers(champs, recu, attendu):
    texte = un_niveau(item("Q", **champs))

    reponse = lire(texte, une_fiche(Q=recu)).reponses["Q"]

    assert reponse == attendu and type(reponse) is type(attendu)


def test_zero_fill_by_default_and_in_the_codes():
    contenu = json.loads(un_niveau(item("Q", length=2, valueSets=valeurs("1", "2"))))
    contenu["defaults"] = {"zeroFill": True}
    texte = json.dumps(contenu)

    variable = lire_dictionnaire(texte).variables()[-1]

    # Les modalités s'écrivent comme les réponses.
    assert [code for code, _ in variable.modalites] == ["01", "02"]
    assert lire(texte, une_fiche(Q=1)).reponses["Q"] == "01"


@pytest.mark.parametrize("texte, message", [
    ("﻿[Dictionary]\r\nVersion=CSPro 7.7\r\n", "antérieure à 8.0"),
    (un_niveau(version=7.7), "antérieure à 8.0"),
    (un_niveau(version=9.0), "plus récente"),
    ('{"fileType": "dictionary"}', "pas la forme attendue"),
    ("<html></html>", "pas la forme attendue"),
    (un_niveau(item("Q", "video")), "pas la forme attendue"),
])
def test_refused_dictionaries(texte, message):
    with pytest.raises(ErreurSource, match=message):
        lire_dictionnaire(texte)


def modifiee(**changements):
    recue = une_fiche(Q=1)
    recue.update(changements)
    return recue


@pytest.mark.parametrize("recue", [
    modifiee(partialSave="add"),
    modifiee(partialSave={"mode": "autre"}),
    modifiee(NIVEAU={"INCONNU": {"code": 1}}),
    modifiee(NIVEAU={"ID": 1}),
    modifiee(NIVEAU={"ID": {"valeur": 1}}),
    modifiee(NIVEAU={"ID": {"code": "un"}}),
    modifiee(NIVEAU={"ID": {"code": float("nan")}}),
    modifiee(NIVEAU={"ID": [{"code": 1}]}),
    modifiee(NIVEAU={"ID": {"code": 1}, "REC": {"Q": {"code": 1}}}),
    modifiee(NIVEAU={"ID": {"code": 1}, "REC": [{}, {}]}),
    {"uuid": "u1"},
])
def test_unexpected_case_is_reported_not_guessed(recue):
    lue = lire(un_niveau(item("Q")), recue)

    assert (lue.id_source, lue.reponses) == ("u1", {}) and lue.illisible


def test_the_reason_names_the_variable_never_the_answer():
    lue = lire(un_niveau(item("Q")), modifiee(NIVEAU={"ID": {"code": "réponse secrète"}}))

    assert lue.illisible == "ID : nombre attendu"


def test_case_from_an_old_data_entry_version():
    lue = lire(un_niveau(item("Q")), {"uuid": "u1", "caseids": "1", "level-1": {}})

    assert "antérieure à 8.0" in lue.illisible


@pytest.mark.parametrize("recue, message", [
    (modifiee(deleted=True), "supprimée"),
    ({"NIVEAU": {}}, "sans identifiant"),
])
def test_what_shows_a_change_of_csweb_stops_the_reading(recue, message):
    with pytest.raises(ErreurSource, match=message):
        lire(un_niveau(item("Q")), recue)


def test_removed_variable_is_ignored():
    recue = une_fiche(Q=1, ANCIENNE=5)

    assert lire(un_niveau(item("Q")), recue).reponses == {"ID": 1, "Q": 1}
