"""Async PostgreSQL connection pool using psycopg 3."""
from contextlib import asynccontextmanager
from typing import AsyncGenerator

import psycopg_pool
from psycopg import AsyncConnection
from psycopg.rows import dict_row

from app.config import settings

_pool: psycopg_pool.AsyncConnectionPool | None = None


async def init_pool() -> None:
    global _pool
    _pool = psycopg_pool.AsyncConnectionPool(
        conninfo=settings.database_url,
        min_size=2,
        max_size=10,
        kwargs={"row_factory": dict_row},
        open=False,
    )
    await _pool.open()


async def close_pool() -> None:
    if _pool:
        await _pool.close()


@asynccontextmanager
async def get_conn() -> AsyncGenerator[AsyncConnection, None]:
    """Yield a connection from the pool. Auto-commits unless you use a transaction."""
    assert _pool is not None, "Pool not initialised"
    async with _pool.connection() as conn:
        yield conn


@asynccontextmanager
async def get_tx() -> AsyncGenerator[AsyncConnection, None]:
    """Yield a connection with an open transaction. Rolls back on exception."""
    assert _pool is not None, "Pool not initialised"
    async with _pool.connection() as conn:
        async with conn.transaction():
            yield conn
