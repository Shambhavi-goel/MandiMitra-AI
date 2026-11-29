"""Products / inventory REST endpoints."""
from fastapi import APIRouter, HTTPException
from app.db import get_conn
from app.services.inventory import get_all_products, get_product
from app.config import settings

router = APIRouter(prefix="/api/products", tags=["products"])


@router.get("")
async def list_products():
    async with get_conn() as conn:
        products = await get_all_products(conn)
    return products


@router.get("/{product_id}")
async def get_product_detail(product_id: int):
    async with get_conn() as conn:
        product = await get_product(conn, product_id)
    if not product:
        raise HTTPException(404, "Product not found")
    return product
