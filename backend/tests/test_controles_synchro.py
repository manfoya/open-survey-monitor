"""Les contrôles sont relancés par tout ce qui peut changer leur résultat."""

from app.models.controles import Regle
from app.models.donnees import Validite
from app.services.soumissions import reconvertir
from tests.source_fictive import (  # noqa: F401
    enquete_prete, ligne, soumissions, source, synchroniser,
)


def regle_de_duree(db, objet, minutes):
    db.add(Regle(enquete_id=objet.id, type="duree_minimale", active=True,
                 parametres={"minutes": minutes}))
    db.commit()


def test_checks_are_computed_during_the_sync(db, source):
    objet = enquete_prete(db)[0]
    regle_de_duree(db, objet, 60)
    source.lignes = [ligne("longue"), ligne("courte", heure_fin="931")]

    synchroniser(db, objet)

    validites = {i: s.validite for i, s in soumissions(db, objet).items()}
    assert validites == {"longue": Validite.valide, "courte": Validite.invalide}


def test_checks_follow_a_reconversion(db, source):
    objet = enquete_prete(db)[0]
    source.lignes = [ligne("s1", heure_fin="931")]
    synchroniser(db, objet)
    assert soumissions(db, objet)["s1"].validite == Validite.valide
    regle_de_duree(db, objet, 60)

    reconvertir(db, objet)
    db.commit()

    assert soumissions(db, objet)["s1"].validite == Validite.invalide
