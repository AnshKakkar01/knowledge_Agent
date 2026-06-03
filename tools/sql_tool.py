"""
tools/sql_tool.py — text-to-SQL tool with read-only guard and optional query repair.
"""

import sqlite3
import re
import os
import json
from pathlib import Path

DB_PATH = os.getenv("DB_PATH", "./db/shop.db")

# Schema description injected into LLM prompt
SCHEMA_DESCRIPTION = """
Database: shop.db (SQLite)

Tables and columns:

customers(customer_id PK, name TEXT, email TEXT, city TEXT, country TEXT, created_at TEXT)
  - One customer can have many orders.

products(product_id PK, name TEXT, category TEXT, unit_price REAL, stock_qty INTEGER)
  - Products sold in the shop.

orders(order_id PK, customer_id FK→customers, order_date TEXT 'YYYY-MM-DD',
       status TEXT ['pending','shipped','delivered','cancelled'], total_amount REAL)
  - Each order belongs to one customer.

order_items(item_id PK, order_id FK→orders, product_id FK→products,
            quantity INTEGER, unit_price REAL)
  - Line items linking orders to products.

Relationships:
  customers  1──* orders
  orders     1──* order_items
  products   1──* order_items

Notes:
  - Dates stored as TEXT 'YYYY-MM-DD'. Use date() / strftime() for date math.
  - total_amount on orders equals SUM(quantity * unit_price) from order_items.
  - Always use table aliases for readability.
"""

WRITE_PATTERN = re.compile(
    r"^\s*(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|REPLACE|MERGE|ATTACH|DETACH)\b",
    re.IGNORECASE | re.MULTILINE,
)

def is_write_query(sql: str) -> bool:
    return bool(WRITE_PATTERN.search(sql))

def execute_sql(sql: str) -> dict:
    """
    Execute a SELECT query against the local SQLite DB.
    Returns {"columns": [...], "rows": [...], "error": None} or {"error": "..."}.
    """
    if is_write_query(sql):
        return {"error": "BLOCKED: Only SELECT queries are allowed. Write/DDL statements are rejected."}

    db_path = Path(DB_PATH)
    if not db_path.exists():
        return {"error": f"Database not found at {DB_PATH}. Run: python seed.py"}

    try:
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        cur = conn.execute(sql)
        rows = cur.fetchall()
        columns = [d[0] for d in cur.description] if cur.description else []
        conn.close()
        return {
            "columns": columns,
            "rows": [list(r) for r in rows],
            "error": None,
        }
    except sqlite3.Error as e:
        return {"error": str(e)}

def format_result(result: dict, max_rows: int = 20) -> str:
    """Render query result as a markdown table string."""
    if result.get("error"):
        return f"SQL Error: {result['error']}"
    cols = result["columns"]
    rows = result["rows"]
    if not rows:
        return "Query returned 0 rows."

    displayed = rows[:max_rows]
    col_widths = [max(len(str(c)), max((len(str(r[i])) for r in displayed), default=0))
                  for i, c in enumerate(cols)]

    def fmt_row(r):
        return "| " + " | ".join(str(r[i]).ljust(col_widths[i]) for i in range(len(cols))) + " |"

    separator = "|-" + "-|-".join("-" * w for w in col_widths) + "-|"
    lines = [fmt_row(cols), separator] + [fmt_row(r) for r in displayed]
    if len(rows) > max_rows:
        lines.append(f"... ({len(rows) - max_rows} more rows truncated)")
    return "\n".join(lines)
