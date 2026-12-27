import io
import time
import zipfile

from fastapi.testclient import TestClient

from app.connecteurs import VariableSource
from app.main import app
from app.models.controles import AffectationZone, Controle, Regle, ZoneEnquete
from app.models.donnees import EtatSynchro, Soumission, VariableEnquete
from app.models.quotas_enquetes import ObjectifQuota, QuotaEnquete
from app.services.controles import recalculer
from app.services.enquetes import verrouiller_enquete
from app.services.variables import choisir_importantes
from tests.fabriques import entetes, url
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


def test_ten_thousand_submissions_and_twenty_quotas(db, source, record_property):
    objet, chef, agent = enquete_prete(db)
    types = {"age": "nombre", "sexe": "liste", "ville": "texte", "biens": "choix_multiple",
             "naissance": "date"}
    for nom, type_variable in types.items():
        db.add(VariableEnquete(enquete_id=objet.id, nom_source=nom, libelle=nom,
                               type=type_variable))
    for numero in range(20):
        definition = {"combinator": "and", "rules": [
            {"field": "sexe", "operator": "equals", "value": "2"},
            {"field": "age", "operator": "greater_equal", "value": numero},
            {"combinator": "or", "rules": [
                {"field": "ville", "operator": "contains", "value": "fictive"},
                {"field": "biens", "operator": "in_list", "value": "1,3"},
                {"field": "naissance", "operator": "less_than", "value": "2000-01-01"},
            ]},
        ]}
        quota = QuotaEnquete(enquete_id=objet.id, description=f"Quota {numero}",
                             definition=definition)
        db.add(quota)
        db.flush()
        for membre in (chef, agent):
            db.add(ObjectifQuota(enquete_id=objet.id, quota_id=quota.id, membre_id=membre.id,
                                 cible=1000))
    db.commit()
    reponses = {"age": "30", "sexe": "2", "ville": "Ville fictive", "biens": ["2", "3"],
                "naissance": "1996-05-04"}
    source.variables += [VariableSource(n, n, t) for n, t in types.items()]
    source.lignes = [ligne(f"s{i}", q1=f"{i}", **reponses) for i in range(NOMBRE)]
    synchroniser(db, objet)

    debut = time.perf_counter()
    reponse = TestClient(app).get(url(objet, "/quotas"), headers=entetes(chef.user))
    secondes = round(time.perf_counter() - debut, 2)

    assert [(q["realises"], q["signalements"]) for q in reponse.json()] == [(NOMBRE, [])] * 20
    record_property("secondes", secondes)
    print(f"\n{NOMBRE} soumissions, 20 quotas, secondes : {secondes}")


def test_export_of_five_thousand_sheets(db, source, record_property):
    # Six règles et une zone : les colonnes zone et problèmes sont remplies.
    objet, chef, agent = enquete_prete(db)
    for type_regle, parametres in REGLES.items():
        db.add(Regle(enquete_id=objet.id, type=type_regle, active=True, parametres=parametres))
    zone = ZoneEnquete(enquete_id=objet.id, nom="Zone fictive", latitude=6.37,
                       longitude=2.42, rayon_metres=500)
    db.add(zone)
    db.flush()
    db.add(AffectationZone(enquete_id=objet.id, zone_id=zone.id, membre_id=agent.id))
    db.commit()
    source.lignes = [ligne(f"s{i}", q1=f"réponse fictive {i}") for i in range(5000)]
    assert synchroniser(db, objet).etat == EtatSynchro.reussie
    importantes = [v.id for v in db.query(VariableEnquete).filter_by(enquete_id=objet.id)]
    choisir_importantes(db, objet, importantes)
    db.commit()

    client = TestClient(app)
    debut = time.perf_counter()
    reponse = client.get(url(objet, "/soumissions/export.xlsx"), headers=entetes(chef.user))
    secondes = round(time.perf_counter() - debut, 2)

    assert reponse.status_code == 200
    with zipfile.ZipFile(io.BytesIO(reponse.content)) as archive:
        assert archive.read("xl/worksheets/sheet1.xml").count(b"<row ") == 5001
    record_property("secondes", secondes)
    print(f"\nExport de 5000 fiches : {secondes} s, {len(reponse.content) // 1024} Ko")
