"""Gemini function declarations for MandiMitra tools."""

TOOL_DECLARATIONS = [
    {
        "name": "find_product",
        "description": "Search for a product by name. Use to look up product details without proposing a transaction.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Product name as spoken by the merchant"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "find_customer",
        "description": "Search for a customer by name. Returns balance and credit info.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Customer name as spoken"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_stock",
        "description": "Get current stock, unit, threshold and recent sales velocity for a product.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "product": {"type": "STRING", "description": "Product name as spoken"},
            },
            "required": ["product"],
        },
    },
    {
        "name": "get_customer_balance",
        "description": "Get a customer's current udhaar balance and recent ledger entries.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "customer": {"type": "STRING", "description": "Customer name as spoken"},
            },
            "required": ["customer"],
        },
    },
    {
        "name": "propose_sale",
        "description": (
            "Prepare a sale. Does NOT save anything. "
            "Returns a summary to read back to the merchant before confirming."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "items": {
                    "type": "ARRAY",
                    "description": "Items being sold",
                    "items": {
                        "type": "OBJECT",
                        "properties": {
                            "product": {
                                "type": "STRING",
                                "description": "Product name exactly as spoken",
                            },
                            "qty": {"type": "NUMBER", "description": "Quantity"},
                            "unit": {
                                "type": "STRING",
                                "description": "Unit (kg, packet, litre, piece). Omit if unclear.",
                            },
                        },
                        "required": ["product", "qty"],
                    },
                },
                "customer": {
                    "type": "STRING",
                    "description": "Customer name as spoken. Omit for walk-in cash sale.",
                },
                "credit_rupees": {
                    "type": "NUMBER",
                    "description": "Part of total to put on udhaar (credit). Omit for full cash payment.",
                },
                "paid_rupees": {
                    "type": "NUMBER",
                    "description": "Amount paid in cash, if merchant specifies it.",
                },
            },
            "required": ["items"],
        },
    },
    {
        "name": "propose_repayment",
        "description": (
            "Prepare a customer repayment (udhaar payment). "
            "Does NOT save. Returns a summary to confirm."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "customer": {"type": "STRING", "description": "Customer name as spoken"},
                "amount_rupees": {"type": "NUMBER", "description": "Amount being repaid in rupees"},
            },
            "required": ["customer", "amount_rupees"],
        },
    },
    {
        "name": "suggest_reorder",
        "description": (
            "Get a reorder suggestion for a low-stock product. "
            "Creates a draft purchase order but does NOT approve it."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "product": {"type": "STRING", "description": "Product name as spoken"},
            },
            "required": ["product"],
        },
    },
    {
        "name": "propose_purchase_order",
        "description": (
            "Propose approving a draft purchase order. "
            "Returns a summary to confirm before placing."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "draft_po_id": {"type": "NUMBER", "description": "Draft PO ID from suggest_reorder"},
                "qty": {
                    "type": "NUMBER",
                    "description": "Override quantity, if merchant wants a different amount.",
                },
            },
            "required": ["draft_po_id"],
        },
    },
    {
        "name": "confirm_action",
        "description": (
            "Commit a previously proposed action. "
            "Call ONLY after the merchant has clearly said yes to the read-back of that exact action."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "token": {"type": "STRING", "description": "Token from the propose_* call"},
            },
            "required": ["token"],
        },
    },
    {
        "name": "cancel_action",
        "description": "Cancel a pending proposed action (e.g. if merchant corrects themselves).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "token": {"type": "STRING", "description": "Token from the propose_* call"},
            },
            "required": ["token"],
        },
    },
    {
        "name": "get_daily_summary",
        "description": "Get today's sales summary: total sales, cash vs credit, top items, low stock list.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "date": {
                    "type": "STRING",
                    "description": "Date in YYYY-MM-DD format. Defaults to today.",
                },
            },
        },
    },
    {
        "name": "get_top_debtors",
        "description": "Get the customers with the highest udhaar balances.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "limit": {"type": "NUMBER", "description": "Number of customers to return (default 5)"},
            },
        },
    },
]
