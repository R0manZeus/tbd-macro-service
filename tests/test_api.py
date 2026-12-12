from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_health_live():
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json()["service"] == "macro"

def test_calculate_accepts_supported_currency():
    response = client.post("/api/v1/macro/calculate", json={"currency": "cad", "cpi": 2.8, "gdp_growth": 1.9, "unemployment": 6.1, "cad_cpi_trim": 2.7, "cad_cpi_median": 2.6, "cad_cpi_common": 2.5})
    assert response.status_code == 200
    assert response.json()["currency"] == "CAD"
    assert "overall_macro_score" in response.json()["scores"]

def test_calculate_rejects_unknown_currency():
    response = client.post("/api/v1/macro/calculate", json={"currency": "XXX"})
    assert response.status_code == 422
