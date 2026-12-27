"""
Contre le vrai CSWeb de test (tests/csweb). Ignorés s'il ne tourne pas.

    cd tests/csweb && docker compose up -d --build
    docker compose exec csweb php /preparer.php
"""

import json
import time

import pytest
import requests

from app.connecteurs import ErreurSource
from app.connecteurs.cspro import ConnecteurCSPro
from app.core.secret_source import chiffrer
from app.models.donnees import EtatSynchro, VariableEnquete
from app.models.enquetes import StatutEnquete
from app.services.soumissions import reconvertir
from app.services.variables import regler_variable
from tests import fabriques
from tests.csweb_fictif import (
    ADRESSE, DICTIONNAIRE, LECTEUR, SANS_DONNEES, ServeurDeTest, codes, fiche,
)
from tests.source_fictive import soumissions, synchroniser


def pret() -> bool:
    try:
        ServeurDeTest()
    except requests.RequestException:
        return False
    return True


pytestmark = pytest.mark.skipif(not pret(), reason="Le CSWeb de test ne tourne pas.")


@pytest.fixture(autouse=True)
def http_local(monkeypatch):
    monkeypatch.setenv("CSWEB_HTTP_LOCAL", "1")


@pytest.fixture
def serveur():
    objet = ServeurDeTest()
    objet.vider()
    yield objet
    objet.vider()


def connecteur(compte=LECTEUR, adresse=ADRESSE, dictionnaire=DICTIONNAIRE):
    return ConnecteurCSPro({"adresse": adresse, "dictionnaire": dictionnaire}, dict(compte))


def numeros(soumissions_lues) -> list:
    return [int(s.reponses["HH_NUMBER"]) for s in soumissions_lues]


def lire(objet) -> list:
    return [s for lot in objet.lire_soumissions() for s in lot]


def test_connection_and_variables(serveur):
    assert connecteur().tester_connexion()
    variables = {v.nom: v for v in connecteur().lister_variables()}
    assert variables["HH_AGE"].repetee and not variables["HH_TENURE"].repetee


@pytest.mark.parametrize("options, message", [
    ({"compte": {**LECTEUR, "password": "Faux-mot-de-passe"}}, "Mauvais identifiants"),
    ({"compte": SANS_DONNEES}, "Droits insuffisants"),
    ({"dictionnaire": "INCONNU_DICT"}, "Dictionnaire inconnu"),
    ({"adresse": "http://localhost:1"}, "injoignable"),
    ({"adresse": f"{ADRESSE}/ailleurs"}, "vérifiez l'adresse"),
])
def test_clear_messages(options, message):
    objet = connecteur(**options)
    objet.PAUSE = 0

    with pytest.raises(ErreurSource, match=message):
        objet.tester_connexion()


def test_expired_token_is_renewed(serveur):
    serveur.envoyer([fiche(1)])
    objet = connecteur()
    objet.tester_connexion()
    objet._jeton = "jeton-perime"

    assert numeros(lire(objet)) == [1]


def test_deleted_and_partial_cases(serveur):
    serveur.envoyer([fiche(1), fiche(2, partielle=True), fiche(3)])
    serveur.envoyer([fiche(3, supprimee=True, revision=2)])

    lues = lire(connecteur())

    assert numeros(lues) == [1, 2]
    assert [s.partielle for s in lues] == [False, True]


def test_cases_added_changed_and_deleted_while_reading(serveur):
    serveur.envoyer([fiche(n) for n in range(1, 10)])
    objet = connecteur()
    objet.TAILLE_PAGE = 3
    lots = objet.lire_soumissions()
    lues = list(next(lots))

    serveur.envoyer([
        fiche(10),
        # Une fiche déjà lue et une pas encore lue sont modifiées, puis supprimées.
        fiche(1, revision=2, HH_TENURE=2), fiche(5, revision=2, HH_TENURE=2),
        fiche(2, supprimee=True, revision=2), fiche(6, supprimee=True, revision=2),
    ])
    for lot in lots:
        lues += lot

    assert numeros(lues) == [1, 2, 3, 4, 5, 7, 8, 9, 10]
    assert dict(zip(numeros(lues), (s.reponses["HH_TENURE"] for s in lues)))[5] == "2"
    # La lecture suivante voit le reste.
    suivantes = lire(connecteur())
    assert numeros(suivantes) == [1, 3, 4, 5, 7, 8, 9, 10]
    assert suivantes[0].reponses["HH_TENURE"] == "2"


@pytest.fixture
def enquete_cspro(db):
    objet = fabriques.enquete(db, statut=StatutEnquete.active)
    objet.config_source = {"adresse": ADRESSE, "dictionnaire": DICTIONNAIRE}
    objet.secret_source = chiffrer(LECTEUR)
    db.commit()
    chef = fabriques.membre(db, objet, "chef.fictif", 1)
    fabriques.membre(db, objet, "agent.fictif", 2, chef, droits=["collecter"], code_agent="A1")
    return objet


def regler_fonctions(db, objet):
    fonctions = {
        "HH_INTERVIEWER_CODE": {"fonction": "agent"},
        "HH_START_INTERVIEW_TIME": {"fonction": "debut", "format_date": "unix"},
        "HH_END_INTERVIEW_TIME": {"fonction": "fin", "format_date": "unix"},
        "HH_GPS_LATITUDE": {"fonction": "latitude"},
        "HH_GPS_LONGITUDE": {"fonction": "longitude"},
    }
    for nom, reglage in fonctions.items():
        variable = db.query(VariableEnquete).filter_by(enquete_id=objet.id, nom_source=nom).one()
        regler_variable(db, variable, reglage)
    reconvertir(db, objet)
    db.commit()


def test_a_survey_synchronised_from_csweb(db, serveur, enquete_cspro):
    serveur.envoyer([fiche(1), fiche(2, partielle=True), fiche(3)])
    revision = serveur.revision()

    synchro = synchroniser(db, enquete_cspro)

    assert synchro.etat == EtatSynchro.reussie, synchro.erreur
    assert (synchro.lues, synchro.ajoutees) == (3, 3)
    regler_fonctions(db, enquete_cspro)
    lignes = {int(s.reponses["HH_NUMBER"]): s for s in soumissions(db, enquete_cspro).values()}
    assert [lignes[n].statut.value for n in (1, 2, 3)] == ["complet", "partiel", "complet"]
    assert lignes[1].membre_id and (lignes[1].latitude, lignes[1].longitude) == (6.37, 2.42)
    assert (lignes[1].fin - lignes[1].debut).total_seconds() == 1800
    # Rien n'a été écrit dans CSWeb.
    assert serveur.revision() == revision

    serveur.envoyer([fiche(3, supprimee=True, revision=2)])
    synchro = synchroniser(db, enquete_cspro)

    assert (synchro.lues, synchro.modifiees, synchro.supprimees) == (2, 0, 1)


def test_an_unreadable_case_does_not_block_the_others(db, serveur, enquete_cspro):
    serveur.envoyer([fiche(1), fiche(2)])
    synchroniser(db, enquete_cspro)
    serveur.envoyer([fiche(2, revision=2, HH_TENURE="pas un nombre"), fiche(3)])

    synchro = synchroniser(db, enquete_cspro)

    assert synchro.etat == EtatSynchro.reussie, synchro.erreur
    assert (synchro.lues, synchro.ajoutees, synchro.supprimees, synchro.illisibles) == (3, 1, 0, 1)
    assert synchro.fiches_illisibles == [
        {"id_source": fiche(2)["uuid"], "raison": "HH_TENURE : nombre attendu"}
    ]
    assert soumissions(db, enquete_cspro)[fiche(2)["uuid"]].reponses["HH_TENURE"] == "1"


def publication(nom: str, *items) -> str:
    def nomme(nom, **champs):
        return {"name": nom, "labels": [{"text": nom.title()}], **champs}

    return json.dumps({
        "software": "CSPro", "version": 8.1, "fileType": "dictionary", "name": nom,
        "labels": [{"text": nom}], "recordType": {"start": 1, "length": 1},
        "defaults": {"decimalMark": True, "zeroFill": True}, "relativePositions": True,
        "levels": [nomme(
            "NIVEAU", ids={"items": [
                nomme("NUMERO", contentType="numeric", start=2, length=4, zeroFill=True)
            ]},
            records=[nomme(
                "REPONSES", recordType="1", occurrences={"required": True, "maximum": 1},
                items=[nomme(n, contentType=t, **c) for n, t, c in items],
            )],
        )],
    })


def valeurs(nom, *codes_possibles):
    return [{"name": f"{nom}_VS1", "labels": [{"text": nom}], "values": [
        {"labels": [{"text": f"Choix {c}"}], "pairs": [{"value": c}]} for c in codes_possibles
    ]}]


def test_photos_audio_and_check_boxes(serveur):
    serveur.publier(publication(
        "PHOTOS_DICT",
        ("PHOTO", "image", {"length": 1}),
        ("VOIX", "audio", {"length": 1}),
        ("CHOIX", "alpha", {"length": 3, "valueSets": valeurs("CHOIX", "A", "B", "C"),
                            "capture": {"type": "checkBox"}}),
    ))
    serveur.vider("PHOTOS_DICT")
    photo = {"metadata": {"mime": "image/jpeg"}, "signature": "0" * 32}
    serveur.envoyer([{
        "key": "0001", "uuid": "11111111-2222-3333-4444-555555555555",
        "NIVEAU": {**codes(NUMERO=1), "REPONSES": [{"PHOTO": photo, **codes(CHOIX="AC")}]},
        "clock": [{"deviceId": "0a0027000009", "revision": 1}],
    }], "PHOTOS_DICT")
    revision = serveur.revision("PHOTOS_DICT")
    objet = connecteur(dictionnaire="PHOTOS_DICT")

    assert [(v.nom, v.type) for v in objet.lister_variables()] == [
        ("NUMERO", "nombre"), ("CHOIX", "choix_multiple"),
    ]
    assert [s.reponses for s in lire(objet)] == [{"NUMERO": "0001", "CHOIX": ["A", "C"]}]
    assert serveur.revision("PHOTOS_DICT") == revision


def test_dictionary_of_an_old_version(serveur):
    ancien = "\r\n".join([
        "[Dictionary]", "Version=CSPro 7.7", "Label=Ancien", "Name=ANCIEN_DICT",
        "RecordTypeStart=1", "RecordTypeLen=1", "Positions=Relative", "ZeroFill=Yes",
        "DecimalChar=No", "",
        "[Level]", "Label=Niveau", "Name=NIVEAU", "",
        "[IdItems]", "",
        "[Item]", "Label=Numero", "Name=NUMERO", "Start=2", "Len=4", "",
        "[Record]", "Label=Reponses", "Name=REPONSES", "RecordTypeValue='1'", "RecordLen=6", "",
        "[Item]", "Label=Q", "Name=Q", "Start=6", "Len=1", "", "",
    ])
    serveur.publier(ancien)

    with pytest.raises(ErreurSource, match="antérieure à 8.0"):
        connecteur(dictionnaire="ANCIEN_DICT").tester_connexion()


def test_5000_cases(db, serveur, enquete_cspro):
    serveur.envoyer([fiche(n) for n in range(1, 5001)])

    depart = time.perf_counter()
    lues = lire(connecteur())
    lecture = time.perf_counter() - depart

    assert sorted(numeros(lues)) == list(range(1, 5001))
    depart = time.perf_counter()
    synchro = synchroniser(db, enquete_cspro)
    print(f"\n5 000 fiches : lecture {lecture:.1f} s, synchro {time.perf_counter() - depart:.1f} s")
    assert synchro.etat == EtatSynchro.reussie, synchro.erreur
    assert synchro.ajoutees == 5000
