from sqlalchemy import inspect, text

from app.models.dictionary import Modalite, Variable
from tests.test_migration import alembic

AVANT = "a1f3c9d27b40"


def test_old_dictionary_is_renamed_and_restored_with_its_data(db, database):
    with database.begin() as conn:
        conn.execute(text("TRUNCATE ancien_variables CASCADE"))
    db.add(Variable(slug="q1", label="Question fictive", modalites=[Modalite(value="1", label="Un")]))
    db.commit()
    db.close()

    try:
        alembic("downgrade", AVANT)
        assert "ancien_variables" not in inspect(database).get_table_names()
        with database.connect() as conn:
            assert conn.execute(text("SELECT slug FROM variables")).scalar() == "q1"
    finally:
        alembic("upgrade", "head")

    assert db.query(Variable).one().modalites[0].label == "Un"
    db.query(Modalite).delete()
    db.query(Variable).delete()
    db.commit()
