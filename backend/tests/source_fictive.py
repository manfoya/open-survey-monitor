"""Source en mémoire, réservée aux tests."""

import pytest

from app.connecteurs import REGISTRE, Connecteur, ErreurSource, SoumissionSource, VariableSource
from app.core.secret_source import chiffrer
from app.models.donnees import Soumission, Synchro
from app.models.enquetes import StatutEnquete
from app.services.synchro import executer
from tests import fabriques

SECRET = {"username": "lecteur.fictif", "password": "secret-fictif-de-la-source"}
ADRESSE = "https://source.exemple"


class SourceFictive(Connecteur):
    # Contenu de la source, remis à zéro par la fixture `source`.
    variables: list = []
    lignes: list = []
    # Identifiants que la source dit partiels.
    partielles: frozenset = frozenset()
    # {identifiant: raison} de ce que la source ne sait pas lire.
    illisibles: dict = {}
    taille_lot = 1000
    panne_apres = None
    erreur = None
    pendant_la_lecture = None

    def tester_connexion(self):
        self._echouer()
        return True

    def lister_variables(self):
        self._echouer()
        return list(type(self).variables)

    def lire_soumissions(self):
        self._echouer()
        lignes = list(type(self).lignes)
        for debut in range(0, len(lignes), self.taille_lot):
            if self.panne_apres is not None and debut >= self.panne_apres:
                raise ErreurSource("Connexion coupée pendant la lecture.")
            yield [
                SoumissionSource(i, dict(r), i in self.partielles, self.illisibles.get(i, ""))
                for i, r in lignes[debut:debut + self.taille_lot]
            ]
            if type(self).pendant_la_lecture:
                type(self).pendant_la_lecture()

    def _echouer(self):
        if type(self).erreur:
            raise type(self).erreur


@pytest.fixture
def source(monkeypatch):
    classe = type("SourceDeTest", (SourceFictive,), {
        "variables": [VariableSource(nom, nom.title()) for nom in NOMS],
        "lignes": [],
    })
    monkeypatch.setitem(REGISTRE, "cspro", classe)
    return classe


NOMS = ["agent", "jour", "heure_debut", "heure_fin", "lat", "lon", "etat", "q1"]


def regler(db, enquete):
    enquete.config_source = {"adresse": ADRESSE}
    enquete.secret_source = chiffrer(SECRET)
    db.commit()
    return enquete


FONCTIONS = {
    "agent": "agent", "jour": "date", "heure_debut": "debut", "heure_fin": "fin",
    "lat": "latitude", "lon": "longitude", "etat": "statut",
}
STATUTS = {"complet": ["1"], "partiel": ["2"], "refus": ["3"]}


def ligne(identifiant, agent="A1", **reponses):
    """Une ligne de la source, valide sauf indication contraire."""
    valeurs = {
        "agent": agent, "jour": "2026-01-05", "heure_debut": "930", "heure_fin": "1430",
        "lat": "6.37", "lon": "2.42", "etat": "1", "q1": "oui",
    }
    return identifiant, {**valeurs, **reponses}


def enquete_prete(db, nom="Enquête fictive"):
    """Enquête active, réglée, avec un responsable et un agent de code A1."""
    objet = fabriques.enquete(db, statut=StatutEnquete.active, nom=nom)
    regler(db, objet)
    chef = fabriques.membre(db, objet, f"chef.{objet.id}", 1)
    agent = fabriques.membre(
        db, objet, f"agent.{objet.id}", 2, chef, droits=["collecter"], code_agent="A1"
    )
    for nom_source in NOMS:
        fonction = FONCTIONS.get(nom_source)
        fabriques.variable(
            db, objet, nom_source, fonction,
            valeurs_statut=STATUTS if fonction == "statut" else None,
        )
    return objet, chef, agent


def synchroniser(db, objet):
    synchro = Synchro(enquete_id=objet.id, origine="manuelle", etat="en_cours")
    db.add(synchro)
    db.commit()
    executer(db, synchro.id)
    db.expire_all()
    return db.get(Synchro, synchro.id)


def soumissions(db, objet):
    db.expire_all()
    lignes = db.query(Soumission).filter_by(enquete_id=objet.id).all()
    return {s.id_source: s for s in lignes}
