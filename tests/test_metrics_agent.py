from datetime import datetime, timezone

import pytest

from agents.metrics_agent import MetricsAgent
from models.incident import Incident


class FakePrometheusClient:
    def __init__(self, responses=None, failures=None):
        self.responses = responses or {}
        self.failures = failures or {}
        self.queries_received = []

    async def query(self, promql, timestamp=None):
        self.queries_received.append((promql, timestamp))

        # Identify which metric query was submitted.
        metric_name = next(
            (
                name
                for name, query in MetricsAgent.QUERIES.items()
                if query.strip() == promql.strip()
            ),
            None,
        )

        if metric_name in self.failures:
            raise RuntimeError(self.failures[metric_name])

        value = self.responses.get(metric_name)

        if value is None:
            return {"resultType": "vector", "result": []}

        return {
            "resultType": "vector",
            "result": [
                {
                    "metric": {},
                    "value": [1734890000, str(value)],
                }
            ],
        }


@pytest.fixture
def incident():
    return Incident(
        incident_id="INC-1001",
        service="incidentiq-api",
        description="Checkout requests are failing and experiencing high latency.",
        start_time=datetime(2026, 12, 22, 10, 0, tzinfo=timezone.utc),
        end_time=datetime(2026, 12, 22, 10, 15, tzinfo=timezone.utc),
        symptoms=["HTTP 503 errors", "High checkout latency"],
    )


@pytest.mark.asyncio
async def test_metrics_agent_detects_database_pool_exhaustion(incident):
    client = FakePrometheusClient(
        responses={
            "checkout_error_rate": 0.15,
            "checkout_p95_latency": 2.8,
            "db_pool_size": 5,
            "db_pool_available": 0,
            "db_pool_waiting": 4,
            "db_pool_timeout_rate": 0.2,
        }
    )

    agent = MetricsAgent(prometheus_client=client)

    result = await agent.analyze(incident)

    assert result.status == "success"
    assert result.agent_name == "metrics_agent"
    assert result.incident_id == incident.incident_id
    assert len(result.evidence) == 6

    assert any("checkout error rate" in f for f in result.findings)
    assert any("p95 latency" in f for f in result.findings)
    assert any("connection pool pressure" in f for f in result.findings)
    assert any("timeouts detected" in f for f in result.findings)

    pool_evidence = next(
        item for item in result.evidence
        if item.category == "db_pool_waiting"
    )
    assert pool_evidence.value == 4
    assert pool_evidence.source == "prometheus"


@pytest.mark.asyncio
async def test_metrics_agent_reports_healthy_metrics(incident):
    client = FakePrometheusClient(
        responses={
            "checkout_error_rate": 0.01,
            "checkout_p95_latency": 0.2,
            "db_pool_size": 5,
            "db_pool_available": 4,
            "db_pool_waiting": 0,
            "db_pool_timeout_rate": 0,
        }
    )

    agent = MetricsAgent(prometheus_client=client)

    result = await agent.analyze(incident)

    assert result.status == "success"
    assert result.findings == []
    assert len(result.evidence) == 6
    assert "No configured metric thresholds were breached" in result.summary


@pytest.mark.asyncio
async def test_metrics_agent_handles_partial_prometheus_failure(incident):
    client = FakePrometheusClient(
        responses={
            "checkout_error_rate": 0.12,
            "db_pool_size": 5,
            "db_pool_available": 1,
        },
        failures={
            "checkout_p95_latency": "Prometheus timeout",
        },
    )

    agent = MetricsAgent(prometheus_client=client)

    result = await agent.analyze(incident)

    assert result.status == "partial"
    assert len(result.errors) == 1
    assert "checkout_p95_latency" in result.errors[0]
    assert any("checkout error rate" in f for f in result.findings)


@pytest.mark.asyncio
async def test_metrics_agent_handles_empty_prometheus_results(incident):
    client = FakePrometheusClient()

    agent = MetricsAgent(prometheus_client=client)

    result = await agent.analyze(incident)

    assert result.status == "success"
    assert result.evidence == []
    assert result.findings == []
    assert "No Prometheus metric data" in result.summary


@pytest.mark.asyncio
async def test_metrics_agent_fails_when_all_queries_fail(incident):
    failures = {
        name: "Prometheus unavailable"
        for name in MetricsAgent.QUERIES
    }

    client = FakePrometheusClient(failures=failures)
    agent = MetricsAgent(prometheus_client=client)

    result = await agent.analyze(incident)

    assert result.status == "failed"
    assert len(result.errors) == len(MetricsAgent.QUERIES)
    assert result.evidence == []
