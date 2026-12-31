import sqlite3
import json
from datetime import datetime
from typing import List, Dict, Optional

DB_PATH = "restaurant.db"

DEFAULT_MENU = [
    ("margherita pizza", 299.0, 5, "mains"),
    ("veg burger", 149.0, 3, "mains"),
    ("pasta alfredo", 249.0, 0, "mains"),
    ("cold coffee", 119.0, 10, "drinks"),
    ("garlic bread", 99.0, 2, "sides"),
]

def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db() -> None:
    with _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS menu (
                name TEXT PRIMARY KEY,
                price REAL NOT NULL,
                stock INTEGER NOT NULL,
                category TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                items_json TEXT NOT NULL,
                total_bill REAL NOT NULL,
                status TEXT NOT NULL,
                error_reason TEXT,
                created_at TEXT NOT NULL
            )
        """)
        count = conn.execute("SELECT COUNT(*) FROM menu").fetchone()[0]
        if count == 0:
            conn.executemany(
                "INSERT INTO menu (name, price, stock, category) VALUES (?, ?, ?, ?)",
                DEFAULT_MENU,
            )
        conn.commit()

def get_menu_dict() -> Dict[str, dict]:
    with _connect() as conn:
        rows = conn.execute("SELECT name, price, stock, category FROM menu").fetchall()
        return {
            r["name"]: {"price": r["price"], "stock": r["stock"], "category": r["category"]}
            for r in rows
        }

def get_menu_text() -> str:
    menu = get_menu_dict()
    return "\n".join(
        f"- {name.title()} ({info['category']}) | ₹{info['price']} | Stock: {info['stock']}"
        for name, info in menu.items()
    )

def reserve_stock(items: List[dict]) -> bool:
    """Atomically deducts stock for all items. Returns False and rolls back if any item is short."""
    with _connect() as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
            for item in items:
                cur = conn.execute(
                    "UPDATE menu SET stock = stock - ? WHERE name = ? AND stock >= ?",
                    (item["quantity"], item["name"], item["quantity"]),
                )
                if cur.rowcount == 0:
                    conn.rollback()
                    return False
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            return False

def release_stock(items: List[dict]) -> None:
    """Restores reserved stock if an order is refunded or canceled after reservation."""
    with _connect() as conn:
        for item in items:
            conn.execute(
                "UPDATE menu SET stock = stock + ? WHERE name = ?",
                (item["quantity"], item["name"]),
            )
        conn.commit()

def log_order(items: List[dict], total_bill: float, status: str, error_reason: Optional[str] = None) -> int:
    with _connect() as conn:
        cur = conn.execute(
            "INSERT INTO orders (items_json, total_bill, status, error_reason, created_at) VALUES (?, ?, ?, ?, ?)",
            (json.dumps(items), total_bill, status, error_reason, datetime.now().isoformat(timespec="seconds")),
        )
        conn.commit()
        return cur.lastrowid

def update_order_status(order_id: int, status: str, error_reason: Optional[str] = None) -> None:
    with _connect() as conn:
        conn.execute(
            "UPDATE orders SET status = ?, error_reason = ? WHERE id = ?",
            (status, error_reason, order_id),
        )
        conn.commit()

def get_recent_orders(limit: int = 10) -> List[dict]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT id, items_json, total_bill, status, error_reason, created_at FROM orders ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [
            {
                "id": r["id"],
                "items": json.loads(r["items_json"]),
                "total_bill": r["total_bill"],
                "status": r["status"],
                "error_reason": r["error_reason"],
                "created_at": r["created_at"],
            }
            for r in rows
        ]

# Ensure DB exists as soon as module is imported
init_db()