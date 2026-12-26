import os
import time
import logging
import uuid

from decimal import Decimal
from fastapi import FastAPI,HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from psycopg.rows import dict_row
from psycopg_pool import PoolTimeout
from contextvars import ContextVar

from api.database import pool, database_lifespan
from api.incident_routes import router as incident_router
from api.api_logging import configure_logging

from prometheus_client import (
    Counter, Gauge, Histogram,
    CONTENT_TYPE_LATEST,
    generate_latest
)

request_id_context = ContextVar("request_id", default="unknown")

# --------------------------------------------------
# Logging
# --------------------------------------------------

logger = configure_logging()

class RequestContextFilter(logging.Filter):
    def filter(self, record):
        record.request_id = request_id_context.get()
        return True


logging.getLogger().addFilter(RequestContextFilter())

# --------------------------------------------------
# Prometheus metrics
# --------------------------------------------------

HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status"],
)

HTTP_REQUEST_DURATION = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration in seconds",
    ["method", "endpoint"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
)

HTTP_REQUESTS_IN_PROGRESS = Gauge(
    "http_requests_in_progress",
    "Number of HTTP requests currently being processed",
    ["method", "endpoint"],
)

DB_POOL_SIZE = Gauge(
    "db_pool_size",
    "Current number of database connections in the pool",
)

DB_POOL_AVAILABLE = Gauge(
    "db_pool_available",
    "Number of available database connections",
)

DB_POOL_WAITING = Gauge(
    "db_pool_waiting",
    "Number of requests waiting for a database connection",
)

DB_POOL_TIMEOUTS_TOTAL = Counter(
    "db_pool_timeouts_total",
    "Total number of database connection pool timeouts",
)


app = FastAPI(
    title="IncidentIQ API",
    description="API foundation for the Multi-Agent Production RCA Platform.",
    version="0.1.0",
    lifespan=database_lifespan
)
app.include_router(incident_router)

class CheckoutRequest(BaseModel):
    customer_id: str = Field(min_length=1, max_length=100)
    amount: Decimal = Field(gt=0, max_digits=10, decimal_places=2)

# --------------------------------------------------
# HTTP metrics middleware
# --------------------------------------------------

@app.middleware("http")
async def prometheus_middleware(request: Request, call_next):

    # Do not count Prometheus scraping requests.
    if request.url.path == "/metrics":
        return await call_next(request)

    method = request.method
    start_time = time.perf_counter()
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    context_token = request_id_context.set(request_id)

    HTTP_REQUESTS_IN_PROGRESS.labels(
        method=method,
        endpoint=request.url.path,
    ).inc()

    status_code = 500

    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-ID"] = request_id
        return response

    except Exception:
        logger.exception(
            "HTTP request failed",
            extra={
                "method": method,
                "path": request.url.path,
            },
        )
        raise

    finally:
        duration = time.perf_counter() - start_time

        route = request.scope.get("route")
        endpoint = getattr(route, "path", request.url.path)

        HTTP_REQUESTS_TOTAL.labels(
            method=method,
            endpoint=endpoint,
            status=str(status_code),
        ).inc()

        HTTP_REQUEST_DURATION.labels(
            method=method,
            endpoint=endpoint,
        ).observe(duration)

        HTTP_REQUESTS_IN_PROGRESS.labels(
            method=method,
            endpoint=request.url.path,
        ).dec()

        logger.info(
            "HTTP request completed",
            extra={
                "request_id": request_id,
                "method": method,
                "path": request.url.path,
                "status_code": status_code,
                "duration_seconds": round(duration, 4),
            },
        )
        request_id_context.reset(context_token)



# --------------------------------------------------
# Database pool metrics
# --------------------------------------------------

def update_database_pool_metrics():

    stats = pool.get_stats()

    DB_POOL_SIZE.set(stats.get("pool_size", 0))
    DB_POOL_AVAILABLE.set(stats.get("pool_available", 0))
    DB_POOL_WAITING.set(stats.get("requests_waiting", 0))

# --------------------------------------------------
# Health endpoint
# --------------------------------------------------
@app.get("/health", tags=["health"])
async def health() -> dict[str, str]:
    """Basic process health check. Dependency checks will be added later."""
    return {"status": "ok", "service": "incidentiq-api", "milestone": "M1"}

# --------------------------------------------------
# Prometheus metrics endpoint
# --------------------------------------------------

@app.get("/metrics", include_in_schema=False)
async def metrics():

    update_database_pool_metrics()

    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST,
    )

# --------------------------------------------------
# Database pool timeout handler
# --------------------------------------------------

@app.exception_handler(PoolTimeout)
async def database_pool_timeout_handler(
    request: Request,
    exc: PoolTimeout,
):
    DB_POOL_TIMEOUTS_TOTAL.inc()

    logger.error(
        "Database connection pool exhausted: %s",
        str(exc),
    )

    return Response(
        content='{"detail":"Database connection pool exhausted"}',
        status_code=503,
        media_type="application/json",
    )

# --------------------------------------------------
# Checkout endpoint
# --------------------------------------------------

@app.post("/checkout")
def checkout(
    order: CheckoutRequest,
    hold_seconds: float = Query(default=0, ge=0, le=10),
):
    try:
        with pool.connection() as conn:
            # Failure injection: hold a DB connection deliberately.
            configured_delay = float(
                os.getenv("DB_CONNECTION_HOLD_SECONDS", "0")
            )
            delay = hold_seconds if hold_seconds > 0 else configured_delay

            if delay > 0:
                time.sleep(delay)

            with conn.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    INSERT INTO checkout_orders
                        (customer_id, amount)
                    VALUES (%s, %s)
                    RETURNING id, customer_id, amount, status, created_at
                    """,
                    (order.customer_id, order.amount),
                )
                result = cursor.fetchone()

            conn.commit()

            logger.info(
                "Checkout completed",
                extra={
                "customer_id": order.customer_id,
                "order_id": result["id"],
                "amount": str(result["amount"]),
                },
            )

            return {
                "message": "Checkout completed",
                "order": result,
            }

    except PoolTimeout:
        DB_POOL_TIMEOUTS_TOTAL.inc()

        logger.error(
            "Database connection pool exhausted",
            extra={
            "request_id": request_id_context.get(),
            "customer_id": order.customer_id,
                },
        )
        
        raise HTTPException(
            status_code=503,
            detail="Database connection pool exhausted",
        )

# --------------------------------------------------
# Orders endpoint
# --------------------------------------------------

@app.get("/orders")
def get_orders():
    with pool.connection() as conn:
        with conn.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT id, customer_id, amount, status, created_at
                FROM checkout_orders
                ORDER BY id DESC
                LIMIT 100
                """
            )
            return cursor.fetchall()
