"""La source dit qu'un questionnaire n'est pas terminé."""

import pytest

from app.connecteurs import REGISTRE, SoumissionSource
from app.models.donnees import EtatSynchro, VariableEnquete
from app.services.soumissions import reconvertir
from tests.source_fictive import (  # noqa: F401
    enquete_prete, ligne, soumissions, source, synchroniser,
)


@pytest.fixture
def base(db, source):
    objet = enquete_prete(db)[0]
    source.lignes = [ligne("s1"), ligne("s2", etat="3"), ligne("s3", etat="9"), ligne("s4")]
    source.partielles = frozenset({"s1", "s2", "s3"})
    return objet


def statuts(db, objet):
    return {
        i: (s.statut.value if s.statut else None, s.validite and s.validite.value)
        for i, s in soumissions(db, objet).items()
    }


def test_partial_mark_gives_the_status_except_for_a_declared_refusal(db, base):
    synchro = synchroniser(db, base)

    assert synchro.etat == EtatSynchro.reussie
    assert statuts(db, base) == {
        "s1": ("partiel", None), "s2": ("refus", None),
        "s3": ("partiel", None), "s4": ("complet", "valide"),
    }
    # La valeur inconnue reste à corriger dans les réglages.
    assert synchro.statuts_non_declares == 1


def test_no_status_variable_needed(db, base, source):
    db.query(VariableEnquete).filter_by(enquete_id=base.id, fonction="statut").update(
        {"fonction": None, "valeurs_statut": None}
    )
    db.commit()

    synchroniser(db, base)

    assert statuts(db, base)["s1"] == ("partiel", None)
    assert statuts(db, base)["s2"] == ("partiel", None)


def test_finishing_a_questionnaire_is_a_change(db, base, source):
    synchroniser(db, base)
    source.partielles = frozenset({"s2", "s3"})

    synchro = synchroniser(db, base)

    assert synchro.modifiees == 1
    assert statuts(db, base)["s1"] == ("complet", "valide")


def test_conversion_without_reading_the_source_keeps_the_mark(db, base):
    synchroniser(db, base)

    reconvertir(db, base)
    db.commit()

    assert statuts(db, base)["s1"] == ("partiel", None)


def test_same_identifier_with_two_marks_is_a_failure(db, base, source, monkeypatch):
    class DeuxFois(source):
        def lire_soumissions(self):
            yield [SoumissionSource("s1", {}, True), SoumissionSource("s1", {}, False)]

    monkeypatch.setitem(REGISTRE, "cspro", DeuxFois)

    synchro = synchroniser(db, base)

    assert synchro.etat == EtatSynchro.echec and "deux fois" in synchro.erreur
