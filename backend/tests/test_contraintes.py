"""La base refuse elle-même les incohérences, sans passer par les règles de l'application."""

from datetime import datetime, timezone

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.enquetes import Enquete, Membre, Niveau, TypeSource
from app.models.users import User


@pytest.fixture
def base(db):
    """Deux enquêtes à deux niveaux, chacune avec son responsable."""
    donnees = {}
    for nom in ["a", "b"]:
        enquete = Enquete(nom=f"Enquête fictive {nom}", type_source=TypeSource.cspro)
        db.add(enquete)
        db.flush()
        haut = Niveau(enquete_id=enquete.id, position=1, nom="Haut")
        bas = Niveau(enquete_id=enquete.id, position=2, nom="Bas")
        compte = User(username=f"chef.{nom}", password_hash="x")
        db.add_all([haut, bas, compte])
        db.flush()
        chef = Membre(user_id=compte.id, enquete_id=enquete.id, niveau_id=haut.id)
        db.add(chef)
        db.flush()
        donnees[nom] = {"enquete": enquete, "haut": haut, "bas": bas, "chef": chef}
    donnees["libre"] = User(username="libre.fictif", password_hash="x")
    db.add(donnees["libre"])
    db.commit()
    return donnees


def membre(base, **valeurs):
    a = base["a"]
    champs = {
        "user_id": base["libre"].id, "enquete_id": a["enquete"].id,
        "niveau_id": a["bas"].id, "chef_id": a["chef"].id,
    }
    return Membre(**{**champs, **valeurs})


def refuse(db, objet):
    db.add(objet)
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_valid_member_is_accepted(db, base):
    db.add(membre(base, code_agent="A1"))
    db.commit()


def test_level_of_another_survey_is_refused(db, base):
    refuse(db, membre(base, niveau_id=base["b"]["bas"].id))


def test_manager_of_another_survey_is_refused(db, base):
    refuse(db, membre(base, chef_id=base["b"]["chef"].id))


def test_admin_cannot_be_a_member(db, base):
    admin = User(username="admin.fictif", password_hash="x", est_admin=True)
    db.add(admin)
    db.commit()

    refuse(db, membre(base, user_id=admin.id))


def test_member_cannot_become_admin(db, base):
    base["a"]["chef"].user.est_admin = True
    with pytest.raises(IntegrityError):
        db.commit()


def test_same_person_twice_is_refused(db, base):
    refuse(db, membre(base, user_id=base["a"]["chef"].user_id))


def test_agent_code_is_unique_per_survey_only(db, base):
    db.add(membre(base, code_agent="A1"))
    b = base["b"]
    db.add(Membre(
        user_id=base["libre"].id, enquete_id=b["enquete"].id,
        niveau_id=b["bas"].id, chef_id=b["chef"].id, code_agent="A1",
    ))
    db.commit()

    autre = User(username="autre.fictif", password_hash="x")
    db.add(autre)
    db.commit()
    refuse(db, membre(base, user_id=autre.id, code_agent="A1"))


def test_level_position_is_unique(db, base):
    refuse(db, Niveau(enquete_id=base["a"]["enquete"].id, position=2, nom="Doublon"))


def test_only_one_active_principal(db, base):
    haut = base["a"]["haut"]
    refuse(db, membre(base, niveau_id=haut.id, chef_id=None))

    base["a"]["chef"].retire_le = datetime.now(timezone.utc)
    db.commit()
    db.add(membre(base, niveau_id=haut.id, chef_id=None))
    db.commit()


@pytest.mark.parametrize("niveau, avec_chef", [("haut", True), ("bas", False)])
def test_only_level_one_has_no_manager(db, base, niveau, avec_chef):
    refuse(db, membre(
        base, niveau_id=base["a"][niveau].id,
        chef_id=base["a"]["chef"].id if avec_chef else None,
    ))
