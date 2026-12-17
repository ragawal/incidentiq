# IncidentIQ architecture notes

## M1 boundaries

M1 establishes a repeatable local development environment:

- PostgreSQL for future incident and investigation persistence.
- Prometheus for metrics collection.
- Loki as the log backend.
- Grafana as the observability UI.
- FastAPI health endpoint as the API starting point.

No LLM calls, agent autonomy, production integrations, or automated remediation are included in M1.

## Planned investigation contract

Agents will exchange structured findings rather than free-form chat. A finding should eventually include:

- `source`: system/tool that produced the evidence
- `observed_at`: timestamp or time window
- `summary`: concise interpretation
- `evidence`: query result references or bounded excerpts
- `confidence`: calibrated score, where meaningful
- `limitations`: missing data or uncertainty

The RCA stage must distinguish observed facts from inferred hypotheses.
