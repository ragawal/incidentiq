from fastapi import FastAPI

app = FastAPI(
    title="IncidentIQ API",
    description="API foundation for the Multi-Agent Production RCA Platform.",
    version="0.1.0",
)


@app.get("/health", tags=["health"])
async def health() -> dict[str, str]:
    """Basic process health check. Dependency checks will be added later."""
    return {"status": "ok", "service": "incidentiq-api", "milestone": "M1"}
