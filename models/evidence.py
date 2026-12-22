
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class Evidence(BaseModel):
    evidence_id: str

    source: Literal["prometheus", "loki"]

    category: str
    description: str

    observed_at: datetime | None = None

    value: Any = None

    query: str | None = None

    severity: Literal[
        "info",
        "warning",
        "critical"
    ] = "info"


class AgentResult(BaseModel):
    agent_name: str

    incident_id: str

    status: Literal[
        "success",
        "partial",
        "failed"
    ]

    summary: str

    findings: list[str] = Field(default_factory=list)

    evidence: list[Evidence] = Field(default_factory=list)

    errors: list[str] = Field(default_factory=list)
