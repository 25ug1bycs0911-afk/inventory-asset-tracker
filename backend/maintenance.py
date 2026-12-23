"""Maintenance tickets."""
import sqlite3
from datetime import date

from .crud import _get_asset
from .database import connect
from .errors import Conflict, NotFound
from .logbook import record

QUERY = """
SELECT t.*, a.asset_name, a.serial_number
FROM maintenance_tickets t JOIN assets a ON a.asset_id = t.asset_id
"""


def _get(conn, ticket_id: int) -> dict:
    row = conn.execute(QUERY + " WHERE t.ticket_id = ?", (ticket_id,)).fetchone()
    if row is None:
        raise NotFound(f"Ticket {ticket_id} not found")
    return dict(row)


def list_tickets() -> list[dict]:
    with connect() as conn:
        return [dict(r) for r in conn.execute(QUERY + " ORDER BY t.ticket_id DESC")]


def open_ticket(asset_id: int, issue: str, actor: str) -> dict:
    try:
        with connect() as conn:
            _get_asset(conn, asset_id)
            cur = conn.execute(
                "INSERT INTO maintenance_tickets (asset_id, issue, reported_by, opened_date)"
                " VALUES (?, ?, ?, ?)", (asset_id, issue, actor, date.today().isoformat()))
            record(conn, actor, "Fault reported", f"Asset #{asset_id}: {issue}")
            return _get(conn, cur.lastrowid)
    except sqlite3.IntegrityError:
        raise Conflict("This asset already has an open ticket")


def start_repair(ticket_id: int, actor: str) -> dict:
    with connect() as conn:
        if _get(conn, ticket_id)["status"] != "Open":
            raise Conflict("Only an open ticket can be sent for repair")
        conn.execute("UPDATE maintenance_tickets SET status = 'In Repair' WHERE ticket_id = ?",
                     (ticket_id,))
        record(conn, actor, "Sent for repair", f"Ticket #{ticket_id}")
        return _get(conn, ticket_id)


def close_ticket(ticket_id: int, resolution: str, condition: str, actor: str) -> dict:
    with connect() as conn:
        ticket = _get(conn, ticket_id)
        if ticket["status"] == "Closed":
            raise Conflict("This ticket is already closed")
        conn.execute(
            "UPDATE maintenance_tickets SET status = 'Closed', resolution = ?, closed_date = ?"
            " WHERE ticket_id = ?", (resolution, date.today().isoformat(), ticket_id))
        conn.execute("UPDATE assets SET condition = ? WHERE asset_id = ?",
                     (condition, ticket["asset_id"]))
        record(conn, actor, "Ticket closed", f"Ticket #{ticket_id}: {resolution} ({condition})")
        return _get(conn, ticket_id)
