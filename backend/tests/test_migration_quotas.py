import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.models.quotas_enquetes import ObjectifQuota, QuotaEnquete
from tests.fabriques import compte, enquete, membre
from tests.test_migration import AVANT_NETTOYAGE, alembic

AVANT = "a7c2e9f13b64"


def test_old_quotas_are_renamed_and_restored_with_their_data(db, database):
    agent = compte(db, "agent.ancien").id
    db.close()
    alembic("downgrade", AVANT_NETTOYAGE)
    try:
        with database.begin() as conn:
            quota = conn.execute(text(
                "INSERT INTO ancien_quotas (description, definition) "
                "VALUES ('Ancien quota fictif', '{}') RETURNING id"
            )).scalar()
            conn.execute(
                text(
                    "INSERT INTO ancien_user_quotas "
                    "(user_id, quota_id, effectif_cible, effectif_actuel) VALUES (:u, :q, 5, 0)"
                ),
                {"u": agent, "q": quota},
            )

        alembic("downgrade", AVANT)
        tables = inspect(database).get_table_names()
        assert not {"ancien_quotas", "ancien_user_quotas", "objectifs_quota"} & set(tables)
        with database.connect() as conn:
            assert conn.execute(text("SELECT description FROM quotas")).scalar() == (
                "Ancien quota fictif"
            )

        alembic("upgrade", AVANT_NETTOYAGE)
        with database.connect() as conn:
            assert conn.execute(text("SELECT effectif_cible FROM ancien_user_quotas")).scalar() == 5
    finally:
        alembic("upgrade", AVANT_NETTOYAGE)
        with database.begin() as conn:
            conn.execute(text("TRUNCATE ancien_user_quotas, ancien_quotas"))
        alembic("upgrade", "head")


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
