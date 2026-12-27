from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.main import app
from tests.fabriques import ADMIN_URL, admin, entetes
from tests.source_fictive import (  # noqa: F401
    enquete_prete, soumissions, source, ligne, synchroniser,
)

client = TestClient(app)


def test_changing_the_timezone_reconverts_the_submissions(db, source):
    objet = enquete_prete(db)[0]
    source.lignes = [ligne("s1")]
    synchroniser(db, objet)

    reponse = client.patch(
        f"{ADMIN_URL}/{objet.id}", headers=entetes(admin(db)),
        json={"fuseau_horaire": "Africa/Nairobi"},
    )

    assert reponse.status_code == 200
    # 09:30 à Nairobi (UTC+3), et non plus à Porto-Novo (UTC+1).
    debut = soumissions(db, objet)["s1"].debut
    assert debut == datetime(2026, 1, 5, 6, 30, tzinfo=timezone.utc)
