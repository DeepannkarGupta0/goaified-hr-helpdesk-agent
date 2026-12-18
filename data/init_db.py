#!/usr/bin/env python3
"""Create and seed the local SQLite helpdesk database (learning/demo data)."""
from __future__ import annotations

import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(__file__).resolve().parent / "helpdesk.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS employees (
    employee_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    department TEXT NOT NULL,
    manager_id TEXT,
    work_mode TEXT NOT NULL DEFAULT 'office'
);
CREATE TABLE IF NOT EXISTS leave_balances (
    employee_id TEXT PRIMARY KEY REFERENCES employees(employee_id),
    annual_total INTEGER NOT NULL,
    annual_used INTEGER NOT NULL,
    sick_total INTEGER NOT NULL,
    sick_used INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id TEXT NOT NULL,
    issue TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""

EMPLOYEES = [
    ("E101", "Asha Rao", "Engineering", "E110", "hybrid"),
    ("E102", "Rahul Mehta", "Product", "E110", "hybrid"),
    ("E103", "Neha Singh", "Design", "E110", "office"),
    ("E104", "Vikram Patel", "Sales", "E111", "remote"),
    ("E105", "Priya Sharma", "Finance", "E111", "office"),
    ("E110", "Arjun Verma", "Engineering", "E111", "hybrid"),
    ("E111", "Meera Iyer", "Operations", None, "office"),
]
BALANCES = [
    ("E101", 24, 6, 10, 2),
    ("E102", 24, 9, 10, 1),
    ("E103", 24, 12, 10, 0),
    ("E104", 24, 14, 10, 3),
    ("E105", 24, 4, 10, 0),
    ("E110", 24, 8, 10, 0),
    ("E111", 24, 2, 10, 0),
]


def init_db(db_path: Path | str = DB_PATH) -> Path:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(SCHEMA)
        conn.executemany(
            "INSERT OR REPLACE INTO employees (employee_id, name, department, manager_id, work_mode) VALUES (?, ?, ?, ?, ?)",
            EMPLOYEES,
        )
        conn.executemany(
            "INSERT OR REPLACE INTO leave_balances (employee_id, annual_total, annual_used, sick_total, sick_used) VALUES (?, ?, ?, ?, ?)",
            BALANCES,
        )
        conn.commit()
    finally:
        conn.close()
    return db_path


if __name__ == "__main__":
    print(f"Seeded SQLite DB at {init_db()}")
