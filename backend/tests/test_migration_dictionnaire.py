from sqlalchemy import inspect, text

from tests.test_migration import AVANT_NETTOYAGE, alembic

AVANT = "a1f3c9d27b40"


def test_old_dictionary_is_renamed_and_restored_with_its_data(db, database):
    db.close()
    alembic("downgrade", AVANT_NETTOYAGE)
    try:
        with database.begin() as conn:
            variable = conn.execute(text(
                "INSERT INTO ancien_variables (slug, label, data_type) "
                "VALUES ('q1', 'Question fictive', 'text') RETURNING id"
            )).scalar()
            conn.execute(
                text("INSERT INTO ancien_modalites (variable_id, value, label) VALUES (:v, '1', 'Un')"),
                {"v": variable},
            )

        alembic("downgrade", AVANT)
        assert "ancien_variables" not in inspect(database).get_table_names()
        with database.connect() as conn:
            assert conn.execute(text("SELECT slug FROM variables")).scalar() == "q1"

        alembic("upgrade", AVANT_NETTOYAGE)
        with database.connect() as conn:
            assert conn.execute(text("SELECT label FROM ancien_modalites")).scalar() == "Un"
    finally:
        alembic("upgrade", AVANT_NETTOYAGE)
        with database.begin() as conn:
            conn.execute(text("TRUNCATE ancien_modalites, ancien_variables"))
        alembic("upgrade", "head")
