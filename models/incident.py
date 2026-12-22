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
from datetime import datetime, timezone
from pydantic import BaseModel, Field, model_validator


class Incident(BaseModel):
    incident_id: str
    service: str = "incidentiq-api"

    description: str

    start_time: datetime
    end_time: datetime

    symptoms: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_time_window(self):
        if self.start_time >= self.end_time:
            raise ValueError(
                "Incident end_time must be after start_time"
            )

        if self.start_time.tzinfo is None or self.end_time.tzinfo is None:
            raise ValueError("Incident timestamps must include a timezone")

        return self
