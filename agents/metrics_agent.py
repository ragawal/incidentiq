
from uuid import uuid4

from agents import __init__ as agents_init
from models.incident import Incident
from models.evidence import Evidence, AgentResult
from tools.prometheus_api import PrometheusClient


class MetricsAgent:
    """
    Collects and evaluates Prometheus metrics for an incident.
    """

    QUERIES = {
        "checkout_error_rate": """
            sum(rate(http_requests_total{
                endpoint="/checkout",
                status=~"5.."
            }[5m]))
            /
            clamp_min(sum(rate(http_requests_total{
                endpoint="/checkout"
            }[5m])), 1)
        """,
        "checkout_p95_latency": """
            histogram_quantile(
                0.95,
                sum by (le) (
                    rate(http_request_duration_seconds_bucket{
                        endpoint="/checkout"
                    }[5m])
                )
            )
        """,
        "db_pool_size": "db_pool_size",
        "db_pool_available": "db_pool_available",
        "db_pool_waiting": "db_pool_waiting",
        "db_pool_timeout_rate": "rate(db_pool_timeouts_total[5m])",
    }

    def __init__(
        self,
        prometheus_client=None,
        error_rate_warning=0.05,
        error_rate_critical=0.10,
        latency_warning=1.0,
        latency_critical=2.0,
        pool_available_warning_ratio=0.20,
    ):
        self.prometheus = prometheus_client or PrometheusClient()

        self.error_rate_warning = error_rate_warning
        self.error_rate_critical = error_rate_critical
        self.latency_warning = latency_warning
        self.latency_critical = latency_critical
        self.pool_available_warning_ratio = pool_available_warning_ratio

    @staticmethod
    def _extract_value(data):
        """
        Extract the numeric value from a Prometheus instant-vector response.

        Returns None when Prometheus returns no matching time series.
        """
        if data.get("resultType") != "vector":
            return None

        results = data.get("result", [])

        if not results:
            return None

        return float(results[0]["value"][1])

    async def _collect_metrics(self, incident):
        """
        Execute all Prometheus queries independently.

        A failure in one query should not prevent the remaining
        queries from running.
        """
        import asyncio

        async def execute_query(name, promql):
            try:
                response = await self.prometheus.query(
                    promql,
                    timestamp=incident.end_time.timestamp(),
                )
                return name, self._extract_value(response), None
            except Exception as exc:
                return name, None, str(exc)

        results = await asyncio.gather(
            *[
                execute_query(name, query)
                for name, query in self.QUERIES.items()
            ]
        )

        metrics = {}
        errors = {}

        for name, value, error in results:
            if error:
                errors[name] = error
            elif value is not None:
                metrics[name] = value

        return metrics, errors

    def _evaluate_metrics(self, metrics):
        """
        Evaluate collected metrics and generate findings.
        """
        findings = []
        severities = {}

        def add_finding(name, message, severity):
            findings.append(message)
            severities[name] = severity

        error_rate = metrics.get("checkout_error_rate")

        if error_rate is not None:
            if error_rate >= self.error_rate_critical:
                add_finding(
                    "checkout_error_rate",
                    f"Critical checkout error rate: {error_rate:.2%}.",
                    "critical",
                )
            elif error_rate >= self.error_rate_warning:
                add_finding(
                    "checkout_error_rate",
                    f"Elevated checkout error rate: {error_rate:.2%}.",
                    "warning",
                )

        latency = metrics.get("checkout_p95_latency")

        if latency is not None:
            if latency >= self.latency_critical:
                add_finding(
                    "checkout_p95_latency",
                    f"Critical checkout p95 latency: {latency:.2f}s.",
                    "critical",
                )
            elif latency >= self.latency_warning:
                add_finding(
                    "checkout_p95_latency",
                    f"Elevated checkout p95 latency: {latency:.2f}s.",
                    "warning",
                )

        pool_size = metrics.get("db_pool_size")
        pool_available = metrics.get("db_pool_available")
        pool_waiting = metrics.get("db_pool_waiting")

        if (
            pool_size is not None
            and pool_available is not None
            and pool_size > 0
        ):
            available_ratio = pool_available / pool_size

            if (
                available_ratio <= self.pool_available_warning_ratio
                and pool_waiting is not None
                and pool_waiting > 0
            ):
                add_finding(
                    "db_pool",
                    (
                        "Database connection pool pressure detected: "
                        f"{pool_available:.0f}/{pool_size:.0f} connections "
                        f"available and {pool_waiting:.0f} requests waiting."
                    ),
                    "critical",
                )
            elif available_ratio <= self.pool_available_warning_ratio:
                add_finding(
                    "db_pool",
                    (
                        "Low database connection availability: "
                        f"{pool_available:.0f}/{pool_size:.0f} connections available."
                    ),
                    "warning",
                )

        timeout_rate = metrics.get("db_pool_timeout_rate")

        if timeout_rate is not None and timeout_rate > 0:
            severity = "critical" if timeout_rate >= 0.1 else "warning"

            add_finding(
                "db_pool_timeout_rate",
                f"Database connection pool timeouts detected: {timeout_rate:.3f}/s.",
                severity,
            )

        return findings, severities

    async def analyze(self, incident: Incident) -> AgentResult:
        """
        Analyze Prometheus telemetry for the supplied incident.
        """
        metrics, query_errors = await self._collect_metrics(incident)

        findings, severities = self._evaluate_metrics(metrics)

        evidence = []

        for metric_name, value in metrics.items():
            severity = severities.get(metric_name, "info")

            evidence.append(
                Evidence(
                    evidence_id=str(uuid4()),
                    source="prometheus",
                    category=metric_name,
                    description=f"Prometheus reported {metric_name} = {value}.",
                    observed_at=incident.end_time,
                    value=value,
                    query=self.QUERIES[metric_name].strip(),
                    severity=severity,
                )
            )

        if not metrics:
            summary = "No Prometheus metric data was available for this incident."
        elif findings:
            summary = (
                f"Metrics analysis completed. "
                f"Detected {len(findings)} potential issue(s)."
            )
        else:
            summary = (
                "Metrics analysis completed. "
                "No configured metric thresholds were breached."
            )

        if query_errors:
            summary += f" {len(query_errors)} metric query(s) failed."

        if len(query_errors) == len(self.QUERIES):
            status = "failed"
        elif query_errors:
            status = "partial"
        else:
            status = "success"

        return AgentResult(
            agent_name="metrics_agent",
            incident_id=incident.incident_id,
            status=status,
            summary=summary,
            findings=findings,
            evidence=evidence,
            errors=[
                f"{metric_name}: {error}"
                for metric_name, error in query_errors.items()
            ],
        )
