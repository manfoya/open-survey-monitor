import os
import subprocess
import sys

import pytest

from tests.conftest import BACKEND_DIR, TEST_SECRET_KEY

# load_dotenv est neutralisé pour qu'un .env local ne fournisse pas la clé.
IMPORT_APP = "import dotenv; dotenv.load_dotenv = lambda *a, **k: False; import app.main"


def import_app(secret_key):
    env = dict(os.environ)
    env.pop("SECRET_KEY", None)
    if secret_key is not None:
        env["SECRET_KEY"] = secret_key
    return subprocess.run(
        [sys.executable, "-c", IMPORT_APP],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize("secret_key", [None, "", "   "])
def test_backend_refuses_to_start_without_secret_key(secret_key):
    result = import_app(secret_key)

    assert result.returncode != 0
    assert "SECRET_KEY est obligatoire" in result.stderr


@pytest.mark.parametrize("secret_key", ["x" * 31, "  " + "x" * 31 + "  "])
def test_backend_refuses_a_short_secret_key(secret_key):
    result = import_app(secret_key)

    assert result.returncode != 0
    assert "au moins 32 caractères" in result.stderr


@pytest.mark.parametrize("secret_key", ["x" * 32, TEST_SECRET_KEY])
def test_backend_starts_with_a_long_enough_secret_key(secret_key):
    result = import_app(secret_key)

    assert result.returncode == 0, result.stderr
