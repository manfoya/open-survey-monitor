"""Suppression définitive d'une enquête terminée."""

import threading
from datetime import date

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text

from app.core.database import SessionLocal
from app.main import app
from app.models.admin import TraceAdmin
from app.models.controles import AffectationZone, Controle, Evaluation, Regle, ZoneEnquete
from app.models.donnees import (
    EtatSynchro, ExportFiches, ModaliteEnquete, OrigineSynchro, Synchro,
)
from app.models.enquetes import Enquete, StatutEnquete
from app.models.messages_enquetes import DestinataireMessage, MessageEnquete
from app.models.quotas_enquetes import ObjectifQuota, QuotaEnquete
from app.models.users import User
from app.services import enquetes as regles
from tests import fabriques

client = TestClient(app)

# Ce qui ne dépend d'aucune enquête, ou lui survit.
HORS_ENQUETE = {"users", "trace_admin", "essais_connexion", "alembic_version"}


def contenu(db):
    """Toutes les lignes de toutes les tables liées à une enquête."""
    db.commit()
    tables = set(inspect(db.get_bind()).get_table_names()) - HORS_ENQUETE
    return {
        table: sorted(db.execute(text(f"SELECT t::text FROM {table} t")).scalars())
        for table in tables
    }


def remplie(db, nom, statut=StatutEnquete.terminee):
    """Une enquête avec au moins une ligne dans chaque table."""
    objet = fabriques.enquete(db, nom=nom, statut=statut)
    prefixe = nom.split()[-1].lower()
    chef = fabriques.membre(db, objet, f"{prefixe}.chef", 1)
    agent = fabriques.membre(db, objet, f"{prefixe}.agent", 2, chef, code_agent="A1")
    variable = fabriques.variable(db, objet, "q1", rang_fiche=1)
    fiche = fabriques.soumission(db, objet, "f1", agent)
    zone = ZoneEnquete(
        enquete_id=objet.id, nom="Zone", latitude=0, longitude=0, rayon_metres=10
    )
    quota = QuotaEnquete(
        enquete_id=objet.id, description="Fictif", definition={}, createur_id=chef.id
    )
    message = MessageEnquete(
        enquete_id=objet.id, expediteur_id=chef.id, cible="tous", titre="t", contenu="c"
    )
    db.add_all([zone, quota, message])
    db.flush()
    db.add_all([
        ModaliteEnquete(variable_id=variable.id, valeur="1", libelle="Un"),
        Regle(enquete_id=objet.id, type="gps"),
        Controle(soumission_id=fiche.id, type_regle="gps", resultat="echoue"),
        Evaluation(
            soumission_id=fiche.id, membre_id=chef.id, decision="rejetee", problemes=[],
            reponses_empreinte="x",
        ),
        AffectationZone(
            enquete_id=objet.id, zone_id=zone.id, membre_id=agent.id, date_debut=date(2026, 1, 1)
        ),
        ObjectifQuota(enquete_id=objet.id, quota_id=quota.id, membre_id=agent.id, cible=1),
        DestinataireMessage(message_id=message.id, membre_id=agent.id, enquete_id=objet.id),
        ExportFiches(enquete_id=objet.id, membre_id=chef.id, filtres={}, fiches=1),
        Synchro(
            enquete_id=objet.id, origine=OrigineSynchro.manuelle, etat=EtatSynchro.reussie,
            demandee_par=chef.user_id,
        ),
    ])
    db.commit()
    return objet


@pytest.fixture
def moi(db):
    return fabriques.entetes(fabriques.admin(db))


def adresse(objet):
    return f"/api/v1/admin/enquetes/{objet.id}/suppression"


def supprimer(moi, objet, nom=None):
    return client.post(adresse(objet), headers=moi, json={"nom": nom or objet.nom})


def test_everything_goes_and_the_other_survey_is_untouched(db, moi):
    remplie(db, "Enquête Beta")
    avant = contenu(db)
    alpha = remplie(db, "Enquête Alpha")
    complet = contenu(db)
    # Chaque table a bien des lignes de l'enquête à supprimer.
    assert [t for t in complet if len(complet[t]) <= len(avant[t])] == []
    comptes = db.execute(text("SELECT count(*) FROM users")).scalar()

    assert client.get(adresse(alpha), headers=moi).json() == {"fiches": 1, "membres": 2}
    assert supprimer(moi, alpha).status_code == 204

    assert contenu(db) == avant
    assert db.execute(text("SELECT count(*) FROM users")).scalar() == comptes
    trace = db.query(TraceAdmin).one()
    assert (trace.action, trace.acteur, trace.enquete, trace.compte, trace.detail) == (
        "Enquête supprimée", "admin.fictif", "Enquête Alpha", None, None
    )
    assert trace.fait_le


@pytest.mark.parametrize("nom", ["enquête alpha", "Enquête Alpha ", "Enquête", " "])
def test_the_exact_name_is_required(db, moi, nom):
    alpha = remplie(db, "Enquête Alpha")
    avant = contenu(db)

    assert supprimer(moi, alpha, nom).status_code == 400

    assert contenu(db) == avant
    assert db.query(TraceAdmin).count() == 0


@pytest.mark.parametrize("statut", [StatutEnquete.preparation, StatutEnquete.active])
def test_only_a_finished_survey(db, moi, statut):
    alpha = remplie(db, "Enquête Alpha", statut)

    assert supprimer(moi, alpha).status_code == 409
    assert db.query(Enquete).count() == 1


@pytest.mark.parametrize("etat", [EtatSynchro.en_attente, EtatSynchro.en_cours])
def test_not_while_a_sync_is_pending_or_running(db, moi, etat):
    alpha = remplie(db, "Enquête Alpha")
    db.add(Synchro(enquete_id=alpha.id, origine=OrigineSynchro.manuelle, etat=etat))
    db.commit()

    reponse = supprimer(moi, alpha)

    assert reponse.status_code == 409
    assert "synchro" in reponse.json()["detail"]
    assert db.query(Enquete).count() == 1


def test_a_reopening_at_the_same_time_wins_or_loses_as_a_whole(db):
    """La suppression attend le verrou de l'enquête, puis relit son statut."""
    alpha = remplie(db, "Enquête Alpha")
    alpha_id, nom = alpha.id, alpha.nom
    db.commit()
    resultat = []

    def supprimer_en_parallele():
        with SessionLocal() as autre:
            # Lue avant la réouverture : le verrou doit la relire.
            autre.get(Enquete, alpha_id)
            try:
                enquete = regles.verrouiller_enquete(autre, alpha_id)
                regles.supprimer_enquete(autre, enquete, nom)
                autre.commit()
                resultat.append("supprimée")
            except HTTPException as refus:
                resultat.append(refus.status_code)

    reouverture = regles.verrouiller_enquete(db, alpha_id)
    fil = threading.Thread(target=supprimer_en_parallele)
    fil.start()
    fil.join(timeout=1)
    assert fil.is_alive() and resultat == []
    reouverture.statut = StatutEnquete.active
    db.commit()
    fil.join(timeout=20)

    assert resultat == [409]
    assert db.query(Enquete).count() == 1


@pytest.mark.parametrize("methode", ["get", "post"])
def test_reserved_to_the_admin(db, methode):
    alpha = remplie(db, "Enquête Alpha")
    chef = db.execute(text("SELECT user_id FROM membres ORDER BY id LIMIT 1")).scalar()
    headers = fabriques.entetes(db.get(User, chef))
    corps = {"json": {"nom": alpha.nom}} if methode == "post" else {}

    assert client.request(methode, adresse(alpha), headers=headers, **corps).status_code == 403


def test_the_demonstration_refuses(db, moi, monkeypatch):
    alpha = remplie(db, "Enquête Alpha")
    monkeypatch.setenv("DEMO", "1")

    assert supprimer(moi, alpha).status_code == 403
    assert db.query(Enquete).count() == 1
