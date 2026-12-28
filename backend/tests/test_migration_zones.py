from sqlalchemy import inspect, text

from tests.fabriques import compte
from tests.test_migration import AVANT_NETTOYAGE, alembic

AVANT = "e3b9c0d74a18"


def test_old_zones_are_renamed_and_restored_with_their_data(db, database):
    controleur = compte(db, "controleur.fictif").id
    db.close()
    alembic("downgrade", AVANT_NETTOYAGE)
    try:
        with database.begin() as conn:
            zone = conn.execute(text(
                "INSERT INTO ancien_zones (nom_zone, latitude_centrale, longitude_centrale) "
                "VALUES ('Zone fictive', 6.37, 2.42) RETURNING id"
            )).scalar()
            conn.execute(
                text("INSERT INTO ancien_affectations (controleur_id, zone_id) VALUES (:c, :z)"),
                {"c": controleur, "z": zone},
            )

        alembic("downgrade", AVANT)
        assert "ancien_zones" not in inspect(database).get_table_names()
        with database.connect() as conn:
            assert conn.execute(text("SELECT nom_zone FROM zones")).scalar() == "Zone fictive"

        alembic("upgrade", AVANT_NETTOYAGE)
        with database.connect() as conn:
            assert conn.execute(text(
                "SELECT z.nom_zone FROM ancien_affectations a "
                "JOIN ancien_zones z ON z.id = a.zone_id"
            )).scalar() == "Zone fictive"
    finally:
        alembic("upgrade", AVANT_NETTOYAGE)
        with database.begin() as conn:
            conn.execute(text("TRUNCATE ancien_affectations, ancien_zones"))
        alembic("upgrade", "head")
