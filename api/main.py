import os
import time
from decimal import Decimal

from fastapi import FastAPI,HTTPException, Query
from pydantic import BaseModel, Field
from psycopg.rows import dict_row
from psycopg_pool import PoolTimeout

from api.database import pool, database_lifespan

app = FastAPI(
    title="IncidentIQ API",
    description="API foundation for the Multi-Agent Production RCA Platform.",
    version="0.1.0",
    lifespan=database_lifespan
)


class CheckoutRequest(BaseModel):
    customer_id: str = Field(min_length=1, max_length=100)
    amount: Decimal = Field(gt=0, max_digits=10, decimal_places=2)

@app.get("/health", tags=["health"])
async def health() -> dict[str, str]:
    """Basic process health check. Dependency checks will be added later."""
    return {"status": "ok", "service": "incidentiq-api", "milestone": "M1"}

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

            return {
                "message": "Checkout completed",
                "order": result,
            }

    except PoolTimeout:
        raise HTTPException(
            status_code=503,
            detail="Database connection pool exhausted",
        )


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