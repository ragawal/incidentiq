'''
Represnet an incident that agent will investigate-
incident = Incident(
    incident_id="INC-1001",
    description="Checkout API experiencing HTTP 503 errors",
    start_time=datetime(2026, 12, 20, 19, 0, tzinfo=timezone.utc),
    end_time=datetime(2026, 12, 20, 19, 15, tzinfo=timezone.utc),
    symptoms=[
        "Elevated HTTP 503 responses",
        "Database connection pool exhaustion"
    ]
)

'''
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class IncidentBase(BaseModel):
    service: str = Field(default="incidentiq-api", min_length=1, max_length=100)
    description: str = Field(min_length=1)
    start_time: datetime
    end_time: datetime
    symptoms: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_time_window(self):
        if (
            self.start_time.tzinfo is None
            or self.start_time.utcoffset() is None
            or self.end_time.tzinfo is None
            or self.end_time.utcoffset() is None
        ):
            raise ValueError("Incident timestamps must include a timezone")

        if self.start_time >= self.end_time:
            raise ValueError("end_time must be after start_time")

        return self


class IncidentCreate(IncidentBase):
    pass


class Incident(IncidentBase):
    incident_id: str


class IncidentResponse(IncidentBase):
    incident_id: UUID
    status: Literal["OPEN", "INVESTIGATING", "RESOLVED"]
    created_at: datetime
    updated_at: datetime