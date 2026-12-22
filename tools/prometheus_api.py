'''
Utility script  supporting two types of Prometheus queries:
- query() retrieves an instant metric value.
- query_range() retrieves metric values across a time window.
'''

import os
import httpx


class PrometheusClient:

    def __init__(self, base_url=None, timeout=10):
        self.base_url = (
            base_url
            or os.getenv(
                "PROMETHEUS_URL",
                "http://localhost:9090"
            )
        ).rstrip("/")

        self.timeout = timeout

    async def query(self, promql: str, timestamp=None):
        """
        Execute an instant PromQL query.
        """

        params = {"query": promql}

        if timestamp is not None:
            params["time"] = timestamp

        async with httpx.AsyncClient(
            timeout=self.timeout
        ) as client:

            response = await client.get(
                f"{self.base_url}/api/v1/query",
                params=params,
            )

            response.raise_for_status()

            result = response.json()

            if result.get("status") != "success":
                raise RuntimeError(
                    f"Prometheus query failed: {result}"
                )

            return result["data"]

    async def query_range(
        self,
        promql: str,
        start,
        end,
        step="15s",
    ):
        """
        Execute a range PromQL query.
        """

        params = {
            "query": promql,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "step": step,
        }

        async with httpx.AsyncClient(
            timeout=self.timeout
        ) as client:

            response = await client.get(
                f"{self.base_url}/api/v1/query_range",
                params=params,
            )

            response.raise_for_status()

            result = response.json()

            if result.get("status") != "success":
                raise RuntimeError(
                    f"Prometheus range query failed: {result}"
                )

            return result["data"]
