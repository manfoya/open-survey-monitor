from fastapi.testclient import TestClient

from app.main import app


def test_the_api_description_is_served():
    reponse = TestClient(app).get("/openapi.json")

    assert reponse.status_code == 200
    assert "/api/v1/enquetes/{enquete_id}/soumissions/export.xlsx" in reponse.json()["paths"]
