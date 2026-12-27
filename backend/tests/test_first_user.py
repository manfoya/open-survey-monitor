import subprocess
import sys

import pytest

from app.core.security import verify_password
from app.models.users import User
from scripts.initial_data import init_db
from tests.conftest import BACKEND_DIR


def test_first_user_is_created_from_environment(db, first_user_env):
    init_db(db)

    user = db.query(User).one()
    assert user.username == first_user_env["username"]
    assert user.est_admin
    assert user.est_actif
    assert user.role is None
    assert user.password_hash != first_user_env["password"]
    assert verify_password(first_user_env["password"], user.password_hash)


def test_no_second_admin_once_one_exists(db, first_user_env, monkeypatch):
    init_db(db)

    monkeypatch.setenv("FIRST_USER_USERNAME", "autre.compte.fictif")
    init_db(db)

    assert db.query(User).one().username == first_user_env["username"]


def test_variables_are_not_needed_once_an_admin_exists(db, first_user_env, monkeypatch):
    init_db(db)
    monkeypatch.delenv("FIRST_USER_USERNAME")
    monkeypatch.delenv("FIRST_USER_PASSWORD")

    init_db(db)

    assert db.query(User).count() == 1


def test_admin_is_created_when_only_other_accounts_exist(db, first_user_env):
    db.add(User(username="personne.fictive", password_hash="x"))
    db.commit()

    init_db(db)

    assert db.query(User).filter(User.est_admin).one().username == first_user_env["username"]


def test_username_already_taken_by_a_non_admin_is_refused(db, first_user_env):
    db.add(User(username=first_user_env["username"], password_hash="x"))
    db.commit()

    with pytest.raises(SystemExit, match="déjà pris"):
        init_db(db)

    assert not db.query(User).one().est_admin


@pytest.mark.parametrize("variable", ["FIRST_USER_USERNAME", "FIRST_USER_PASSWORD"])
@pytest.mark.parametrize("value", [None, "", "   "])
def test_startup_is_refused_without_credentials(db, first_user_env, monkeypatch, variable, value):
    if value is None:
        monkeypatch.delenv(variable)
    else:
        monkeypatch.setenv(variable, value)

    with pytest.raises(SystemExit, match="FIRST_USER_USERNAME et FIRST_USER_PASSWORD"):
        init_db(db)

    assert db.query(User).count() == 0


def test_seed_script_fails_so_that_the_container_stops(db, monkeypatch):
    # Variables vides plutôt qu'absentes : un .env local ne peut pas les remplir.
    monkeypatch.setenv("FIRST_USER_USERNAME", "")
    monkeypatch.setenv("FIRST_USER_PASSWORD", "")

    result = subprocess.run(
        [sys.executable, "-m", "scripts.initial_data"],
        cwd=BACKEND_DIR,
        capture_output=True,
        text=True,
    )

    assert result.returncode != 0
    assert "FIRST_USER_PASSWORD" in result.stderr
