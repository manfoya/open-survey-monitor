import time

from app.models.controles import AffectationZone, Controle, Regle, ZoneEnquete
from app.models.donnees import EtatSynchro, Soumission
from app.services.controles import recalculer
from app.services.enquetes import verrouiller_enquete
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


REGLES = {
    "duree_minimale": {"minutes": 30},
    "heures_travail": {"debut": "08:00", "fin": "18:00"},
    "jours_interdits": {"jours_semaine": [7], "dates": []},
    "gps": {},
    "max_par_jour": {"maximum": 20},
    "doublon": {},
}


def test_ten_thousand_submissions_with_every_rule(db, source, record_property):
    objet, _, agent = enquete_prete(db)
    for type_regle, parametres in REGLES.items():
        db.add(Regle(enquete_id=objet.id, type=type_regle, active=True, parametres=parametres))
    zone = ZoneEnquete(enquete_id=objet.id, nom="Zone fictive", latitude=6.37,
                       longitude=2.42, rayon_metres=500)
    db.add(zone)
    db.flush()
    db.add(AffectationZone(enquete_id=objet.id, zone_id=zone.id, membre_id=agent.id))
    db.commit()
    # 100 jours de 100 soumissions, pour le même agent : le cas le plus chargé.
    source.lignes = [
        ligne(f"s{i}", jour=f"2026-{1 + i // 2500:02}-{1 + i // 100 % 25:02}")
        for i in range(NOMBRE)
    ]
    mesures = {}

    def mesurer(nom, action):
        debut = time.perf_counter()
        action()
        mesures[nom] = round(time.perf_counter() - debut, 2)

    def recalcul():
        verrouiller_enquete(db, objet.id)
        recalculer(db, objet.id)
        db.commit()

    mesurer("synchro_ajout", lambda: synchroniser(db, objet))
    mesurer("synchro_sans_changement", lambda: synchroniser(db, objet))
    mesurer("recalcul_seul", recalcul)

    assert db.query(Soumission).count() == NOMBRE
    assert db.query(Controle).count() == NOMBRE * len(REGLES)
    record_property("secondes", mesures)
    print(f"\n{NOMBRE} soumissions, {len(REGLES)} règles, secondes : {mesures}")
