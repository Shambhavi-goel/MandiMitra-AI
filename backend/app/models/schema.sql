-- MandiMitra schema
-- Money stored as integer paise; quantities as NUMERIC(12,3)

CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS unaccent;

-- ───────────────────────────────────────────
-- Suppliers
-- ───────────────────────────────────────────
CREATE TABLE IF NOT EXISTS suppliers (
    id                   BIGSERIAL PRIMARY KEY,
    shop_id              INT NOT NULL DEFAULT 1,
    name                 TEXT NOT NULL,
    phone                TEXT,
    lead_time_days       INT NOT NULL DEFAULT 2,
    min_order_value_paise BIGINT NOT NULL DEFAULT 0
);

-- ───────────────────────────────────────────
-- Products
-- ───────────────────────────────────────────
CREATE TABLE IF NOT EXISTS products (
    id                   BIGSERIAL PRIMARY KEY,
    shop_id              INT NOT NULL DEFAULT 1,
    name                 TEXT NOT NULL,
    aliases              TEXT[] NOT NULL DEFAULT '{}',
    unit                 TEXT NOT NULL,         -- 'kg' | 'packet' | 'litre' | 'piece'
    price_paise          BIGINT NOT NULL CHECK (price_paise >= 0),
    stock_qty            NUMERIC(12,3) NOT NULL DEFAULT 0 CHECK (stock_qty >= 0),
    reorder_threshold    NUMERIC(12,3) NOT NULL DEFAULT 0,
    reorder_qty          NUMERIC(12,3) NOT NULL DEFAULT 0,
    supplier_id          BIGINT REFERENCES suppliers(id),
    cost_paise           BIGINT NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS products_name_trgm ON products USING gin (name gin_trgm_ops);
CREATE INDEX IF NOT EXISTS products_alias_gin ON products USING gin (aliases);

-- ───────────────────────────────────────────
-- Customers
-- ───────────────────────────────────────────
CREATE TABLE IF NOT EXISTS customers (
    id                   BIGSERIAL PRIMARY KEY,
    shop_id              INT NOT NULL DEFAULT 1,
    name                 TEXT NOT NULL,
    aliases              TEXT[] NOT NULL DEFAULT '{}',
    phone                TEXT,
    locality             TEXT,
    balance_paise        BIGINT NOT NULL DEFAULT 0,         -- amount customer owes shop
    credit_limit_paise   BIGINT NOT NULL DEFAULT 200000     -- Rs 2000 default limit
);

CREATE INDEX IF NOT EXISTS customers_name_trgm ON customers USING gin (name gin_trgm_ops);

-- ───────────────────────────────────────────
-- Sales
-- ───────────────────────────────────────────
CREATE TABLE IF NOT EXISTS sales (
    id               BIGSERIAL PRIMARY KEY,
    shop_id          INT NOT NULL DEFAULT 1,
    customer_id      BIGINT REFERENCES customers(id),   -- NULL = walk-in cash
    total_paise      BIGINT NOT NULL,
    paid_paise       BIGINT NOT NULL,
    credit_paise     BIGINT NOT NULL,
    idempotency_key  TEXT NOT NULL UNIQUE,
    session_id       TEXT,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (paid_paise + credit_paise = total_paise)
);

CREATE TABLE IF NOT EXISTS sale_items (
    id               BIGSERIAL PRIMARY KEY,
    sale_id          BIGINT NOT NULL REFERENCES sales(id),
    product_id       BIGINT NOT NULL REFERENCES products(id),
    qty              NUMERIC(12,3) NOT NULL CHECK (qty > 0),
    unit_price_paise BIGINT NOT NULL,
    line_total_paise BIGINT NOT NULL
);

-- ───────────────────────────────────────────
-- Ledger
-- ───────────────────────────────────────────
CREATE TABLE IF NOT EXISTS ledger_entries (
    id                  BIGSERIAL PRIMARY KEY,
    shop_id             INT NOT NULL DEFAULT 1,
    customer_id         BIGINT NOT NULL REFERENCES customers(id),
    kind                TEXT NOT NULL CHECK (kind IN ('credit','repayment')),
    amount_paise        BIGINT NOT NULL CHECK (amount_paise > 0),
    balance_after_paise BIGINT NOT NULL,
    sale_id             BIGINT REFERENCES sales(id),
    idempotency_key     TEXT NOT NULL UNIQUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ───────────────────────────────────────────
-- Inventory movements
-- ───────────────────────────────────────────
CREATE TABLE IF NOT EXISTS inventory_movements (
    id          BIGSERIAL PRIMARY KEY,
    product_id  BIGINT NOT NULL REFERENCES products(id),
    delta       NUMERIC(12,3) NOT NULL,
    reason      TEXT NOT NULL,  -- 'sale' | 'purchase' | 'adjust'
    ref_type    TEXT,
    ref_id      BIGINT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ───────────────────────────────────────────
-- Purchase orders
-- ───────────────────────────────────────────
CREATE TABLE IF NOT EXISTS purchase_orders (
    id          BIGSERIAL PRIMARY KEY,
    shop_id     INT NOT NULL DEFAULT 1,
    supplier_id BIGINT NOT NULL REFERENCES suppliers(id),
    status      TEXT NOT NULL CHECK (status IN ('draft','approved','placed','cancelled')),
    total_paise BIGINT NOT NULL DEFAULT 0,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    approved_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS purchase_order_items (
    id              BIGSERIAL PRIMARY KEY,
    po_id           BIGINT NOT NULL REFERENCES purchase_orders(id),
    product_id      BIGINT NOT NULL REFERENCES products(id),
    qty             NUMERIC(12,3) NOT NULL,
    unit_cost_paise BIGINT NOT NULL
);

-- ───────────────────────────────────────────
-- Pending actions (propose/confirm/commit)
-- ───────────────────────────────────────────
CREATE TABLE IF NOT EXISTS pending_actions (
    token        TEXT PRIMARY KEY,
    session_id   TEXT NOT NULL,
    action_type  TEXT NOT NULL,  -- sale | repayment | po
    payload      JSONB NOT NULL,
    summary      TEXT NOT NULL,
    fingerprint  TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending','committed','cancelled','expired','failed')),
    proposed_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at   TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS pending_actions_session ON pending_actions(session_id, status);
CREATE INDEX IF NOT EXISTS pending_actions_fingerprint ON pending_actions(fingerprint, proposed_at);

-- ───────────────────────────────────────────
-- Action log
-- ───────────────────────────────────────────
CREATE TABLE IF NOT EXISTS action_log (
    id          BIGSERIAL PRIMARY KEY,
    session_id  TEXT,
    tool        TEXT NOT NULL,
    args        JSONB,
    result      JSONB,
    status      TEXT NOT NULL,  -- ok | rejected | error | ambiguous
    verified    BOOLEAN,
    latency_ms  INT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ───────────────────────────────────────────
-- Voice turns (latency + intent evaluation)
-- ───────────────────────────────────────────
CREATE TABLE IF NOT EXISTS voice_turns (
    id              BIGSERIAL PRIMARY KEY,
    session_id      TEXT,
    role            TEXT,
    text            TEXT,
    user_end_ts     TIMESTAMPTZ,
    first_audio_ts  TIMESTAMPTZ,
    created_at      TIMESTAMPTZ DEFAULT now()
);
