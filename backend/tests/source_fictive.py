"""Source en mémoire, réservée aux tests."""

import pytest

from app.connecteurs import REGISTRE, Connecteur, ErreurSource, SoumissionSource, VariableSource
from app.core.secret_source import chiffrer

SECRET = {"username": "lecteur.fictif", "password": "secret-fictif-de-la-source"}
ADRESSE = "https://source.exemple"


class SourceFictive(Connecteur):
    # Contenu de la source, remis à zéro par la fixture `source`.
    variables: list = []
    lignes: list = []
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
            yield [SoumissionSource(i, dict(r)) for i, r in lignes[debut:debut + self.taille_lot]]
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
