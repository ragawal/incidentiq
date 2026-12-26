from datetime import datetime, timezone

import pytest

from agents.log_analysis_agent import LogAnalysisAgent
from models.incident import Incident

class FakeLokiClient:
    def __init__(self, response=None, error=None):
        self.response = response or {"result": []}
        self.error = error
        self.query_args = None

    async def query_range(self, **kwargs):
        self.query_args = kwargs

        if self.error:
            raise RuntimeError(self.error)

        return self.response

@pytest.fixture
def incident():
    return Incident(
        incident_id="INC-2001",
        service="incidentiq-api",
        description="Checkout requests are failing",
        start_time=datetime(
            2026, 12, 25, 10, 0, tzinfo=timezone.utc
        ),
        end_time=datetime(
            2026, 12, 25, 10, 15, tzinfo=timezone.utc
        ),
        symptoms=["HTTP 503 errors", "Database pool exhaustion"],
    )

def make_loki_response(logs):
    """
    Build a Loki query_range response.

    Each log item contains a nanosecond timestamp and a JSON string.
    """
    values = []

    for timestamp_ns, log in logs:
        import json
        values.append((str(timestamp_ns), json.dumps(log)))

    return {
        "resultType": "streams",
        "result": [
            {
                "stream": {
                    "job": "incidentiq-api",
                    "service": "incidentiq",
                },
                "values": values,
            }
        ],
    }

@pytest.mark.asyncio
async def test_detects_database_pool_exhaustion(incident):
    timestamp = int(
        datetime(2026, 12, 25, 10, 5, tzinfo=timezone.utc).timestamp()
        * 1_000_000_000
    )

    response = make_loki_response([
        (
            timestamp,
            {
                "level": "ERROR",
                "message": "Database connection pool exhausted",
                "request_id": "req-101",
            },
        ),
        (
            timestamp + 1_000_000_000,
            {
                "level": "ERROR",
                "message": "Database connection pool exhausted",
                "request_id": "req-102",
            },
        ),
    ])

    client = FakeLokiClient(response=response)
    agent = LogAnalysisAgent(loki_client=client)

    result = await agent.analyze(incident)

    assert result.status == "success"
    assert result.agent_name == "log_analysis_agent"
    assert result.incident_id == incident.incident_id

    pool_evidence = next(
        item for item in result.evidence
        if item.category == "database_pool_exhaustion"
    )

    assert pool_evidence.severity == "critical"
    assert pool_evidence.value["occurrences"] == 2
    assert set(pool_evidence.value["request_ids"]) == {
        "req-101",
        "req-102",
    }

@pytest.mark.asyncio
async def test_detects_http_server_errors(incident):
    timestamp = int(incident.end_time.timestamp() * 1_000_000_000)

    response = make_loki_response([
        (
            timestamp,
            {
                "level": "INFO",
                "message": "HTTP request completed",
                "status_code": 503,
                "request_id": "req-201",
            },
        )
    ])

    agent = LogAnalysisAgent(
        loki_client=FakeLokiClient(response=response)
    )

    result = await agent.analyze(incident)

    assert result.status == "success"
    assert any(
        item.category == "http_server_error"
        for item in result.evidence
    )

@pytest.mark.asyncio
async def test_detects_application_exceptions(incident):
    timestamp = int(incident.end_time.timestamp() * 1_000_000_000)

    response = make_loki_response([
        (
            timestamp,
            {
                "level": "ERROR",
                "message": "Checkout database operation failed",
                "exception_type": "PoolTimeout",
                "request_id": "req-301",
            },
        )
    ])

    agent = LogAnalysisAgent(
        loki_client=FakeLokiClient(response=response)
    )

    result = await agent.analyze(incident)

    categories = {item.category for item in result.evidence}

    assert "application_error" in categories
    assert "application_exception" in categories

@pytest.mark.asyncio
async def test_handles_empty_loki_results(incident):
    agent = LogAnalysisAgent(
        loki_client=FakeLokiClient(response={"result": []})
    )

    result = await agent.analyze(incident)

    assert result.status == "success"
    assert result.evidence == []
    assert result.findings == []
    assert "no logs were found" in result.summary

@pytest.mark.asyncio
async def test_handles_loki_connection_failure(incident):
    agent = LogAnalysisAgent(
        loki_client=FakeLokiClient(error="Loki unavailable")
    )

    result = await agent.analyze(incident)

    assert result.status == "failed"
    assert result.evidence == []
    assert len(result.errors) == 1
    assert "Loki unavailable" in result.errors[0]

@pytest.mark.asyncio
async def test_handles_plain_text_logs(incident):
    timestamp = int(incident.end_time.timestamp() * 1_000_000_000)

    response = {
        "result": [
            {
                "stream": {"job": "incidentiq-api"},
                "values": [
                    (
                        str(timestamp),
                        "Database connection pool exhausted",
                    )
                ],
            }
        ]
    }

    agent = LogAnalysisAgent(
        loki_client=FakeLokiClient(response=response)
    )

    result = await agent.analyze(incident)

    assert result.status == "success"
    assert any(
        item.category == "database_pool_exhaustion"
        for item in result.evidence
    )