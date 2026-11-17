"""Integration tests for FastAPI REST routes, TwiML telephony webhook, and health endpoints."""

import pytest
from fastapi.testclient import TestClient
from src.server.main import app


@pytest.fixture
def client():
    return TestClient(app)


def test_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["target_ttfa_ms"] == 800


def test_metrics_endpoint(client):
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "voice_agent_sessions_total" in response.text
    assert "voice_agent_ttfa_milliseconds" in response.text


def test_appointments_api(client):
    response = client.get("/api/appointments")
    assert response.status_code == 200
    data = response.json()
    assert "appointments" in data
    assert isinstance(data["appointments"], list)


def test_twilio_inbound_twiml(client):
    response = client.post("/telephony/inbound")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/xml"
    assert "<Stream" in response.text
    assert "/ws/telephony" in response.text


def test_frontend_index_serving(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Voice AI Agent" in response.text

# Server test coverage v2
