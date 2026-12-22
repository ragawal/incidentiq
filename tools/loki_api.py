
import os
import httpx


class LokiClient:

    def __init__(self, base_url=None, timeout=15):
        self.base_url = (
            base_url
            or os.getenv(
                "LOKI_URL",
                "http://localhost:3100"
            )
        ).rstrip("/")

        self.timeout = timeout

    async def query_range(
        self,
        logql: str,
        start,
        end,
        limit=100,
        direction="backward",
    ):
        """
        Execute a Loki log range query.
        """

        params = {
            "query": logql,
            "start": str(int(start.timestamp() * 1_000_000_000)),
            "end": str(int(end.timestamp() * 1_000_000_000)),
            "limit": limit,
            "direction": direction,
        }

        async with httpx.AsyncClient(
            timeout=self.timeout
        ) as client:

            response = await client.get(
                f"{self.base_url}/loki/api/v1/query_range",
                params=params,
            )

            response.raise_for_status()

            result = response.json()

            if result.get("status") != "success":
                raise RuntimeError(
                    f"Loki query failed: {result}"
                )

            return result["data"]
