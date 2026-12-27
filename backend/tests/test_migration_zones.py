from sqlalchemy import inspect, text

from app.models.users import RoleEnum
from app.models.zones import Affectation, Zone
from tests.fabriques import compte
from tests.test_migration import alembic

AVANT = "e3b9c0d74a18"


def test_old_zones_are_renamed_and_restored_with_their_data(db, database):
    controleur = compte(db, "controleur.fictif", role=RoleEnum.controleur)
    zone = Zone(nom_zone="Zone fictive", latitude_centrale=6.37, longitude_centrale=2.42)
    db.add(Affectation(controleur_id=controleur.id, zone=zone))
    db.commit()
    db.close()

    try:
        alembic("downgrade", AVANT)
        assert "ancien_zones" not in inspect(database).get_table_names()
        with database.connect() as conn:
            assert conn.execute(text("SELECT nom_zone FROM zones")).scalar() == "Zone fictive"
    finally:
        alembic("upgrade", "head")

    assert db.query(Affectation).one().zone.nom_zone == "Zone fictive"
    db.query(Affectation).delete()
    db.query(Zone).delete()
    db.commit()
