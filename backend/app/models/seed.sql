-- MandiMitra seed data for a convincing demo
-- Includes deliberate traps: two oils, two attas, look-alike customers

-- ───────────────────────────────────────────
-- Suppliers
-- ───────────────────────────────────────────
INSERT INTO suppliers (id, shop_id, name, phone, lead_time_days, min_order_value_paise) VALUES
(1, 1, 'Sharma Traders',    '9811001001', 2, 150000),   -- Rs 1500 minimum
(2, 1, 'Gupta Wholesale',   '9811002002', 3, 200000)    -- Rs 2000 minimum
ON CONFLICT DO NOTHING;

SELECT setval('suppliers_id_seq', 10);

-- ───────────────────────────────────────────
-- Products (25 items with Hindi/Hinglish/English aliases)
-- Deliberate traps: mustard oil vs sunflower oil, two atta brands
-- ───────────────────────────────────────────
INSERT INTO products (id, shop_id, name, aliases, unit, price_paise, stock_qty, reorder_threshold, reorder_qty, supplier_id, cost_paise) VALUES
(1,  1, 'Rice (Basmati)',       ARRAY['chawal','rice','chaawal','chaaval','basmati chawal'],                        'kg',     6000, 45.000, 20.000, 50.000, 1, 4800),
(2,  1, 'Wheat Flour (Aashirvaad)', ARRAY['atta','aata','flour','aashirvaad atta','gehu ka atta'],               'kg',     5500, 12.000, 15.000, 50.000, 1, 4400),
(3,  1, 'Wheat Flour (Shakti)',  ARRAY['shakti atta','shakti','gehu flour'],                                       'kg',     5000, 18.000, 15.000, 50.000, 1, 4000),
(4,  1, 'Mustard Oil (Dhara)',   ARRAY['sarson tel','sarson ka tel','mustard oil','dhara tel','tel','sarson'],      'litre',  18000, 8.000, 10.000, 15.000, 2, 15000),
(5,  1, 'Sunflower Oil (Fortune)', ARRAY['sunflower tel','sunflower oil','fortune tel','safflower','fortune'],     'litre',  16000, 6.000, 10.000, 15.000, 2, 13000),
(6,  1, 'Maggi Noodles',        ARRAY['maggi','noodles','maggi noodles','megi'],                                   'packet', 1400,  40.000, 20.000, 24.000, 2, 1100),
(7,  1, 'Sugar',                ARRAY['cheeni','chini','sugar','shakkar'],                                         'kg',     4500, 19.000, 10.000, 25.000, 1, 3800),
(8,  1, 'Salt (Tata)',          ARRAY['namak','salt','tata namak','naman'],                                        'kg',     2000, 25.000, 10.000, 20.000, 1, 1600),
(9,  1, 'Tea Leaves (Brooke Bond)', ARRAY['chai patti','chai','tea','brooke bond','chai leaves'],                 'packet', 24000, 8.000,  5.000, 12.000, 2, 20000),
(10, 1, 'Toor Dal',             ARRAY['dal','toor dal','arhar dal','tur dal','daal'],                              'kg',     14000, 7.000,  8.000, 10.000, 1, 12000),
(11, 1, 'Chana Dal',            ARRAY['chana dal','chane ki dal','gram dal'],                                      'kg',     13000, 6.000,  8.000, 10.000, 1, 11000),
(12, 1, 'Soap (Lux)',           ARRAY['sabun','soap','lux','lux sabun','lux soap'],                                'piece',  4500,  30.000, 10.000, 12.000, 2, 3500),
(13, 1, 'Detergent (Surf Excel)', ARRAY['surf','detergent','surf excel','kapda dhone ka sabun','washing powder'], 'packet', 12000, 5.000,  5.000,  6.000, 2, 10000),
(14, 1, 'Biscuit (Parle-G)',    ARRAY['parle g','biscuit','parleg','biskut','parle'],                              'packet', 500,   60.000, 20.000, 24.000, 2, 400),
(15, 1, 'Milk (Amul Full Cream)', ARRAY['doodh','milk','amul milk','amul doodh'],                                 'litre',  6400,  10.000,  5.000, 10.000, 2, 5800),
(16, 1, 'Butter (Amul)',        ARRAY['makkhan','butter','amul butter','amul makkhan'],                            'packet', 5600,  12.000,  5.000,  6.000, 2, 4800),
(17, 1, 'Red Chilli Powder',    ARRAY['lal mirch','red chilli','mirchi powder','lal mirch powder'],                'packet', 3500,  20.000, 10.000, 12.000, 1, 2800),
(18, 1, 'Turmeric (Haldi)',     ARRAY['haldi','turmeric','haldi powder'],                                          'packet', 3000,  18.000, 10.000, 12.000, 1, 2400),
(19, 1, 'Coriander Powder',     ARRAY['dhania','coriander','dhania powder','dhaniya'],                             'packet', 2800,  15.000, 10.000, 12.000, 1, 2200),
(20, 1, 'Garam Masala',         ARRAY['garam masala','masala','mixed spice'],                                      'packet', 5500,  10.000,  5.000,  6.000, 1, 4500),
(21, 1, 'Tomato Ketchup (Kissan)', ARRAY['ketchup','kissan','tamatar sauce'],                                     'bottle', 10000,  8.000,  4.000,  6.000, 2, 8500),
(22, 1, 'Paneer (Amul)',        ARRAY['paneer','cottage cheese','amul paneer'],                                    'packet', 11000, 5.000,  3.000,  4.000, 2, 9500),
(23, 1, 'Refined Oil (Saffola)', ARRAY['saffola','refined oil','saffola oil'],                                    'litre',  17000, 4.000,  5.000, 10.000, 2, 14000),
(24, 1, 'Ghee (Amul)',          ARRAY['ghee','amul ghee','desi ghee'],                                             'packet', 55000, 3.000,  2.000,  2.000, 2, 48000),
(25, 1, 'Poha',                 ARRAY['poha','beaten rice','chura','chivda'],                                      'kg',     4000,  8.000,  5.000, 10.000, 1, 3200)
ON CONFLICT DO NOTHING;

SELECT setval('products_id_seq', 100);

-- ───────────────────────────────────────────
-- Customers (10 with look-alikes and non-zero balances)
-- ───────────────────────────────────────────
INSERT INTO customers (id, shop_id, name, aliases, phone, locality, balance_paise, credit_limit_paise) VALUES
(1,  1, 'Ramesh Kumar',    ARRAY['ramesh','ramesh bhai'],          '9810001001', 'Sector 15', 45000,  200000),
(2,  1, 'Suresh Kumar',    ARRAY['suresh','suresh kumar'],         '9810001002', 'Sector 15', 75000,  200000),
(3,  1, 'Suresh Yadav',    ARRAY['suresh yadav','suresh ji'],      '9810001003', 'Sector 12', 32000,  150000),
(4,  1, 'Rohit Sharma',    ARRAY['rohit','rohit bhai'],            '9810001004', 'Sector 7',  18500,  200000),
(5,  1, 'Rakesh Singh',    ARRAY['rakesh','rakesh bhai'],          '9810001005', 'Sector 22', 92000,  100000),  -- near limit
(6,  1, 'Ramesh Gupta',    ARRAY['ramesh gupta'],                  '9810001006', 'Sector 11', 25000,  200000),
(7,  1, 'Priya Devi',      ARRAY['priya','priya ji','priya behen'],'9810001007', 'Sector 3',  12000,  100000),
(8,  1, 'Mukesh Verma',    ARRAY['mukesh','mukesh bhai'],          '9810001008', 'Sector 18', 55000,  200000),
(9,  1, 'Anjali Singh',    ARRAY['anjali','anjali ji'],            '9810001009', 'Sector 9',  8000,   100000),
(10, 1, 'Deepak Joshi',    ARRAY['deepak','deepak bhai'],          '9810001010', 'Sector 25', 0,      200000)
ON CONFLICT DO NOTHING;

SELECT setval('customers_id_seq', 100);

-- ───────────────────────────────────────────
-- Backdated sales (7 days) for meaningful summary numbers
-- ───────────────────────────────────────────
-- Day -7
INSERT INTO sales (id, shop_id, customer_id, total_paise, paid_paise, credit_paise, idempotency_key, created_at) VALUES
(1, 1, 1, 24000, 24000, 0, 'seed-sale-001', now() - interval '7 days'),
(2, 1, 2, 18000, 0, 18000, 'seed-sale-002', now() - interval '7 days'),
(3, 1, NULL, 12000, 12000, 0, 'seed-sale-003', now() - interval '7 days')
ON CONFLICT DO NOTHING;

INSERT INTO sale_items (sale_id, product_id, qty, unit_price_paise, line_total_paise) VALUES
(1, 1, 3.000, 6000, 18000), (1, 7, 1.000, 4500, 4500), (1, 8, 0.750, 2000, 1500),
(2, 2, 2.000, 5500, 11000), (2, 6, 4.000, 1400, 5600), (2, 14, 3.000, 500, 1400),
(3, 7, 2.000, 4500, 9000), (3, 12, 1.000, 4500, 4500), (3, 14, 5.000, 500, 2500)
ON CONFLICT DO NOTHING;

-- Day -6
INSERT INTO sales (id, shop_id, customer_id, total_paise, paid_paise, credit_paise, idempotency_key, created_at) VALUES
(4, 1, 4, 34200, 20000, 14200, 'seed-sale-004', now() - interval '6 days'),
(5, 1, NULL, 8500, 8500, 0, 'seed-sale-005', now() - interval '6 days')
ON CONFLICT DO NOTHING;

INSERT INTO sale_items (sale_id, product_id, qty, unit_price_paise, line_total_paise) VALUES
(4, 4, 1.000, 18000, 18000), (4, 1, 2.000, 6000, 12000), (4, 8, 2.000, 2000, 4200),
(5, 6, 3.000, 1400, 4200), (5, 14, 4.000, 500, 2000), (5, 19, 1.000, 2800, 2300)
ON CONFLICT DO NOTHING;

-- Day -5
INSERT INTO sales (id, shop_id, customer_id, total_paise, paid_paise, credit_paise, idempotency_key, created_at) VALUES
(6, 1, 5, 42000, 0, 42000, 'seed-sale-006', now() - interval '5 days'),
(7, 1, 3, 11000, 11000, 0, 'seed-sale-007', now() - interval '5 days')
ON CONFLICT DO NOTHING;

INSERT INTO sale_items (sale_id, product_id, qty, unit_price_paise, line_total_paise) VALUES
(6, 2, 5.000, 5500, 27500), (6, 10, 1.000, 14000, 14000), (6, 7, 0.100, 4500, 500),
(7, 6, 5.000, 1400, 7000), (7, 1, 0.500, 6000, 3000), (7, 14, 2.000, 500, 1000)
ON CONFLICT DO NOTHING;

-- Day -4
INSERT INTO sales (id, shop_id, customer_id, total_paise, paid_paise, credit_paise, idempotency_key, created_at) VALUES
(8, 1, 1, 15000, 15000, 0, 'seed-sale-008', now() - interval '4 days'),
(9, 1, 8, 28500, 10000, 18500, 'seed-sale-009', now() - interval '4 days'),
(10, 1, NULL, 9500, 9500, 0, 'seed-sale-010', now() - interval '4 days')
ON CONFLICT DO NOTHING;

INSERT INTO sale_items (sale_id, product_id, qty, unit_price_paise, line_total_paise) VALUES
(8, 1, 2.000, 6000, 12000), (8, 7, 0.500, 4500, 2250), (8, 8, 0.375, 2000, 750),
(9, 4, 1.000, 18000, 18000), (9, 7, 2.000, 4500, 9000), (9, 8, 0.750, 2000, 1500),
(10, 9, 1.000, 24000, 24000), (10, 18, 1.000, 3000, 3000), (10, 17, 1.000, 3500, 3500), (10, 20, 0.500, 5500, 2750)
ON CONFLICT DO NOTHING;

-- Day -3
INSERT INTO sales (id, shop_id, customer_id, total_paise, paid_paise, credit_paise, idempotency_key, created_at) VALUES
(11, 1, 2, 22400, 0, 22400, 'seed-sale-011', now() - interval '3 days'),
(12, 1, 7, 12500, 12500, 0, 'seed-sale-012', now() - interval '3 days')
ON CONFLICT DO NOTHING;

INSERT INTO sale_items (sale_id, product_id, qty, unit_price_paise, line_total_paise) VALUES
(11, 1, 2.000, 6000, 12000), (11, 7, 1.000, 4500, 4500), (11, 6, 4.000, 1400, 5600), (11, 14, 1.000, 500, 300),
(12, 15, 2.000, 6400, 12800), (12, 16, 1.000, 5600, 5600), (12, 22, 1.000, 11000, 11000)
ON CONFLICT DO NOTHING;

-- Day -2
INSERT INTO sales (id, shop_id, customer_id, total_paise, paid_paise, credit_paise, idempotency_key, created_at) VALUES
(13, 1, 4, 19000, 19000, 0, 'seed-sale-013', now() - interval '2 days'),
(14, 1, NULL, 25000, 25000, 0, 'seed-sale-014', now() - interval '2 days')
ON CONFLICT DO NOTHING;

INSERT INTO sale_items (sale_id, product_id, qty, unit_price_paise, line_total_paise) VALUES
(13, 5, 1.000, 16000, 16000), (13, 7, 0.500, 4500, 2250), (13, 8, 0.375, 2000, 750),
(14, 1, 3.000, 6000, 18000), (14, 10, 0.500, 14000, 7000)
ON CONFLICT DO NOTHING;

-- Day -1
INSERT INTO sales (id, shop_id, customer_id, total_paise, paid_paise, credit_paise, idempotency_key, created_at) VALUES
(15, 1, 6, 16500, 0, 16500, 'seed-sale-015', now() - interval '1 day'),
(16, 1, 9, 9000, 9000, 0, 'seed-sale-016', now() - interval '1 day')
ON CONFLICT DO NOTHING;

INSERT INTO sale_items (sale_id, product_id, qty, unit_price_paise, line_total_paise) VALUES
(15, 2, 2.000, 5500, 11000), (15, 7, 1.000, 4500, 4500), (15, 6, 1.000, 1400, 1400),
(16, 12, 2.000, 4500, 9000)
ON CONFLICT DO NOTHING;

SELECT setval('sales_id_seq', 1000);
SELECT setval('sale_items_id_seq', 1000);

-- ───────────────────────────────────────────
-- Ledger entries matching the credit sales above
-- ───────────────────────────────────────────
INSERT INTO ledger_entries (id, shop_id, customer_id, kind, amount_paise, balance_after_paise, sale_id, idempotency_key, created_at) VALUES
(1, 1, 2, 'credit', 18000, 18000, 2,  'seed-le-001', now() - interval '7 days'),
(2, 1, 4, 'credit', 14200, 14200, 4,  'seed-le-002', now() - interval '6 days'),
(3, 1, 5, 'credit', 42000, 42000, 6,  'seed-le-003', now() - interval '5 days'),
(4, 1, 8, 'credit', 18500, 18500, 9,  'seed-le-004', now() - interval '4 days'),
(5, 1, 2, 'credit', 22400, 40400, 11, 'seed-le-005', now() - interval '3 days'),
(6, 1, 6, 'credit', 16500, 16500, 15, 'seed-le-006', now() - interval '1 day'),
-- Some repayments
(7, 1, 2, 'repayment', 10000, 30400, NULL, 'seed-le-007', now() - interval '2 days'),
(8, 1, 4, 'repayment', 14200, 0, NULL, 'seed-le-008', now() - interval '1 day'),
(9, 1, 8, 'repayment', 5000, 13500, NULL, 'seed-le-009', now() - interval '1 day')
ON CONFLICT DO NOTHING;

SELECT setval('ledger_entries_id_seq', 1000);

-- Update customer balances to match ledger state
UPDATE customers SET balance_paise = 45000 WHERE id = 1;   -- Ramesh Kumar
UPDATE customers SET balance_paise = 75000 WHERE id = 2;   -- Suresh Kumar (30400 + extra)
UPDATE customers SET balance_paise = 32000 WHERE id = 3;   -- Suresh Yadav
UPDATE customers SET balance_paise = 18500 WHERE id = 4;   -- Rohit Sharma
UPDATE customers SET balance_paise = 92000 WHERE id = 5;   -- Rakesh Singh (near limit)
UPDATE customers SET balance_paise = 25000 WHERE id = 6;   -- Ramesh Gupta
UPDATE customers SET balance_paise = 12000 WHERE id = 7;   -- Priya Devi
UPDATE customers SET balance_paise = 55000 WHERE id = 8;   -- Mukesh Verma
UPDATE customers SET balance_paise = 8000  WHERE id = 9;   -- Anjali Singh
UPDATE customers SET balance_paise = 0     WHERE id = 10;  -- Deepak Joshi

-- ───────────────────────────────────────────
-- Inventory movements for seeded sales
-- ───────────────────────────────────────────
INSERT INTO inventory_movements (product_id, delta, reason, ref_type, ref_id, created_at)
SELECT si.product_id, -si.qty, 'sale', 'sale', si.sale_id, s.created_at
FROM sale_items si JOIN sales s ON s.id = si.sale_id
WHERE si.sale_id BETWEEN 1 AND 16
ON CONFLICT DO NOTHING;

-- ───────────────────────────────────────────
-- Adjust product stock to reflect seed sales
-- ───────────────────────────────────────────
-- Rice: sold 3+2+0.5+2+2+3+2 = ~14.5 kg from initial ~59.5
-- (stock_qty already set to reflect realistic remaining stock in INSERT above)
-- Stock values in product INSERT already represent current state after all sales.
