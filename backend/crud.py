"""Business logic and SQL queries."""
import sqlite3

from .database import NOT_ALLOCATABLE, connect
from .errors import Conflict, NotFound
from .logbook import record
from .schemas import AllocationCreate, Asset


# Every asset with its current holder and a derived status.
ASSET_QUERY = f"""
SELECT a.*,
       al.allocation_id, al.assigned_to, al.assigned_date,
       EXISTS (SELECT 1 FROM maintenance_tickets t
               WHERE t.asset_id = a.asset_id AND t.status != 'Closed') AS open_ticket,
       CASE
           WHEN al.allocation_id IS NOT NULL THEN 'Allocated'
           WHEN a.condition IN ({",".join(f"'{c}'" for c in NOT_ALLOCATABLE)}) THEN 'Unavailable'
           WHEN EXISTS (SELECT 1 FROM maintenance_tickets t
                        WHERE t.asset_id = a.asset_id AND t.status != 'Closed') THEN 'Unavailable'
           ELSE 'Available'
       END AS status
FROM assets a
LEFT JOIN allocations al ON al.asset_id = a.asset_id AND al.return_date IS NULL
"""


def _get_asset(conn, asset_id: int) -> dict:
    row = conn.execute(ASSET_QUERY + " WHERE a.asset_id = ?", (asset_id,)).fetchone()
    if row is None:
        raise NotFound(f"Asset {asset_id} not found")
    return dict(row)


def get_asset(asset_id: int) -> dict:
    with connect() as conn:
        return _get_asset(conn, asset_id)


def list_assets(name: str = "", category: str = "", status: str = "") -> list[dict]:
    sql = f"SELECT * FROM ({ASSET_QUERY}) WHERE 1=1"
    params: list[str] = []
    if name.strip():
        # instr() treats % and _ as ordinary characters, unlike LIKE.
        sql += " AND instr(lower(asset_name), lower(?)) > 0"
        params.append(name.strip())
    if category:
        sql += " AND category = ?"
        params.append(category)
    if status:
        sql += " AND status = ?"
        params.append(status)
    with connect() as conn:
        return [dict(r) for r in conn.execute(sql + " ORDER BY asset_id", params)]


def _asset_values(asset: Asset) -> tuple:
    return (asset.asset_name, asset.category, asset.serial_number,
            asset.purchase_date.isoformat(), asset.condition, asset.location)


def create_asset(asset: Asset, actor: str = "system") -> dict:
    try:
        with connect() as conn:
            cur = conn.execute(
                "INSERT INTO assets (asset_name, category, serial_number, purchase_date,"
                " condition, location) VALUES (?, ?, ?, ?, ?, ?)",
                _asset_values(asset),
            )
            record(conn, actor, "Asset added", f"#{cur.lastrowid} {asset.asset_name}")
            return _get_asset(conn, cur.lastrowid)
    except sqlite3.IntegrityError:
        raise Conflict(f"Serial number '{asset.serial_number}' already exists")


def update_asset(asset_id: int, asset: Asset, actor: str = "system") -> dict:
    try:
        with connect() as conn:
            _get_asset(conn, asset_id)
            first = conn.execute(
                "SELECT MIN(assigned_date) FROM allocations WHERE asset_id = ?", (asset_id,)
            ).fetchone()[0]
            if first and asset.purchase_date.isoformat() > first:
                raise Conflict(f"Purchase date cannot be after the first allocation ({first})")
            conn.execute(
                "UPDATE assets SET asset_name = ?, category = ?, serial_number = ?,"
                " purchase_date = ?, condition = ?, location = ? WHERE asset_id = ?",
                _asset_values(asset) + (asset_id,),
            )
            record(conn, actor, "Asset edited", f"#{asset_id} {asset.asset_name}")
            return _get_asset(conn, asset_id)
    except sqlite3.IntegrityError:
        raise Conflict(f"Serial number '{asset.serial_number}' already exists")


def update_condition(asset_id: int, condition: str, actor: str = "system") -> dict:
    with connect() as conn:
        _get_asset(conn, asset_id)
        conn.execute("UPDATE assets SET condition = ? WHERE asset_id = ?", (condition, asset_id))
        record(conn, actor, "Condition updated", f"#{asset_id}: {condition}")
        return _get_asset(conn, asset_id)


def delete_asset(asset_id: int, actor: str = "system") -> None:
    with connect() as conn:
        asset = _get_asset(conn, asset_id)
        if conn.execute("SELECT 1 FROM maintenance_tickets WHERE asset_id = ? LIMIT 1",
                        (asset_id,)).fetchone():
            raise Conflict("Asset has maintenance history. Set its condition to Retired instead")
        used = conn.execute(
            "SELECT 1 FROM allocations WHERE asset_id = ? LIMIT 1", (asset_id,)
        ).fetchone()
        if used:
            raise Conflict("Asset has allocation history. Set its condition to Retired instead")
        conn.execute("DELETE FROM assets WHERE asset_id = ?", (asset_id,))
        record(conn, actor, "Asset deleted", f"#{asset_id} {asset['asset_name']}")


ALLOCATION_QUERY = """
SELECT al.*, a.asset_name, a.serial_number, a.category
FROM allocations al JOIN assets a ON a.asset_id = al.asset_id
"""


def list_allocations(open_only: bool = False) -> list[dict]:
    sql = ALLOCATION_QUERY
    if open_only:
        sql += " WHERE al.return_date IS NULL"
    with connect() as conn:
        return [dict(r) for r in conn.execute(sql + " ORDER BY al.allocation_id DESC")]


def allocate(data: AllocationCreate, actor: str = "system") -> dict:
    try:
        with connect() as conn:
            asset = _get_asset(conn, data.asset_id)
            if asset["status"] == "Allocated":
                raise Conflict(f"Asset is already allocated to {asset['assigned_to']}")
            if asset["open_ticket"]:
                raise Conflict("Asset cannot be allocated: it has an open maintenance ticket")
            if asset["status"] == "Unavailable":
                raise Conflict(f"Asset cannot be allocated: condition is {asset['condition']}")
            assigned = data.assigned_date.isoformat()
            if assigned < asset["purchase_date"]:
                raise Conflict("Assigned date cannot be before the purchase date")
            last_return = conn.execute(
                "SELECT MAX(return_date) FROM allocations WHERE asset_id = ?", (data.asset_id,)
            ).fetchone()[0]
            if last_return and assigned < last_return:
                raise Conflict(f"Assigned date cannot be before the last return ({last_return})")
            cur = conn.execute(
                "INSERT INTO allocations (asset_id, assigned_to, assigned_date) VALUES (?, ?, ?)",
                (data.asset_id, data.assigned_to, assigned),
            )
            record(conn, actor, "Asset allocated", f"#{data.asset_id} to {data.assigned_to}")
            row = conn.execute(
                ALLOCATION_QUERY + " WHERE al.allocation_id = ?", (cur.lastrowid,)
            ).fetchone()
            return dict(row)
    except sqlite3.IntegrityError:
        raise Conflict("Asset is already allocated")


def record_return(allocation_id: int, return_date: str, actor: str = "system") -> dict:
    with connect() as conn:
        query = ALLOCATION_QUERY + " WHERE al.allocation_id = ?"
        row = conn.execute(query, (allocation_id,)).fetchone()
        if row is None:
            raise NotFound(f"Allocation {allocation_id} not found")
        if row["return_date"]:
            raise Conflict("This asset has already been returned")
        if return_date < row["assigned_date"]:
            raise Conflict("Return date cannot be before the assigned date")
        conn.execute(
            "UPDATE allocations SET return_date = ? WHERE allocation_id = ?",
            (return_date, allocation_id),
        )
        record(conn, actor, "Asset returned",
               f"#{row['asset_id']} from {row['assigned_to']}")
        return dict(conn.execute(query, (allocation_id,)).fetchone())
