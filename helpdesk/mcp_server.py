#!/usr/bin/env python3
"""Minimal MCP stdio server exposing employee leave tools backed by SQLite/Postgres.

Run as: python -m helpdesk.mcp_server

Protocol: MCP JSON-RPC 2.0 over stdio (newline-delimited JSON).
Tools:
  - get_leave_balance(employee_id) -> annual/sick leave totals, used and remaining
  - create_ticket(employee_id, issue) -> creates a mock helpdesk ticket (bonus)
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
from pathlib import Path

# Make project root importable when run as a module/script.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from data.init_db import DB_PATH, init_db  # noqa: E402

EMP_ID_RE = re.compile(r"^E\d{3}$", re.IGNORECASE)


def log(message: str) -> None:
    print(f"[mcp_server] {message}", file=sys.stderr, flush=True)


def get_conn():
    """Return (connection, is_postgres). Uses DATABASE_URL if Postgres, else SQLite."""
    url = os.environ.get("DATABASE_URL", "").strip()
    if url.startswith("postgres"):
        import psycopg  # imported only when Postgres is used

        return psycopg.connect(url), True
    db_path = Path(os.environ.get("HELPDESK_DB", str(DB_PATH)))
    if not db_path.exists():
        init_db(db_path)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn, False


def tool_get_leave_balance(employee_id: str) -> str:
    employee_id = (employee_id or "").strip().upper()
    if not EMP_ID_RE.match(employee_id):
        return f"Invalid employee ID '{employee_id}'. Use the format E102."
    conn, is_pg = get_conn()
    try:
        ph = "%s" if is_pg else "?"
        cur = conn.cursor()
        cur.execute(
            "SELECT e.employee_id, e.name, e.department, e.work_mode, "
            "lb.annual_total, lb.annual_used, lb.sick_total, lb.sick_used "
            "FROM employees e JOIN leave_balances lb ON e.employee_id = lb.employee_id "
            f"WHERE e.employee_id = {ph}",
            (employee_id,),
        )
        row = cur.fetchone()
        if not row:
            return f"No employee found for ID {employee_id}."
        if is_pg:
            keys = ["employee_id", "name", "department", "work_mode",
                    "annual_total", "annual_used", "sick_total", "sick_used"]
            row = dict(zip(keys, row))
        annual_left = int(row["annual_total"]) - int(row["annual_used"])
        sick_left = int(row["sick_total"]) - int(row["sick_used"])
        return (
            f"Employee {row['employee_id']} ({row['name']}, {row['department']}): "
            f"annual leave remaining = {annual_left} days "
            f"({row['annual_total']} total, {row['annual_used']} used); "
            f"sick leave remaining = {sick_left} days "
            f"({row['sick_total']} total, {row['sick_used']} used); "
            f"work mode = {row['work_mode']}."
        )
    finally:
        conn.close()


def tool_create_ticket(employee_id: str, issue: str) -> str:
    employee_id = (employee_id or "").strip().upper()
    issue = (issue or "").strip()
    if not EMP_ID_RE.match(employee_id):
        return f"Invalid employee ID '{employee_id}'. Use the format E102."
    if len(issue) < 3:
        return "Please describe the issue in a few words."
    conn, is_pg = get_conn()
    try:
        ph = "%s" if is_pg else "?"
        cur = conn.cursor()
        cur.execute(f"SELECT employee_id FROM employees WHERE employee_id = {ph}", (employee_id,))
        if not cur.fetchone():
            return f"No employee found for ID {employee_id}."
        if is_pg:
            cur.execute(
                f"INSERT INTO tickets (employee_id, issue) VALUES ({ph}, {ph}) RETURNING id",
                (employee_id, issue),
            )
            ticket_id = cur.fetchone()[0]
        else:
            cur.execute(
                f"INSERT INTO tickets (employee_id, issue) VALUES ({ph}, {ph})",
                (employee_id, issue),
            )
            ticket_id = cur.lastrowid
        conn.commit()
        return f"Created helpdesk ticket #{ticket_id} for {employee_id}: {issue} (status=open)."
    finally:
        conn.close()


TOOLS = [
    {
        "name": "get_leave_balance",
        "description": "Get an employee's annual and sick leave total, used and remaining days.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "employee_id": {"type": "string", "description": "Employee ID, e.g. E102"},
            },
            "required": ["employee_id"],
        },
    },
    {
        "name": "create_ticket",
        "description": "Create a mock HR/IT helpdesk ticket for an employee.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "employee_id": {"type": "string", "description": "Employee ID, e.g. E102"},
                "issue": {"type": "string", "description": "Short description of the issue"},
            },
            "required": ["employee_id", "issue"],
        },
    },
]


def call_tool(name: str, arguments: dict) -> tuple[str, bool]:
    try:
        if name == "get_leave_balance":
            return tool_get_leave_balance(arguments.get("employee_id", "")), False
        if name == "create_ticket":
            return tool_create_ticket(arguments.get("employee_id", ""), arguments.get("issue", "")), False
        return f"Unknown tool: {name}", True
    except Exception as exc:  # noqa: BLE001
        return f"Tool error: {exc}", True


def handle_request(req: dict) -> dict | None:
    method = req.get("method")
    req_id = req.get("id")
    params = req.get("params") or {}

    # Notifications have no id and get no response.
    if req_id is None:
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": params.get("protocolVersion", "2024-11-05"),
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "helpdesk-mcp", "version": "0.1.0"},
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        name = params.get("name", "")
        arguments = params.get("arguments") or {}
        text, is_error = call_tool(name, arguments)
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {"content": [{"type": "text", "text": text}], "isError": is_error},
        }
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main() -> int:
    log("started")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception as exc:  # noqa: BLE001
            resp = {"jsonrpc": "2.0", "id": None,
                    "error": {"code": -32700, "message": f"Parse error: {exc}"}}
            print(json.dumps(resp), flush=True)
            continue
        resp = handle_request(req)
        if resp is not None:
            print(json.dumps(resp), flush=True)
    log("stdin closed - exiting")
    return 0


if __name__ == "__main__":
    sys.exit(main())
