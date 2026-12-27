"""Ledger service: propose and commit repayments."""
from __future__ import annotations

import hashlib
import json
from typing import Any

from psycopg import AsyncConnection

from app.config import settings
from app.services import pending as pending_svc
from app.services.resolver import resolve_customer
from app.services.validation import to_paise


def _idem_key(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()[:32]


async def get_customer_balance(conn: AsyncConnection, customer_id: int) -> dict | None:
    row = await (await conn.execute(
        """
        SELECT c.id, c.name, c.balance_paise, c.credit_limit_paise,
               COALESCE(
                 json_agg(
                   json_build_object(
                     'kind', le.kind,
                     'amount_paise', le.amount_paise,
                     'balance_after_paise', le.balance_after_paise,
                     'created_at', le.created_at
                   ) ORDER BY le.created_at DESC
                 ) FILTER (WHERE le.id IS NOT NULL),
                 '[]'
               ) AS recent_entries
        FROM customers c
        LEFT JOIN ledger_entries le ON le.customer_id = c.id
        WHERE c.id = %s AND c.shop_id = %s
        GROUP BY c.id
        """,
        (customer_id, settings.shop_id),
    )).fetchone()
    return dict(row) if row else None


async def get_all_customers(conn: AsyncConnection) -> list[dict]:
    rows = await (await conn.execute(
        """
        SELECT id, name, aliases, phone, locality, balance_paise, credit_limit_paise
        FROM customers
        WHERE shop_id = %s
        ORDER BY name
        """,
        (settings.shop_id,),
    )).fetchall()
    return [dict(r) for r in rows]


async def get_customer_ledger(conn: AsyncConnection, customer_id: int) -> list[dict]:
    rows = await (await conn.execute(
        """
        SELECT le.*, c.name AS customer_name
        FROM ledger_entries le
        JOIN customers c ON c.id = le.customer_id
        WHERE le.customer_id = %s AND le.shop_id = %s
        ORDER BY le.created_at DESC
        LIMIT 50
        """,
        (customer_id, settings.shop_id),
    )).fetchall()
    return [dict(r) for r in rows]


async def propose_repayment(
    conn: AsyncConnection,
    session_id: str,
    customer: str,
    amount_rupees: float,
    context_customer_ids: set[int] | None = None,
) -> dict[str, Any]:
    try:
        amount_paise = to_paise(amount_rupees)
    except ValueError as exc:
        return {"status": "error", "detail": str(exc)}

    if amount_paise <= 0:
        return {"status": "error", "detail": "Amount must be greater than zero"}

    cust_res = await resolve_customer(conn, customer, context_customer_ids)
    if cust_res.status == "not_found":
        return {"status": "not_found", "detail": f"Customer not found: '{customer}'"}
    if cust_res.status == "ambiguous":
        return {
            "status": "ambiguous",
            "detail": "Multiple customers match — please clarify",
            "candidates": [
                {"id": c["id"], "name": c["name"], "locality": c.get("locality")}
                for c in cust_res.candidates
            ],
        }

    cust = cust_res.match
    balance_before = cust["balance_paise"]

    if balance_before == 0:
        return {
            "status": "error",
            "detail": f"{cust['name']} ka koi udhaar baaki nahi hai",
            "customer": cust["name"],
            "balance_rupees": 0,
        }

    if amount_paise > balance_before:
        return {
            "status": "exceeds_balance",
            "detail": f"Amount Rs {amount_rupees} exceeds balance Rs {balance_before / 100}",
            "customer": cust["name"],
            "balance_rupees": balance_before / 100,
            "requested_rupees": amount_rupees,
        }

    balance_after = balance_before - amount_paise

    payload = {
        "customer_id": cust["id"],
        "customer_name": cust["name"],
        "amount_paise": amount_paise,
        "balance_before_paise": balance_before,
        "balance_after_paise": balance_after,
    }

    fingerprint = pending_svc.compute_fingerprint("repayment", payload)
    if await pending_svc.check_duplicate(conn, fingerprint, "repayment"):
        return {
            "status": "duplicate_suspected",
            "detail": "Same repayment was recorded very recently",
        }

    summary = (
        f"{cust['name']}: Rs {amount_rupees} repayment, "
        f"balance Rs {balance_before / 100} se Rs {balance_after / 100} ho jayega"
    )
    pa = await pending_svc.create_pending(conn, session_id, "repayment", payload, summary)

    return {
        "status": "needs_confirmation",
        "token": pa["token"],
        "summary": summary,
        "customer": cust["name"],
        "amount_rupees": amount_rupees,
        "balance_before_rupees": balance_before / 100,
        "balance_after_rupees": balance_after / 100,
        "say": summary,
    }


async def commit_repayment(conn: AsyncConnection, pa: dict, session_id: str) -> dict[str, Any]:
    p = pa["payload"]
    if isinstance(p, str):
        p = json.loads(p)

    idem_key = _idem_key(pa["token"])

    async with conn.transaction():
        # Lock the customer row
        cust = await (await conn.execute(
            "SELECT id, name, balance_paise FROM customers WHERE id = %s AND shop_id = %s FOR UPDATE",
            (p["customer_id"], settings.shop_id),
        )).fetchone()

        if cust is None:
            raise ValueError("Customer not found")

        existing = await (await conn.execute(
            "SELECT id, balance_after_paise FROM ledger_entries WHERE idempotency_key = %s",
            (idem_key,),
        )).fetchone()
        if existing:
            return {"status": "committed", "idempotent_replay": True,
                    "ledger_id": existing["id"], "balance_after_rupees": existing["balance_after_paise"] / 100}

        # Recompute balance from locked row
        balance_before = cust["balance_paise"]
        amount_paise = p["amount_paise"]

        if balance_before != p["balance_before_paise"]:
            raise ValueError("Balance changed since read-back; propose the repayment again")
        if amount_paise > balance_before:
            raise ValueError(
                f"Amount Rs {amount_paise / 100} exceeds current balance Rs {balance_before / 100}"
            )

        balance_after = balance_before - amount_paise

        new_bal = await (await conn.execute(
            "UPDATE customers SET balance_paise = %s WHERE id = %s RETURNING balance_paise",
            (balance_after, p["customer_id"]),
        )).fetchone()

        entry = await (await conn.execute(
            """
            INSERT INTO ledger_entries
              (shop_id, customer_id, kind, amount_paise, balance_after_paise, idempotency_key)
            VALUES (%s, %s, 'repayment', %s, %s, %s)
            RETURNING id
            """,
            (
                settings.shop_id,
                p["customer_id"],
                amount_paise,
                new_bal["balance_paise"],
                idem_key,
            ),
        )).fetchone()

        await pending_svc.mark_committed(conn, pa["token"])

    return {
        "status": "committed",
        "ledger_id": entry["id"],
        "customer": p["customer_name"],
        "amount_rupees": amount_paise / 100,
        "balance_before_rupees": balance_before / 100,
        "balance_after_rupees": balance_after / 100,
        "say": (
            f"Ho gaya. {p['customer_name']} ka Rs {amount_paise / 100} repayment record ho gaya. "
            f"Ab balance Rs {balance_after / 100} hai."
        ),
    }
