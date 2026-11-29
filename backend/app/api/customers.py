"""Customer and ledger REST endpoints."""
from fastapi import APIRouter, HTTPException
from app.db import get_conn
from app.services.ledger import get_all_customers, get_customer_balance, get_customer_ledger
from app.config import settings

router = APIRouter(prefix="/api/customers", tags=["customers"])


@router.get("")
async def list_customers():
    async with get_conn() as conn:
        return await get_all_customers(conn)


@router.get("/{customer_id}")
async def get_customer(customer_id: int):
    async with get_conn() as conn:
        cust = await get_customer_balance(conn, customer_id)
    if not cust:
        raise HTTPException(404, "Customer not found")
    return cust


@router.get("/{customer_id}/ledger")
async def customer_ledger(customer_id: int):
    async with get_conn() as conn:
        return await get_customer_ledger(conn, customer_id)
