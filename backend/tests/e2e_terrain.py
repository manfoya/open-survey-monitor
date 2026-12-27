"""
Fiches fictives pour les tests du navigateur des pages d'une enquête. Les jours sont
placés autour de la semaine en cours ; frontend/e2e/outils.ts fait le même calcul.

- « Enquête Terrain » : lue par les tests, jamais modifiée.
- « Enquête Décisions » : les tests y décident.
- « Enquête Close » : terminée. « Enquête Vide » : sans aucune fiche.
- « Enquête Énorme » : plus de fiches que la carte n'en montre.
- « Enquête Équipe » : les tests y changent l'équipe.
- « Enquête Quotas » : les tests y créent des quotas et des objectifs.
- « Enquête Réglages » : les tests y changent les réglages.
"""

from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import insert

from app.models.controles import AffectationZone, Regle, ZoneEnquete
from app.models.donnees import (
    EtatSynchro, ModaliteEnquete, OrigineSynchro, Soumission, Synchro, VariableEnquete,
)
from app.models.enquetes import TOUS_LES_DROITS, StatutEnquete
from app.models.quotas_enquetes import ObjectifQuota, QuotaEnquete
from app.services.controles import recalculer
from tests import fabriques

FUSEAU = ZoneInfo("Africa/Porto-Novo")
CENTRE = (6.36, 2.39)


def _lundi_dernier():
    aujourdhui = datetime.now(FUSEAU).date()
    return aujourdhui - timedelta(days=aujourdhui.weekday() + 7)


def _enquete(db, nom, niveaux, statut=StatutEnquete.active):
    """niveaux : [(nom, droits)] à partir de la position 2."""
    objet = fabriques.enquete(db, niveaux=len(niveaux) + 1, statut=statut, nom=nom)
    fabriques.niveau(db, objet, 1).nom = "Directeur"
    for position, (libelle, droits) in enumerate(niveaux, start=2):
        niveau = fabriques.niveau(db, objet, position)
        niveau.nom, niveau.droits = libelle, droits
    db.commit()
    return objet


def _variables(db, objet, importantes):
    for ordre, (nom, libelle, type_, modalites) in enumerate([
        ("SEXE", "Sexe", "liste", [("1", "Homme"), ("2", "Femme")]),
        ("AGE", "Âge", "nombre", []),
        ("NOTE", "Remarque de l'agent", "texte", []),
    ]):
        db.add(VariableEnquete(
            enquete_id=objet.id, nom_source=nom, libelle=libelle, type=type_, ordre=ordre,
            rang_fiche=importantes.index(nom) if nom in importantes else None,
            modalites=[ModaliteEnquete(valeur=v, libelle=l) for v, l in modalites],
        ))
    db.commit()


def _fiche(
    db, objet, nom, membre, jour, heure=9, minutes=30, position=CENTRE, statut="complet", **champs
):
    debut = datetime.combine(jour, time(heure, 0), FUSEAU)
    fabriques.soumission(
        db, objet, nom, membre, statut=statut, date_entretien=jour, debut=debut,
        fin=debut + timedelta(minutes=minutes),
        latitude=position and position[0], longitude=position and position[1],
        code_agent=champs.pop("code_agent", membre and membre.code_agent),
        reponses={"SEXE": "2", "AGE": 42, "NOTE": f"remarque {nom}"},
    )


def _regles(db, objet):
    for type_regle, parametres in [("duree_minimale", {"minutes": 15}), ("gps", {})]:
        db.add(Regle(enquete_id=objet.id, type=type_regle, active=True, parametres=parametres))


def _zone(db, objet, membre):
    zone = ZoneEnquete(
        enquete_id=objet.id, nom="Quartier Fictif", latitude=CENTRE[0], longitude=CENTRE[1],
        rayon_metres=500,
    )
    db.add(zone)
    db.flush()
    db.add(AffectationZone(enquete_id=objet.id, zone_id=zone.id, membre_id=membre.id))


def _terrain(db, lundi):
    objet = _enquete(db, "Enquête Terrain", [
        ("Superviseur", TOUS_LES_DROITS),
        ("Chef d'équipe", ["voir_details_controles", "evaluer_soumissions", "gerer_membres"]),
        ("Enquêteur", ["collecter"]),
    ])
    directrice = fabriques.membre(db, objet, "t.directrice", 1)
    superviseur = fabriques.membre(db, objet, "t.superviseur", 2, directrice)
    chef = fabriques.membre(db, objet, "t.chef", 3, superviseur)
    agent1 = fabriques.membre(db, objet, "t.agent1", 4, chef, code_agent="001")
    agent2 = fabriques.membre(db, objet, "t.agent2", 4, chef, code_agent="002")
    _variables(db, objet, ["SEXE", "AGE"])
    _zone(db, objet, chef)
    _regles(db, objet)

    def jour(n):
        return lundi + timedelta(days=n)

    _fiche(db, objet, "t-ok", agent1, jour(0))
    _fiche(db, objet, "t-courte", agent1, jour(0), 10, minutes=6)
    _fiche(db, objet, "t-sans-gps", agent1, jour(0), 11, position=None)
    _fiche(db, objet, "t-loin", agent1, jour(0), 12, position=(6.4111, 2.39))
    _fiche(db, objet, "t-ok2", agent2, jour(1))
    _fiche(db, objet, "t-sans-gps2", agent2, jour(1), 10, position=None)
    _fiche(db, objet, "t-partielle", agent1, jour(2), statut="partiel")
    _fiche(db, objet, "t-refus", agent1, jour(2), 10, statut="refus")
    _fiche(db, objet, "t-inconnu", None, jour(2), 11, code_agent="999")
    _fiche(db, objet, "t-dimanche", agent1, jour(6), position=None)
    _fiche(db, objet, "t-aujourdhui", agent1, datetime.now(FUSEAU).date(), 0, minutes=20)
    # Beaucoup de points proches, quatre semaines plus tôt, pour les regroupements.
    for n in range(40):
        _fiche(
            db, objet, f"t-masse-{n:02d}", agent2, jour(-28),
            position=(CENTRE[0] + n % 8 * 0.0001, CENTRE[1] + n // 8 * 0.0001),
        )
    db.add(Synchro(
        enquete_id=objet.id, origine=OrigineSynchro.manuelle, etat=EtatSynchro.reussie,
        fin=datetime.now(timezone.utc), lues=50, illisibles=1,
        fiches_illisibles=[{"id_source": "fiche-abimee", "raison": "Variable AGE illisible."}],
    ))
    db.commit()
    recalculer(db, objet.id)


def _decisions(db, lundi):
    objet = _enquete(db, "Enquête Décisions", [
        ("Chef d'équipe", ["voir_details_controles", "evaluer_soumissions"]),
        ("Enquêteur", ["collecter"]),
    ])
    directrice = fabriques.membre(db, objet, "d.directrice", 1)
    chef = fabriques.membre(db, objet, "d.chef", 2, directrice)
    agent = fabriques.membre(db, objet, "d.agent", 3, chef, code_agent="010")
    _variables(db, objet, [])
    _regles(db, objet)
    _zone(db, objet, chef)
    for n in range(1, 7):
        _fiche(db, objet, f"d-{n}", agent, lundi, 7 + n, position=None)
    _fiche(db, objet, "d-courte", agent, lundi, 15, minutes=6)
    _fiche(db, objet, "d-bonne", agent, lundi, 16)
    recalculer(db, objet.id)


def _close(db, lundi):
    objet = _enquete(db, "Enquête Close", [("Enquêteur", ["collecter"])])
    directrice = fabriques.membre(db, objet, "c.directrice", 1)
    agent = fabriques.membre(db, objet, "c.agent", 2, directrice, code_agent="020")
    _variables(db, objet, ["SEXE"])
    _regles(db, objet)
    _zone(db, objet, directrice)
    _fiche(db, objet, "c-1", agent, lundi, position=None)
    _fiche(db, objet, "c-2", agent, lundi, 10)
    recalculer(db, objet.id)
    objet.statut = StatutEnquete.terminee
    db.commit()


def _enorme(db, lundi):
    """Plus de fiches que la carte n'en montre."""
    objet = _enquete(db, "Enquête Énorme", [("Enquêteur", ["collecter"])])
    fabriques.membre(db, objet, "g.directrice", 1)
    db.execute(insert(Soumission), [
        {
            "enquete_id": objet.id, "id_source": f"g-{n}", "reponses": {},
            "statut": "complet", "validite": "valide", "date_entretien": lundi,
            "latitude": CENTRE[0] + n % 100 * 0.001, "longitude": CENTRE[1] + n // 100 * 0.001,
        }
        for n in range(5001)
    ])
    db.commit()


def _equipe(db, lundi):
    """Les tests y ajoutent, modifient et retirent des personnes."""
    objet = _enquete(db, "Enquête Équipe", [
        ("Chef d'équipe", ["gerer_membres", "gerer_zones"]),
        ("Enquêteur", ["collecter"]),
    ])
    directrice = fabriques.membre(db, objet, "e.directrice", 1)
    chef = fabriques.membre(db, objet, "e.chef", 2, directrice)
    fabriques.membre(db, objet, "e.autre", 2, directrice)
    agent = fabriques.membre(db, objet, "e.agent", 3, chef, code_agent="001")
    for nom in ["e.nouveau", "e.second"]:
        fabriques.compte(db, nom)
    _variables(db, objet, [])
    _zone(db, objet, chef)
    for n in range(2):
        _fiche(db, objet, f"e-agent-{n}", agent, lundi, 9 + n)
    for n in range(3):
        _fiche(db, objet, f"e-libre-{n}", None, lundi, 9 + n, code_agent="050")
    db.commit()
    recalculer(db, objet.id)


def _quotas(db, lundi):
    """Les tests y créent des quotas et des objectifs."""
    objet = _enquete(db, "Enquête Quotas", [
        ("Chef d'équipe", ["gerer_quotas"]),
        ("Enquêteur", ["collecter"]),
    ])
    directrice = fabriques.membre(db, objet, "q.directrice", 1)
    chef = fabriques.membre(db, objet, "q.chef", 2, directrice)
    agent = fabriques.membre(db, objet, "q.agent", 3, chef, code_agent="030")
    _variables(db, objet, [])
    for n in range(3):
        _fiche(db, objet, f"q-{n}", agent, lundi, 9 + n)
    db.commit()
    recalculer(db, objet.id)
    quota = QuotaEnquete(
        enquete_id=objet.id, description="Femmes fictives", createur_id=directrice.id,
        definition={"combinator": "and", "rules": [
            {"field": "SEXE", "operator": "equals", "value": "2"},
        ]},
    )
    db.add(quota)
    db.flush()
    db.add(ObjectifQuota(enquete_id=objet.id, quota_id=quota.id, membre_id=chef.id, cible=2))
    db.commit()


def _reglages(db, lundi):
    """Les tests y changent les réglages."""
    objet = _enquete(db, "Enquête Réglages", [
        ("Chef d'équipe", ["gerer_zones"]),
        ("Enquêteur", ["collecter"]),
    ])
    directrice = fabriques.membre(db, objet, "r.directrice", 1)
    fabriques.membre(db, objet, "r.chef", 2, directrice)
    agent = fabriques.membre(db, objet, "r.agent", 3, directrice, code_agent="040")
    _variables(db, objet, ["SEXE"])
    db.add(VariableEnquete(
        enquete_id=objet.id, nom_source="ETAT", libelle="Résultat de la visite",
        type="texte", ordre=3,
    ))
    for n, (minutes, resultat) in enumerate([(6, "01"), (30, "01"), (30, "02")]):
        _fiche(db, objet, f"r-{n}", agent, lundi, 9 + n, minutes=minutes)
    db.flush()
    for soumission in db.query(Soumission).filter_by(enquete_id=objet.id):
        n = int(soumission.id_source[-1])
        soumission.reponses = {**soumission.reponses, "ETAT": "02" if n == 2 else "01"}
    db.add(Synchro(
        enquete_id=objet.id, origine=OrigineSynchro.planifiee, etat=EtatSynchro.echec,
        fin=datetime.now(timezone.utc), suppressions_refusees=12,
        erreur="La synchro supprimerait 12 soumissions.", illisibles=1,
        fiches_illisibles=[{"id_source": "fiche-cassee", "raison": "Variable AGE illisible."}],
    ))
    db.commit()
    recalculer(db, objet.id)


def remplir(db):
    lundi = _lundi_dernier()
    _terrain(db, lundi)
    _decisions(db, lundi)
    _close(db, lundi)
    _equipe(db, lundi)
    _quotas(db, lundi)
    _reglages(db, lundi)
    _enorme(db, lundi)
    vide = _enquete(db, "Enquête Vide", [("Enquêteur", ["collecter"])])
    fabriques.membre(db, vide, "v.directrice", 1)
    db.commit()
