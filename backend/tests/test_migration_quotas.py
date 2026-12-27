import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.models.quotas import Quota, UserQuota
from app.models.quotas_enquetes import ObjectifQuota, QuotaEnquete
from tests.fabriques import compte, enquete, membre
from tests.test_migration import alembic

AVANT = "a7c2e9f13b64"


def test_old_quotas_are_renamed_and_restored_with_their_data(db, database):
    agent = compte(db, "agent.ancien")
    quota = Quota(description="Ancien quota fictif", definition={})
    db.add(UserQuota(user_id=agent.id, quota=quota, effectif_cible=5))
    db.commit()
    db.close()

    try:
        alembic("downgrade", AVANT)
        tables = inspect(database).get_table_names()
        assert not {"ancien_quotas", "ancien_user_quotas", "objectifs_quota"} & set(tables)
        with database.connect() as conn:
            assert conn.execute(text("SELECT description FROM quotas")).scalar() == (
                "Ancien quota fictif"
            )
    finally:
        alembic("upgrade", "head")

    assert db.query(UserQuota).one().quota.description == "Ancien quota fictif"
    db.query(UserQuota).delete()
    db.query(Quota).delete()
    db.commit()


def test_an_objective_stays_inside_its_survey(db):
    objet, autre = enquete(db), enquete(db, nom="Autre enquête fictive")
    etranger = membre(db, autre, "etranger.fictif", 1)
    quota = QuotaEnquete(enquete_id=objet.id, description="Fictif", definition={})
    db.add(quota)
    db.commit()

    db.add(ObjectifQuota(enquete_id=objet.id, quota_id=quota.id, membre_id=etranger.id, cible=1))

    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()
