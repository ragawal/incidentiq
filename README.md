# IncidentIQ

**Multi-Agent Production Root Cause Analysis (RCA) Platform**

IncidentIQ is an evolving SRE/observability project that uses specialized AI agents to investigate production incidents, correlate metrics and logs, rank root-cause hypotheses, and recommend evidence-backed remediation.

> Current status: **Milestone 1 – repository foundation and local infrastructure scaffold**.

## Architecture (M1)

```text
Developer / Operator
       |
       v
IncidentIQ API (FastAPI health scaffold)
       |
       +--------------------+
       |                    |
       v                    v
  PostgreSQL           Observability
  incident store       Prometheus -> Grafana
                       Loki       -> Grafana
```

The application simulator, telemetry-producing workload, and AI agents arrive in later milestones. M1 intentionally establishes the local infrastructure first.

## Prerequisites

- Git
- Docker Desktop or Docker Engine with the Compose plugin
- Python 3.12+ (for local API development)
- An OpenAI API key is **not** required for M1

## Quick start

1. Clone the repository:

   ```bash
   git clone <your-repository-url>
   cd incidentiq
   ```

2. Create your local environment file:

   ```bash
   cp .env.example .env
   ```

   On PowerShell:

   ```powershell
   Copy-Item .env.example .env
   ```

3. Start the infrastructure:

   ```bash
   docker compose up -d
   ```

4. Check service status:

   ```bash
   docker compose ps
   ```

5. Open the local services:

   | Service | URL | Credentials |
   |---|---|---|
   | Grafana | http://localhost:3000 | Values in `.env` |
   | Prometheus | http://localhost:9090 | None |
   | Loki | http://localhost:3100/ready | None |
   | PostgreSQL | localhost:5432 | Values in `.env` |
   | IncidentIQ API | http://localhost:8000/health | None |

6. Start the API locally (optional in M1):

   ```bash
   python -m venv .venv
   # macOS/Linux
   source .venv/bin/activate
   # Windows PowerShell
   .venv\Scripts\Activate.ps1

   pip install -r requirements.txt
   uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
   ```

   Then visit http://localhost:8000/health and http://localhost:8000/docs.

## Stop and reset

Stop containers but preserve database data:

```bash
docker compose down
```

Remove containers and the local database volume (destructive):

```bash
docker compose down -v
```

## Repository layout

```text
incidentiq/
├── api/                    # FastAPI entry point
├── agents/                 # Agent implementations (later milestone)
├── orchestration/          # LangGraph workflow (later milestone)
├── tools/                  # Prometheus, Loki and operational tools
├── models/                 # Typed incident/evidence models
├── simulator/              # Fault-injectable demo services (M2)
├── observability/
│   ├── prometheus/         # Prometheus scrape configuration
│   ├── loki/               # Loki configuration
│   └── grafana/            # Grafana provisioning
├── reports/                # Generated incident reports
├── tests/                  # Unit and integration tests
├── docs/                   # Architecture and design notes
├── docker-compose.yml
├── requirements.txt
└── .env.example
```

## Engineering principles

- **Evidence before conclusions:** RCA findings must reference retrieved telemetry or logs.
- **LLM is not the source of truth:** deterministic tools retrieve operational data; agents interpret it.
- **Least privilege:** agents receive only the tools and permissions required for their task.
- **Human approval:** remediation is advisory until an explicit approval workflow is implemented.
- **Traceability:** preserve investigation inputs, tool calls, evidence, and decisions.
- **Testability:** validate the system against known, repeatable failure scenarios.

## Milestones

- [x] M1 – Repository foundation and local infrastructure scaffold
- [ ] M2 – Checkout service, PostgreSQL workload, and failure injection
- [ ] M3 – Prometheus/Loki telemetry integration and dashboards
- [ ] M4 – Metrics and Log agents
- [ ] M5 – LangGraph supervisor and shared investigation state
- [ ] M6 – Evidence-based RCA agent
- [ ] M7 – Incident report generation
- [ ] M8 – RAG and historical incident knowledge
- [ ] M9 – MCP tools and governed remediation workflow
- [ ] M10 – Evaluation, reliability testing, and production-quality docs

## Security notes

- `.env` is intentionally excluded from Git.
- Do not commit API keys, passwords, production logs, or customer data.
- The default configuration binds development services to localhost.
- Change all default credentials before exposing any service beyond your machine.
- This Compose stack is for local development, not production deployment.
