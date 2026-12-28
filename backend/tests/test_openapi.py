from fastapi.testclient import TestClient

from app.main import app


def test_the_api_description_is_served():
    reponse = TestClient(app).get("/openapi.json")

    assert reponse.status_code == 200
    chemins = reponse.json()["paths"]
    assert "/api/v1/enquetes/{enquete_id}/soumissions/export.xlsx" in chemins
    # Il ne reste que les routes de la nouvelle application.
    prefixes = ("/api/v1/auth/", "/api/v1/admin/", "/api/v1/enquetes", "/api/v1/sante")
    assert [chemin for chemin in chemins if not chemin.startswith(prefixes)] == ["/"]
