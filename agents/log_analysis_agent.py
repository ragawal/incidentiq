
import json
import re
from collections import defaultdict,Counter
from datetime import datetime, timezone
from uuid import uuid4

from models.incident import Incident
from models.evidence import Evidence, AgentResult
from tools.loki_api import LokiClient

class LogAnalysisAgent:
    """
    Analyzes application logs from Loki for a given incident.
    """

    LOGQL = '{job="incidentiq-api"}'

    def __init__(self, loki_client=None, limit=500):
        self.loki = loki_client or LokiClient()
        self.limit = limit

    @staticmethod
    def _parse_log_line(line):
        """
        Parse a JSON log line.

        If the line is not valid JSON, preserve it as a plain-text
        message rather than discarding the event.
        """
        try:
            parsed = json.loads(line)
            if isinstance(parsed, dict):
                return parsed
        except (json.JSONDecodeError, TypeError):
            pass

        return {
            "message": str(line),
            "level": "INFO",
        }

    @staticmethod
    def _normalize_message(message):
        """
        Normalize messages so recurring errors can be grouped.
        """
        message = str(message).strip()
        message = re.sub(r"\b[0-9a-fA-F-]{36}\b", "<UUID>", message)
        message = re.sub(r"\b\d+\b", "<N>", message)
        return message[:300]

    @staticmethod
    def _extract_timestamp(timestamp_ns):
        """
        Convert Loki's nanosecond timestamp into a UTC datetime.
        """
        return datetime.fromtimestamp(
            int(timestamp_ns) / 1_000_000_000,
            tz=timezone.utc,
        )

    @staticmethod
    def _extract_status_code(log):
        """Extract a valid HTTP status code."""
        value = log.get("status_code", log.get("status"))

        try:
            value = int(value)
        except (TypeError, ValueError):
            return None

        if 100 <= value <= 599:
            return value

        return None

    def _flatten_streams(self, data):
        events = []

        for stream in data.get("result", []):
            labels = stream.get("stream", {})

            for timestamp_ns, line in stream.get("values", []):
                event = self._parse_log_line(line)

                events.append({
                    "timestamp": self._extract_timestamp(timestamp_ns),
                    "labels": labels,
                    "log": event,
                    "raw_line": str(line),
                })

        return events

    @staticmethod
    def _classify_event(event):
        """
        Classify an event using its structured fields and message.
        """
        log = event["log"]

        message = str(
            log.get("message")
            or log.get("msg")
            or log.get("event")
            or event["raw_line"]
        )

        message_lower = message.lower()
        level = str(log.get("level", "INFO")).upper()

        classifications = []

        # Database connection pool exhaustion.
        if (
            "database connection pool exhausted" in message_lower
            or "pool timeout" in message_lower
            or "connection pool exhausted" in message_lower
        ):
            classifications.append(
                ("database_pool_exhaustion", "critical")
            )

        # HTTP server errors.
        status_code = LogAnalysisAgent._extract_status_code(log)

        if status_code is not None and 500 <= status_code <= 599:
            classifications.append(("http_server_error", "warning"))

        # Application errors.
        if level in ("ERROR", "CRITICAL", "FATAL"):
            severity = "critical" if level in ("CRITICAL", "FATAL") else "warning"
            classifications.append(("application_error", severity))

        # Exceptions and stack traces.
        if (
            log.get("exception")
            or log.get("exception_type")
            or "traceback" in message_lower
        ):
            classifications.append(("application_exception", "warning"))

        return message, classifications

    async def analyze(self, incident: Incident) -> AgentResult:
        """
        Query Loki and generate structured log evidence.
        """
        try:
            response = await self.loki.query_range(
                logql=self.LOGQL,
                start=incident.start_time,
                end=incident.end_time,
                limit=self.limit,
                direction="backward",
            )

            events = self._flatten_streams(response)

        except Exception as exc:
            return AgentResult(
                agent_name="log_analysis_agent",
                incident_id=incident.incident_id,
                status="failed",
                summary="Unable to retrieve logs from Loki.",
                errors=[str(exc)],
            )

        if not events:
            return AgentResult(
                agent_name="log_analysis_agent",
                incident_id=incident.incident_id,
                status="success",
                summary="Loki query succeeded, but no logs were found for the incident window.",
            )

        # Aggregate recurring events by classification and normalized message.
        groups = defaultdict(list)
        findings = []
        evidence = []

        for event in events:
            message, classifications = self._classify_event(event)

            log = event["log"]
            request_id = log.get("request_id")
            status_code = self._extract_status_code(log)

            for category, severity in classifications:
                normalized_message = self._normalize_message(message)

                groups[(category, normalized_message)].append({
                    "timestamp": event["timestamp"],
                    "request_id": request_id,
                    "status_code": status_code,
                    "message": message,
                    "severity": severity,
                })

        for (category, normalized_message), occurrences in groups.items():
            count = len(occurrences)

            severity = (
                "critical"
                if any(item["severity"] == "critical" for item in occurrences)
                else "warning"
            )

            request_ids = sorted({
                item["request_id"]
                for item in occurrences
                if item["request_id"]
            })

            status_codes = Counter(
                str(item["status_code"])
                for item in occurrences
                if item["status_code"] is not None
            )

            latest_timestamp = max(
                item["timestamp"] for item in occurrences
            )

            description = (
                f"{category}: {count} occurrence(s). "
                f"Example: {occurrences[0]['message']}"
            )

            evidence.append(
                Evidence(
                    evidence_id=str(uuid4()),
                    source="loki",
                    category=category,
                    description=description,
                    observed_at=latest_timestamp,
                    value={
                        "occurrences": count,
                        "sample_message": occurrences[0]["message"],
                        "request_ids": request_ids,
                        "status_codes": dict(status_codes),
                    },
                    query=self.LOGQL,
                    severity=severity,
                )
            )

            findings.append(
                f"{category}: {count} occurrence(s) detected."
            )

        if findings:
            summary = (
                f"Log analysis completed. "
                f"Detected {len(findings)} recurring error pattern(s) "
                f"across {len(events)} log event(s)."
            )
        else:
            summary = (
                f"Log analysis completed. "
                f"No configured error patterns were detected "
                f"across {len(events)} log event(s)."
            )

        return AgentResult(
            agent_name="log_analysis_agent",
            incident_id=incident.incident_id,
            status="success",
            summary=summary,
            findings=findings,
            evidence=evidence,
        )