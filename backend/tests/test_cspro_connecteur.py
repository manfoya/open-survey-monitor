"""Échanges du connecteur CSPro, avec des réponses enregistrées du CSWeb de test."""

import json

import pytest
import requests

from app.connecteurs import REGISTRE, ErreurSource
from app.connecteurs.cspro import ConnecteurCSPro
from tests.csweb_fictif import DICTIONNAIRE, EXEMPLES, LECTEUR

ENREGISTREES = json.loads((EXEMPLES / "csweb_reponses.json").read_text())
DCF = (EXEMPLES / "Household.dcf").read_bytes()
ADRESSE = "https://csweb.exemple/collecte"


def reponse(nom=None, statut=200, corps=None, brut=None):
    if nom:
        statut, corps = ENREGISTREES[nom]["statut"], ENREGISTREES[nom]["corps"]
    objet = requests.Response()
    objet.status_code = statut
    objet._content = brut if brut is not None else json.dumps(corps).encode()
    return objet


DICO = reponse(brut=DCF)


class Serveur:
    """Rend les réponses dans l'ordre prévu et note les appels."""

    def __init__(self, *reponses):
        self.reponses, self.appels = list(reponses), []

    def request(self, methode, url, **arguments):
        self.appels.append((methode, url, arguments))
        suivante = self.reponses.pop(0)
        if isinstance(suivante, Exception):
            raise suivante
        return suivante


def connecteur(*reponses, adresse=ADRESSE, dictionnaire=DICTIONNAIRE):
    objet = ConnecteurCSPro({"adresse": adresse, "dictionnaire": dictionnaire}, dict(LECTEUR))
    objet.PAUSE = 0
    objet.session = Serveur(*reponses)
    return objet


def lire(objet):
    return [s for lot in objet.lire_soumissions() for s in lot]


def options(appel):
    return json.loads(appel[2]["headers"]["x-csw-cases-options"])


def pages():
    return [reponse("jeton"), DICO, reponse("page_1"), reponse("page_2"), reponse("page_vide")]


def test_it_is_the_registered_connector():
    assert REGISTRE["cspro"] is ConnecteurCSPro


def test_reading_by_pages_then_counting():
    objet = connecteur(*pages(), reponse("comptage"))

    soumissions = lire(objet)

    assert len(soumissions) == 3 and [s.partielle for s in soumissions] == [False, True, False]
    appels = objet.session.appels
    # Un jeton, le dictionnaire, puis rien d'autre que des lectures.
    assert [a[0] for a in appels] == ["POST"] + ["GET"] * 5
    assert appels[0][1] == f"{ADRESSE}/api/token"
    positions = [ligne["position"] for ligne in ENREGISTREES["page_1"]["corps"]["metadata"]]
    assert options(appels[3])["filter"] == {
        "type": "position", "operator": ">", "value": positions[-1]
    }
    assert options(appels[5])["content"] == "count"
    for _, _, arguments in appels:
        assert arguments["timeout"] == (10, 60) and arguments["allow_redirects"] is False


def test_fewer_cases_than_announced_is_a_failure():
    objet = connecteur(*pages(), reponse(corps={"count": 4}))

    with pytest.raises(ErreurSource, match="annonce 4 fiches mais n'en a renvoyé que 3"):
        lire(objet)


def test_cases_deleted_while_reading_are_not_an_error():
    assert len(lire(connecteur(*pages(), reponse(corps={"count": 2})))) == 3


def test_empty_dictionary_needs_no_count():
    assert lire(connecteur(reponse("jeton"), DICO, reponse("page_vide"))) == []


def corps_de(nom, **changements):
    return {**ENREGISTREES[nom]["corps"], **changements}


METADONNEES = ENREGISTREES["page_1"]["corps"]["metadata"]


@pytest.mark.parametrize("mauvaise", [
    reponse(brut=b"<html>"),
    reponse(corps=[]),
    reponse(corps={"cases": []}),
    reponse(corps=corps_de("page_1", autre=1)),
    reponse(corps=corps_de("page_1", metadata=METADONNEES[:1])),
    reponse(corps=corps_de("page_1", metadata=METADONNEES[::-1])),
    reponse(corps=corps_de("page_1", metadata=[{"rang": 1}, {"rang": 2}])),
])
def test_unexpected_page_is_a_clear_failure(mauvaise):
    with pytest.raises(ErreurSource, match="pas la forme attendue"):
        lire(connecteur(reponse("jeton"), DICO, mauvaise))


def test_ignored_filter_does_not_loop():
    with pytest.raises(ErreurSource, match="pas la forme attendue"):
        lire(connecteur(reponse("jeton"), DICO, reponse("page_1"), reponse("page_1")))


@pytest.mark.parametrize("comptage", [{"count": "3"}, {"count": True}, {"total": 3}])
def test_unexpected_count_is_a_clear_failure(comptage):
    with pytest.raises(ErreurSource, match="pas la forme attendue"):
        lire(connecteur(*pages(), reponse(corps=comptage)))


def test_expired_token_is_renewed_once():
    objet = connecteur(reponse("jeton"), reponse("jeton_refuse"), reponse("jeton"), DICO)

    assert objet.lister_variables()
    assert [a[0] for a in objet.session.appels] == ["POST", "GET", "POST", "GET"]


def test_token_expiring_during_the_reading():
    objet = connecteur(
        reponse("jeton"), DICO, reponse("page_1"), reponse("jeton_refuse"),
        reponse("jeton"), reponse("page_2"), reponse("page_vide"), reponse("comptage"),
    )

    assert len(lire(objet)) == 3


def test_refused_token_is_not_asked_forever():
    objet = connecteur(
        reponse("jeton"), reponse("jeton_refuse"), reponse("jeton"), reponse("jeton_refuse")
    )

    with pytest.raises(ErreurSource, match="refuse le jeton"):
        objet.lister_variables()


@pytest.mark.parametrize("reponses, message", [
    ([reponse("mauvais_identifiants")], "Mauvais identifiants"),
    ([reponse("jeton"), reponse("dictionnaire_inconnu")], "Dictionnaire inconnu"),
    ([reponse("jeton"), DICO, reponse("droits_insuffisants")], "Droits insuffisants"),
    ([reponse(statut=404, brut=b"<html>")], "Aucun serveur CSWeb"),
    ([reponse("jeton"), reponse(statut=404, brut=b"<html>")], "Aucun serveur CSWeb"),
    ([reponse(statut=302, brut=b"")], "redirige"),
    ([reponse(corps={"inattendu": 1})], "pas la forme attendue"),
])
def test_clear_messages(reponses, message):
    with pytest.raises(ErreurSource, match=message):
        connecteur(*reponses).tester_connexion()


@pytest.mark.parametrize("panne, message", [
    (requests.ConnectionError("https://csweb.exemple secret"), "vérifiez l'adresse"),
    (requests.ReadTimeout("secret"), "pas à temps"),
    (reponse(statut=503, brut=b""), "HTTP 503"),
])
def test_passing_failures_are_retried_three_times(panne, message):
    objet = connecteur(panne, panne, panne)

    with pytest.raises(ErreurSource, match=message) as erreur:
        objet.tester_connexion()

    assert len(objet.session.appels) == 3
    assert "exemple" not in str(erreur.value) and "secret" not in str(erreur.value)


def test_second_try_succeeds():
    objet = connecteur(requests.ConnectionError(), reponse("jeton"), DICO)

    assert objet.lister_variables()


def test_certificate_error_is_not_retried():
    objet = connecteur(requests.exceptions.SSLError())

    with pytest.raises(ErreurSource, match="certificat"):
        objet.tester_connexion()

    assert len(objet.session.appels) == 1


@pytest.mark.parametrize("adresse, local, message", [
    ("http://csweb.exemple", "1", "https"),
    ("http://localhost:8083", "", "https"),
    ("ftp://csweb.exemple", "", "https"),
    ("https://moi:secret@csweb.exemple", "", "invalide"),
    ("https://csweb.exemple?x=1", "", "invalide"),
    ("https://csweb.exemple:port", "", "invalide"),
])
def test_refused_addresses_send_nothing(monkeypatch, adresse, local, message):
    monkeypatch.setenv("CSWEB_HTTP_LOCAL", local)
    objet = connecteur(adresse=adresse)

    with pytest.raises(ErreurSource, match=message):
        objet.tester_connexion()

    assert objet.session.appels == []


@pytest.mark.parametrize("adresse", [
    "https://csweb.exemple/csweb", "https://csweb.exemple/csweb/", "https://csweb.exemple/csweb/api/",
])
def test_address_with_or_without_api(adresse):
    objet = connecteur(reponse("jeton"), DICO, adresse=adresse)

    objet.lister_variables()

    assert objet.session.appels[0][1] == "https://csweb.exemple/csweb/api/token"


@pytest.mark.parametrize("nom", ["../users", "A B", "A/cases"])
def test_dictionary_name_cannot_change_the_address(nom):
    with pytest.raises(ErreurSource, match="Nom de dictionnaire"):
        connecteur(dictionnaire=nom).lister_variables()


def test_missing_settings():
    with pytest.raises(ErreurSource, match="n'est pas réglée"):
        ConnecteurCSPro({}, {}).tester_connexion()
