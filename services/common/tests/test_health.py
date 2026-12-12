from django.test import Client


def test_liveness_endpoint_is_public_and_healthy():
    response = Client().get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_endpoint_is_public_and_reports_service_name(monkeypatch):
    monkeypatch.setenv("SERVICE_NAME", "audit-service")

    response = Client().get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "service": "audit-service"}


def test_metadata_does_not_expose_secrets(monkeypatch):
    monkeypatch.setenv("SERVICE_NAME", "users-service")
    monkeypatch.setenv("DJANGO_SECRET_KEY", "private-value")

    response = Client().get("/api/v1/meta")

    assert response.status_code == 200
    assert response.json() == {"service": "users-service", "version": "0.1.0"}
