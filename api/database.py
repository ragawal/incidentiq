
import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from psycopg.conninfo import make_conninfo
from psycopg_pool import ConnectionPool

load_dotenv()

def create_connection_pool():
    conninfo = make_conninfo(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        dbname=os.getenv("POSTGRES_DB", "incidentiq"),
        user=os.getenv("POSTGRES_USER", "incidentiq"),
        password=os.getenv("POSTGRES_PASSWORD"),
    )

    return ConnectionPool(
        conninfo=conninfo,
        min_size=int(os.getenv("DB_POOL_MIN_SIZE", "1")),
        max_size=int(os.getenv("DB_POOL_MAX_SIZE", "5")),
        timeout=float(os.getenv("DB_POOL_TIMEOUT", "1")),
        open=False,
    )


pool = create_connection_pool()


def initialize_database():
    with pool.connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS checkout_orders (
                id BIGSERIAL PRIMARY KEY,
                customer_id VARCHAR(100) NOT NULL,
                amount NUMERIC(10, 2) NOT NULL,
                status VARCHAR(30) NOT NULL DEFAULT 'COMPLETED',
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)

        conn.commit()
        
        conn.execute("""
            CREATE TABLE IF NOT EXISTS incidents (
                incident_id UUID PRIMARY KEY,
                service VARCHAR(100) NOT NULL,
                description TEXT NOT NULL,
                start_time TIMESTAMPTZ NOT NULL,
                end_time TIMESTAMPTZ NOT NULL,
                symptoms JSONB NOT NULL DEFAULT '[]'::jsonb,
                status VARCHAR(30) NOT NULL DEFAULT 'OPEN',
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

                CONSTRAINT valid_incident_window
                    CHECK (end_time > start_time),

                CONSTRAINT valid_incident_status
                    CHECK (status IN (
                        'OPEN',
                        'INVESTIGATING',
                        'RESOLVED'
                    ))
            )
        """)
        
        conn.commit()


@asynccontextmanager
async def database_lifespan(app):
    pool.open(wait=True)
    initialize_database()

    try:
        yield
    finally:
        pool.close()
