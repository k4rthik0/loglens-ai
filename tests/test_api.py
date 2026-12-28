from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_analyze_endpoint():
    r = client.post(
        "/api/v1/analyze",
        json={"service": "api", "logs": "2026-12-28T10:00:01Z ERROR deadlock detected id=123456"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["service"] == "api" and body["root_causes"]


def test_validation_error():
    assert client.post("/api/v1/analyze", json={"service": "api"}).status_code == 422
