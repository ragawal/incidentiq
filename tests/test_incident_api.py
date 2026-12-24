
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from api.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


def create_incident_payload():
    now = datetime.now(timezone.utc)

    return {
        "service": "incidentiq-api",
        "description": "Database connection pool exhaustion",
        "start_time": (now - timedelta(minutes=15)).isoformat(),
        "end_time": now.isoformat(),
        "symptoms": [
            "HTTP 503 errors",
            "High checkout latency",
        ],
    }


def test_create_incident(client):
    response = client.post(
        "/incidents",
        json=create_incident_payload(),
    )

    assert response.status_code == 201

    data = response.json()

    assert data["incident_id"]
    assert data["service"] == "incidentiq-api"
    assert data["status"] == "OPEN"
    assert len(data["symptoms"]) == 2


def test_list_incidents(client):
    create_response = client.post(
        "/incidents",
        json=create_incident_payload(),
    )
    assert create_response.status_code == 201

    response = client.get("/incidents")

    assert response.status_code == 200
    assert isinstance(response.json(), list)
    assert len(response.json()) >= 1


def test_get_incident(client):
    create_response = client.post(
        "/incidents",
        json=create_incident_payload(),
    )

    incident_id = create_response.json()["incident_id"]

    response = client.get(f"/incidents/{incident_id}")

    assert response.status_code == 200
    assert response.json()["incident_id"] == incident_id


def test_get_nonexistent_incident(client):
    response = client.get(
        "/incidents/00000000-0000-0000-0000-000000000001"
    )

    assert response.status_code == 404


def test_reject_invalid_incident_time_window(client):
    now = datetime.now(timezone.utc)

    payload = {
        "service": "incidentiq-api",
        "description": "Invalid incident time window",
        "start_time": now.isoformat(),
        "end_time": (now - timedelta(minutes=5)).isoformat(),
        "symptoms": [],
    }

    response = client.post("/incidents", json=payload)

    assert response.status_code == 422
