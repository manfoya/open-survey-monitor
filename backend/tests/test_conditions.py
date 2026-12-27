"""Moteur des conditions de quota : chaque opérateur sur chaque type permis."""

from types import SimpleNamespace

import pytest

from app.models.donnees import ModaliteEnquete, VariableEnquete
from app.services.conditions import OPERATEURS, ConditionInvalide, compiler, decrire, valider

FUSEAU = "Africa/Porto-Novo"  # UTC+1


def variable(type_variable, nom="q", modalites=(), **champs):
    return SimpleNamespace(
        nom_source=nom, type=type_variable,
        modalites=[SimpleNamespace(valeur=v) for v in modalites],
        **{"format_date": None, "absente_de_la_source": False, "repetee": False, **champs},
    )


def condition(operateur, valeur="", champ="q", combinator="and"):
    return {"combinator": combinator,
            "rules": [{"field": champ, "operator": operateur, "value": valeur}]}


def vrai(type_variable, operateur, valeur, reponse, **champs):
    """La réponse None représente une variable absente du questionnaire."""
    variables = [variable(type_variable, **champs)]
    definition = valider(condition(operateur, valeur), variables, FUSEAU)
    predicat, signalements = compiler(definition, variables, FUSEAU)
    assert signalements == []
    return predicat({} if reponse is None else {"q": reponse})


# (type, opérateur, valeur, réponses qui comptent, réponses qui ne comptent pas)
CAS = [
    ("texte", "equals", "Cotonou", ["Cotonou", " Cotonou "], ["cotonou", "Porto"]),
    ("texte", "not_equals", "Cotonou", ["cotonou", "Porto"], ["Cotonou"]),
    ("texte", "in_list", "a,b", ["a", "b"], ["A", "a,b"]),
    ("texte", "in_list", ["a,b", "c"], ["a,b", "c"], ["a"]),
    ("texte", "not_in_list", "a, b", ["c", "A"], ["a", "b"]),
    ("texte", "contains", "TOn", ["Cotonou"], ["Porto"]),
    ("texte", "begins_with", "co", ["Cotonou"], ["Ouidah Co"]),
    ("texte", "ends_with", "NOU", ["Cotonou"], ["Noumea"]),
    ("nombre", "equals", 1, [1, "1", "01", 1.0, "1.0"], [2, "10"]),
    ("nombre", "equals", "01", [1, "1.00"], ["0.1"]),
    ("nombre", "not_equals", "1.0", [2, "0"], [1, "01"]),
    ("nombre", "in_list", "1,2,3", ["01", 2.0, "3"], [4, "12"]),
    ("nombre", "in_list", [1, 2], [1, "2"], [3]),
    ("nombre", "not_in_list", "1,2", [3], ["01", 2]),
    ("nombre", "greater_than", 18, [19, "18.5"], [18, "9"]),
    ("nombre", "greater_equal", 18, [18, "018"], [17.9]),
    ("nombre", "less_than", 18, ["9", -1], [18, 100]),
    ("nombre", "less_equal", 18, [18, 0], [19]),
    ("liste", "equals", "1", [1, "01", 1.0], ["2", "M"]),
    ("liste", "equals", "01", ["1", 1], ["001a"]),
    ("liste", "equals", "F", ["F"], ["f", "M"]),
    ("liste", "not_equals", "1", ["2", "F"], ["01", 1.0]),
    ("liste", "in_list", "1,F", ["01", "F"], ["2"]),
    ("liste", "not_in_list", "1,F", ["2"], [1, "F"]),
    ("choix_multiple", "equals", "1", [["1", "3"], ["01"], [1.0]], [["2"], ["10"]]),
    ("choix_multiple", "not_equals", "1", [["2", "3"]], [["3", "01"]]),
    ("choix_multiple", "in_list", "1,2", [["2", "9"], [1]], [["3", "4"]]),
    ("choix_multiple", "not_in_list", "1,2", [["3", "4"]], [["4", "2"]]),
    ("date", "equals", "2026-03-04", ["2026-03-04", "20260304"], ["2026-04-03"]),
    ("date", "not_equals", "2026-03-04", ["2026-03-05"], ["2026-03-04"]),
    ("date", "in_list", "2026-03-04,2026-03-05", ["2026-03-05"], ["2026-03-06"]),
    ("date", "not_in_list", "2026-03-04,2026-03-05", ["2026-03-06"], ["2026-03-04"]),
    ("date", "greater_than", "2026-03-04", ["2026-12-01"], ["2026-03-04"]),
    ("date", "greater_equal", "2026-03-04", ["2026-03-04"], ["2026-03-03"]),
    ("date", "less_than", "2026-03-04", ["2025-12-31"], ["2026-03-04"]),
    ("date", "less_equal", "2026-03-04", ["2026-03-04"], ["2026-03-05"]),
    ("heure", "equals", "09:30", ["930", "0930", "09:30", "09:30:45"], ["1930"]),
    ("heure", "not_equals", "09:30", ["931"], ["930"]),
    ("heure", "in_list", "09:30,14:00", ["1400"], ["1401"]),
    ("heure", "not_in_list", "09:30,14:00", ["1401"], ["930"]),
    ("heure", "greater_than", "09:30", ["10:00", "1400"], ["930", "900"]),
    ("heure", "greater_equal", "09:30", ["930"], ["929"]),
    ("heure", "less_than", "09:30", ["900"], ["930", "1000"]),
    ("heure", "less_equal", "09:30", ["930"], ["931"]),
]


@pytest.mark.parametrize("type_variable, operateur, valeur, oui, non", CAS)
def test_operator(type_variable, operateur, valeur, oui, non):
    for reponse in oui:
        assert vrai(type_variable, operateur, valeur, reponse), reponse
    for reponse in non:
        assert not vrai(type_variable, operateur, valeur, reponse), reponse


ILLISIBLES = {
    "texte": [None, "", "  ", ["a"], {"a": 1}],
    "nombre": [None, "", "douze", "1,5", "NaN", True, [1]],
    "liste": [None, "", ["1"]],
    "choix_multiple": [None, [], ["", None], "1", [["1"]]],
    "date": [None, "", "04/03/2026", "2026-13-01"],
    "heure": [None, "", "2500", "midi"],
}
VALEURS = {"date": "2026-03-04", "heure": "09:30"}


@pytest.mark.parametrize("type_variable, operateur", [
    (type_variable, operateur)
    for type_variable, operateurs in OPERATEURS.items() for operateur in sorted(operateurs)
])
def test_missing_or_unreadable_answer_only_matches_is_null(type_variable, operateur):
    for reponse in ILLISIBLES[type_variable]:
        resultat = vrai(type_variable, operateur, VALEURS.get(type_variable, "1"), reponse)
        assert resultat == (operateur == "is_null"), reponse


@pytest.mark.parametrize("type_variable, reponse", [
    ("texte", "a"), ("nombre", 0), ("liste", "0"), ("choix_multiple", ["0"]),
    ("date", "2026-01-01"), ("heure", "000"),
])
def test_is_not_null_and_is_null_with_an_answer(type_variable, reponse):
    assert vrai(type_variable, "is_not_null", "", reponse)
    assert not vrai(type_variable, "is_null", "", reponse)


def test_every_permitted_operator_is_tested():
    testes = {(cas[0], cas[1]) for cas in CAS}
    attendus = {(t, o) for t, ops in OPERATEURS.items() for o in ops} - {
        (t, o) for t in OPERATEURS for o in ["is_null", "is_not_null"]
    }
    assert testes == attendus


@pytest.mark.parametrize("format_date, reponse", [
    ("%d/%m/%Y", "04/03/2026"), ("%m-%d-%Y", "03-04-2026"),
])
def test_dates_use_the_format_of_the_variable(format_date, reponse):
    assert vrai("date", "equals", "2026-03-04", reponse, format_date=format_date)


@pytest.mark.parametrize("format_date, reponse", [
    ("%Hh%M", "09h30"),
    ("%d/%m/%Y %H:%M", "04/03/2026 09:30"),
    ("%d/%m/%Y %H:%M%z", "04/03/2026 08:30+0000"),  # convertie au fuseau de l'enquête
    ("unix", "1772613000"),                          # 08:30 UTC
])
def test_times_use_the_format_of_the_variable(format_date, reponse):
    assert vrai("heure", "equals", "09:30", reponse, format_date=format_date)


def test_iso_moment_without_format_is_read_in_the_survey_timezone():
    assert vrai("heure", "equals", "09:30", "2026-03-04T08:30:00Z")


def test_groups_combine_with_and_and_or():
    variables = [variable("liste", "sexe"), variable("nombre", "age")]
    definition = {"combinator": "and", "rules": [
        {"field": "sexe", "operator": "equals", "value": "2"},
        {"combinator": "or", "rules": [
            {"field": "age", "operator": "less_than", "value": 25},
            {"field": "age", "operator": "greater_than", "value": 60},
        ]},
    ]}
    predicat, _ = compiler(valider(definition, variables, FUSEAU), variables, FUSEAU)

    assert predicat({"sexe": "2", "age": 20}) and predicat({"sexe": "02", "age": "70"})
    assert not predicat({"sexe": "2", "age": 40})
    assert not predicat({"sexe": "1", "age": 20})


VARIABLES = [
    variable("texte", "ville"), variable("nombre", "age"),
    variable("liste", "sexe", modalites=["1", "2"]),
    variable("choix_multiple", "biens", modalites=["01", "02"]),
    variable("liste", "libre"), variable("date", "jour"), variable("heure", "heure"),
    variable("texte", "disparue", absente_de_la_source=True),
    variable("nombre", "membre_age", repetee=True),
]


@pytest.mark.parametrize("definition, message", [
    (condition("equals", "a", "inconnue"), "Variable inconnue"),
    (condition("equals", "a", "disparue"), "Variable inconnue"),
    (condition("equals", 1, "membre_age"), "répétée"),
    (condition("environ", 1, "age"), "Opérateur inconnu"),
    (condition("contains", "1", "age"), "impossible"),
    (condition("greater_than", "a", "ville"), "impossible"),
    (condition("less_than", "1", "sexe"), "impossible"),
    (condition("greater_than", "1", "biens"), "impossible"),
    (condition("contains", "1", "jour"), "impossible"),
    (condition("equals", "douze", "age"), "illisible"),
    (condition("equals", "", "ville"), "illisible"),
    (condition("equals", None, "ville"), "illisible"),
    (condition("equals", True, "ville"), "illisible"),
    (condition("equals", float("nan"), "age"), "illisible"),
    (condition("equals", "04/03/2026", "jour"), "illisible"),
    (condition("equals", "2500", "heure"), "illisible"),
    (condition("in_list", "1,,2", "age"), "illisible"),
    (condition("in_list", [], "age"), "illisible"),
    (condition("equals", [1], "age"), "une seule valeur"),
    (condition("equals", {"a": 1}, "age"), "texte, un nombre ou une liste"),
    (condition("equals", "3", "sexe"), "modalités"),
    (condition("in_list", "1,3", "sexe"), "modalités"),
    (condition("not_equals", "03", "biens"), "modalités"),
    ({"combinator": "and", "rules": []}, "vide"),
    ({"combinator": "and", "rules": [{"combinator": "or", "rules": []}]}, "vide"),
    ({"combinator": "xor", "rules": [{}]}, "« and » ou « or »"),
    ({"combinator": "and", "rules": [{"field": "age"}]}, "opérateur"),
    ({"field": "age", "operator": "equals", "value": 1}, "un groupe"),
    ({}, "opérateur"),
    ({"id": float("nan"), "combinator": "and", "rules": []}, "mal formée"),
])
def test_refused_conditions(definition, message):
    with pytest.raises(ConditionInvalide, match=message):
        valider(definition, VARIABLES, FUSEAU)


def test_value_outside_modalities_is_free_without_modalities():
    valider(condition("equals", "999", "libre"), VARIABLES, FUSEAU)
    # Les modalités se comparent comme les codes.
    valider(condition("equals", 1, "biens"), VARIABLES, FUSEAU)


def test_nesting_is_limited():
    definition = condition("equals", 1, "age")
    for _ in range(20):
        definition = {"combinator": "and", "rules": [definition]}

    with pytest.raises(ConditionInvalide, match="imbriqués"):
        valider(definition, VARIABLES, FUSEAU)


def test_disappeared_variable_is_reported_and_still_counted():
    predicat, signalements = compiler(
        condition("equals", "a", "disparue"), VARIABLES, FUSEAU
    )

    assert predicat({"disparue": "a"})
    assert signalements == ["La variable « disparue » a disparu de la source."]


@pytest.mark.parametrize("definition", [
    condition("equals", 1, "membre_age"),     # devenue répétée
    condition("contains", "1", "age"),        # type changé
])
def test_rule_that_no_longer_applies_is_false_and_reported(definition):
    predicat, signalements = compiler(definition, VARIABLES, FUSEAU)

    assert not predicat({"age": "1", "membre_age": 1})
    assert len(signalements) == 1


@pytest.mark.parametrize("regles, attendu", [
    ([("sexe", "equals", "02"), ("age", "greater_equal", 60)],
     "Sexe : Femme et Âge : 60 ou plus"),
    ([("sexe", "in_list", "1,2")], "Sexe : Homme ou Femme"),
    ([("sexe", "not_in_list", ["1", "2"])], "Sexe : ni Homme, ni Femme"),
    ([("sexe", "not_equals", "1"), ("age", "less_than", "18")],
     "Sexe : autre que Homme et Âge : moins de 18"),
    ([("jour", "greater_equal", "2026-03-01")], "Jour : le 1er mars 2026 ou après"),
    ([("jour", "is_null", None), ("ville", "contains", "port")],
     "Jour : sans réponse et Ville : contient « port »"),
])
def test_condition_is_written_in_plain_french(regles, attendu):
    variables = [
        VariableEnquete(nom_source="sexe", libelle="Sexe", type="liste", modalites=[
            ModaliteEnquete(valeur="1", libelle="Homme"),
            ModaliteEnquete(valeur="2", libelle="Femme"),
        ]),
        VariableEnquete(nom_source="age", libelle="Âge", type="nombre"),
        VariableEnquete(nom_source="jour", libelle="Jour", type="date"),
        VariableEnquete(nom_source="ville", libelle="Ville", type="texte"),
    ]
    definition = {"combinator": "and", "rules": [
        {"field": f, "operator": o, "value": v} for f, o, v in regles
    ]}

    assert decrire(definition, variables) == attendu


def test_nested_groups_are_in_parentheses():
    feuille = {"field": "x", "operator": "equals", "value": "1"}
    definition = {"combinator": "or", "rules": [
        feuille, {"combinator": "and", "rules": [feuille, feuille]},
    ]}

    assert decrire(definition, []) == "x : 1 ou (x : 1 et x : 1)"
