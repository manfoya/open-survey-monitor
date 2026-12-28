"""La route publique de surveillance."""

import socket
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

from app.main import app
from app.services import sante
from app.worker import prendre_verrou

client = TestClient(app)

URL = "/api/v1/sante"


@pytest.fixture
def worker(db):
    verrou = prendre_verrou()
    assert verrou is not None
    yield verrou
    # Fermer vraiment : rendue à la réserve, la connexion garderait le verrou.
    verrou.invalidate()
    verrou.close()


def lire():
    debut = time.monotonic()
    reponse = client.get(URL)
    assert time.monotonic() - debut < 3
    assert reponse.content == b""
    return reponse.status_code


def test_all_is_well(worker):
    assert lire() == 200


def test_without_the_worker(db):
    assert lire() == 503


def test_a_demonstration_has_no_worker(db, monkeypatch):
    monkeypatch.setenv("DEMO", "1")

    assert lire() == 200


def test_a_locked_database_answers_in_time(worker, database):
    with database.connect() as conn, conn.begin() as transaction:
        conn.execute(text("LOCK TABLE users IN ACCESS EXCLUSIVE MODE"))
        assert [lire(), lire()] == [503, 503]
        transaction.rollback()

    # La vérification bloquée est abandonnée par la base : la suivante repart.
    time.sleep(1)
    assert lire() == 200


def test_a_server_that_never_answers(db, monkeypatch):
    """La connexion est acceptée, puis plus rien."""
    with socket.socket() as muet:
        muet.bind(("127.0.0.1", 0))
        muet.listen()
        monkeypatch.setattr(sante, "_moteur", create_engine(
            f"postgresql://postgres@127.0.0.1:{muet.getsockname()[1]}/x_test",
            poolclass=NullPool, connect_args={"connect_timeout": 2},
        ))

        assert lire() == 503
    time.sleep(1)


def test_no_database(db, monkeypatch):
    monkeypatch.setattr(sante, "_moteur", create_engine(
        "postgresql://postgres@127.0.0.1:1/x_test", poolclass=NullPool
    ))

    assert lire() == 503
