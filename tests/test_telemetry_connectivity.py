
import pytest

from tools.prometheus_api import PrometheusClient
from tools.loki_api import LokiClient


@pytest.mark.asyncio
async def test_prometheus_connection():
    client = PrometheusClient()

    result = await client.query("up")

    assert "result" in result


@pytest.mark.asyncio
async def test_loki_connection():
    client = LokiClient()

    result = await client.query_range(
        '{job="incidentiq-api"}',
        start=__import__("datetime").datetime.now(
            __import__("datetime").timezone.utc
        ).replace(hour=0, minute=0, second=0, microsecond=0),
        end=__import__("datetime").datetime.now(
            __import__("datetime").timezone.utc
        ),
    )

    assert "result" in result
