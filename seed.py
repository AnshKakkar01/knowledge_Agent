"""
seed.py — create and populate the SQLite database with realistic sample data.
Domain: Customers / Orders / Products / Order_Items
Run: python seed.py
"""

import sqlite3
import os
import random
from datetime import datetime, timedelta
from pathlib import Path

DB_PATH = os.getenv("DB_PATH", "./db/shop.db")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS customers (
    customer_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT    NOT NULL,
    email         TEXT    UNIQUE NOT NULL,
    city          TEXT    NOT NULL,
    country       TEXT    NOT NULL DEFAULT 'India',
    created_at    TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    product_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT    NOT NULL,
    category      TEXT    NOT NULL,
    unit_price    REAL    NOT NULL,
    stock_qty     INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS orders (
    order_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id   INTEGER NOT NULL REFERENCES customers(customer_id),
    order_date    TEXT    NOT NULL,
    status        TEXT    NOT NULL CHECK(status IN ('pending','shipped','delivered','cancelled')),
    total_amount  REAL    NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS order_items (
    item_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id      INTEGER NOT NULL REFERENCES orders(order_id),
    product_id    INTEGER NOT NULL REFERENCES products(product_id),
    quantity      INTEGER NOT NULL,
    unit_price    REAL    NOT NULL
);
"""

CUSTOMERS = [
    ("Priya Sharma",    "priya@example.com",    "Mumbai",      "India"),
    ("Rahul Gupta",     "rahul@example.com",    "Delhi",       "India"),
    ("Ananya Iyer",     "ananya@example.com",   "Bangalore",   "India"),
    ("Vikram Nair",     "vikram@example.com",   "Chennai",     "India"),
    ("Sunita Patel",    "sunita@example.com",   "Ahmedabad",   "India"),
    ("Arjun Mehta",     "arjun@example.com",    "Pune",        "India"),
    ("Deepa Reddy",     "deepa@example.com",    "Hyderabad",   "India"),
    ("Karan Singh",     "karan@example.com",    "Jaipur",      "India"),
    ("Meera Joshi",     "meera@example.com",    "Kolkata",     "India"),
    ("Sanjay Desai",    "sanjay@example.com",   "Surat",       "India"),
    ("Pooja Agarwal",   "pooja@example.com",    "Lucknow",     "India"),
    ("Amit Kumar",      "amit@example.com",     "Patna",       "India"),
    ("Ritu Verma",      "ritu@example.com",     "Chandigarh",  "India"),
    ("Neha Tiwari",     "neha@example.com",     "Bhopal",      "India"),
    ("Rohit Malhotra",  "rohit@example.com",    "Nagpur",      "India"),
]

PRODUCTS = [
    ("iPhone 15 Pro",          "Electronics",    129999, 50),
    ("Samsung Galaxy S24",     "Electronics",    79999,  80),
    ("Sony WH-1000XM5",        "Electronics",    29999,  120),
    ("MacBook Air M3",         "Electronics",    114999, 30),
    ("Dell XPS 15",            "Electronics",    99999,  25),
    ("Nike Air Max 270",       "Footwear",       12999,  200),
    ("Adidas Ultraboost 22",   "Footwear",       14999,  150),
    ("Levi's 511 Jeans",       "Apparel",        3999,   300),
    ("Uniqlo Fleece Jacket",   "Apparel",        2999,   180),
    ("The Alchemist",          "Books",          399,    500),
    ("Atomic Habits",          "Books",          499,    450),
    ("Instant Pot Duo 7-in-1", "Home & Kitchen", 8999,   90),
    ("Dyson V15 Vacuum",       "Home & Kitchen", 44999,  40),
    ("Yoga Mat (6mm)",         "Sports",         1299,   250),
    ("Whey Protein 2kg",       "Sports",         3499,   160),
]

def random_date(start_days_ago: int, end_days_ago: int = 0) -> str:
    delta = random.randint(end_days_ago, start_days_ago)
    d = datetime.now() - timedelta(days=delta)
    return d.strftime("%Y-%m-%d")

def seed():
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    if Path(DB_PATH).exists():
        Path(DB_PATH).unlink()

    conn = sqlite3.connect(DB_PATH)
    conn.executescript(SCHEMA_SQL)

    # Insert customers
    conn.executemany(
        "INSERT INTO customers (name, email, city, country, created_at) VALUES (?,?,?,?,?)",
        [(n, e, c, co, random_date(365, 180)) for n, e, c, co in CUSTOMERS],
    )

    # Insert products
    conn.executemany(
        "INSERT INTO products (name, category, unit_price, stock_qty) VALUES (?,?,?,?)",
        PRODUCTS,
    )

    conn.commit()

    # Insert orders + order_items
    statuses = ["pending", "shipped", "delivered", "delivered", "delivered", "cancelled"]
    order_rows = []
    item_rows  = []

    for customer_id in range(1, len(CUSTOMERS) + 1):
        num_orders = random.randint(3, 8)
        for _ in range(num_orders):
            order_date = random_date(60, 0)
            status       = random.choice(statuses)
            num_items    = random.randint(1, 4)
            chosen_prods = random.sample(range(1, len(PRODUCTS) + 1), num_items)

            # We'll compute total after
            order_rows.append((customer_id, order_date, status))

            cur = conn.execute(
                "INSERT INTO orders (customer_id, order_date, status, total_amount) VALUES (?,?,?,0)",
                (customer_id, order_date, status),
            )
            order_id = cur.lastrowid

            total = 0.0
            for prod_id in chosen_prods:
                # look up price
                price = conn.execute(
                    "SELECT unit_price FROM products WHERE product_id=?", (prod_id,)
                ).fetchone()[0]
                qty = random.randint(1, 3)
                item_rows.append((order_id, prod_id, qty, price))
                conn.execute(
                    "INSERT INTO order_items (order_id, product_id, quantity, unit_price) VALUES (?,?,?,?)",
                    (order_id, prod_id, qty, price),
                )
                total += qty * price

            conn.execute(
                "UPDATE orders SET total_amount=? WHERE order_id=?",
                (total, order_id),
            )

    conn.commit()

    # Summary
    for table in ("customers", "products", "orders", "order_items"):
        count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        print(f"  {table}: {count} rows")

    conn.close()
    print(f"\nDatabase seeded at: {DB_PATH}")

if __name__ == "__main__":
    print("Seeding database...")
    seed()
