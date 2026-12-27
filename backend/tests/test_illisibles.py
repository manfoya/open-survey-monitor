"""La source signale un questionnaire qu'elle ne sait pas lire."""

import pytest
from fastapi.testclient import TestClient

from app.connecteurs import REGISTRE, SoumissionSource
from app.main import app
from app.models.donnees import EtatSynchro
from tests.fabriques import admin, entetes, ADMIN_URL
from tests.source_fictive import (  # noqa: F401
    SECRET, enquete_prete, ligne, soumissions, source, synchroniser,
)

client = TestClient(app)


@pytest.fixture
def base(db, source):
    objet = enquete_prete(db)[0]
    source.lignes = [ligne("s1"), ligne("s2"), ligne("s3")]
    synchroniser(db, objet)
    return objet


def identifiants(nombre, debut=0):
    return [f"s{n:03d}" for n in range(debut, debut + nombre)]


def test_old_version_is_kept_and_nothing_is_created(db, base, source):
    source.lignes = [ligne("s1", q1="changé"), ligne("s2", q1="changé"), ligne("s9")]
    source.illisibles = {"s1": "Q1 : texte attendu", "s9": "forme inattendue"}

    synchro = synchroniser(db, base)

    assert synchro.etat == EtatSynchro.reussie, synchro.erreur
    assert (synchro.lues, synchro.ajoutees, synchro.modifiees, synchro.supprimees) == (3, 0, 1, 1)
    assert synchro.illisibles == 2
    assert synchro.fiches_illisibles == [
        {"id_source": "s1", "raison": "Q1 : texte attendu"},
        {"id_source": "s9", "raison": "forme inattendue"},
    ]
    lignes = soumissions(db, base)
    assert set(lignes) == {"s1", "s2", "s3"}
    assert lignes["s1"].reponses["q1"] == "oui" and lignes["s1"].supprimee_le is None
    assert lignes["s1"].validite.value == "valide"
    assert lignes["s3"].supprimee_le is not None


def test_a_deleted_one_that_comes_back_unreadable_is_present_again(db, base, source):
    source.lignes = [ligne("s2"), ligne("s3")]
    synchroniser(db, base)
    source.lignes = [ligne("s1"), ligne("s2"), ligne("s3")]
    source.illisibles = {"s1": "forme inattendue"}

    synchro = synchroniser(db, base)

    assert synchro.modifiees == 1
    assert soumissions(db, base)["s1"].supprimee_le is None


@pytest.mark.parametrize("illisibles, lisibles, etat", [
    (9, 1, EtatSynchro.reussie),
    (10, 90, EtatSynchro.reussie),
    (11, 89, EtatSynchro.echec),
    (10, 0, EtatSynchro.echec),
])
def test_threshold_is_at_least_10_and_more_than_10_percent(
    db, base, source, illisibles, lisibles, etat
):
    mauvaises = identifiants(illisibles)
    source.lignes = [ligne("s1"), ligne("s2"), ligne("s3")][:min(3, lisibles)]
    source.lignes += [ligne(i) for i in identifiants(lisibles - len(source.lignes), 500)]
    source.lignes += [ligne(i) for i in mauvaises]
    source.illisibles = dict.fromkeys(mauvaises, "forme inattendue")

    synchro = synchroniser(db, base)

    assert synchro.etat == etat, synchro.erreur
    assert synchro.illisibles == illisibles
    if etat == EtatSynchro.echec:
        assert f"{illisibles} questionnaires sur {illisibles + lisibles}" in synchro.erreur
        assert set(soumissions(db, base)) == {"s1", "s2", "s3"}
        assert all(s.supprimee_le is None for s in soumissions(db, base).values())


def test_only_the_first_20_identifiers_are_kept(db, base, source):
    mauvaises = identifiants(25)
    source.lignes = [ligne(i) for i in mauvaises]
    source.illisibles = dict.fromkeys(mauvaises, "forme inattendue")

    synchro = synchroniser(db, base)

    assert synchro.illisibles == 25
    assert [f["id_source"] for f in synchro.fiches_illisibles] == mauvaises[:20]


def test_reasons_never_show_the_source_and_the_api_returns_them(db, base, source):
    source.lignes = [ligne("s1"), ligne("s2"), ligne("s3")]
    source.illisibles = {"s1": f"refus de {SECRET['password']}"}
    synchroniser(db, base)

    reponse = client.get(f"{ADMIN_URL}/{base.id}/synchros", headers=entetes(admin(db)))

    derniere = reponse.json()[0]
    assert derniere["illisibles"] == 1
    assert derniere["fiches_illisibles"] == [{"id_source": "s1", "raison": "refus de ***"}]


def test_an_answer_that_cannot_be_stored_is_unreadable(db, base, source, monkeypatch):
    class Impossible(source):
        def lire_soumissions(self):
            yield [SoumissionSource("s1", {"q1": float("nan")})]
            yield [SoumissionSource(i, dict(r)) for i, r in [ligne("s2"), ligne("s3")]]

    monkeypatch.setitem(REGISTRE, "cspro", Impossible)

    synchro = synchroniser(db, base)

    assert synchro.etat == EtatSynchro.reussie, synchro.erreur
    assert [f["id_source"] for f in synchro.fiches_illisibles] == ["s1"]
    assert soumissions(db, base)["s1"].reponses["q1"] == "oui"
