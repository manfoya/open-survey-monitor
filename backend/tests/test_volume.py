import time

from app.models.donnees import EtatSynchro, Soumission
from tests.source_fictive import enquete_prete, ligne, source, synchroniser  # noqa: F401

NOMBRE = 10_000


def test_ten_thousand_submissions(db, source, record_property):
    objet = enquete_prete(db)[0]
    source.lignes = [ligne(f"s{i}", q1=f"réponse fictive {i}") for i in range(NOMBRE)]
    mesures = {}

    def mesurer(nom):
        debut = time.perf_counter()
        synchro = synchroniser(db, objet)
        mesures[nom] = round(time.perf_counter() - debut, 2)
        assert synchro.etat == EtatSynchro.reussie
        return synchro

    assert mesurer("ajout").ajoutees == NOMBRE
    assert mesurer("sans_changement").modifiees == 0
    source.lignes = [ligne(i, q1="modifiée") for i, _ in source.lignes]
    assert mesurer("toutes_modifiees").modifiees == NOMBRE

    assert db.query(Soumission).count() == NOMBRE
    record_property("secondes", mesures)
    print(f"\n{NOMBRE} soumissions, secondes : {mesures}")
