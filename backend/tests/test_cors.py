import os
import subprocess
import sys

import pytest

from tests.conftest import BACKEND_DIR

# Requête préliminaire du navigateur, envoyée depuis l'origine passée en argument.
PREFLIGHT = """
import sys
import dotenv; dotenv.load_dotenv = lambda *a, **k: False
from fastapi.testclient import TestClient
from app.main import app

response = TestClient(app).options(
    "/api/v1/auth/login",
    headers={"Origin": sys.argv[1], "Access-Control-Request-Method": "POST"},
)
print(response.headers.get("access-control-allow-origin", ""))
"""


def allowed_origin(cors_origins, origin):
    env = dict(os.environ)
    env.pop("CORS_ORIGINS", None)
    if cors_origins is not None:
        env["CORS_ORIGINS"] = cors_origins
    result = subprocess.run(
        [sys.executable, "-c", PREFLIGHT, origin],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


@pytest.mark.parametrize("cors_origins", [None, ""])
def test_only_localhost_is_allowed_by_default(cors_origins):
    assert allowed_origin(cors_origins, "http://localhost:3000") == "http://localhost:3000"
    assert allowed_origin(cors_origins, "https://inconnu.example") == ""


def test_origins_are_read_from_the_environment():
    cors_origins = "https://suivi.example/, https://autre.example"

    for origin in ["https://suivi.example", "https://autre.example"]:
        assert allowed_origin(cors_origins, origin) == origin
    assert allowed_origin(cors_origins, "http://localhost:3000") == ""
