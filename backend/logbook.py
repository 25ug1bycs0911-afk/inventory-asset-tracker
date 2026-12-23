"""Activity log: who changed what, and when."""
from .database import connect


def record(conn, username: str, action: str, details: str) -> None:
    """Write inside the caller's transaction, so the change and its log succeed together."""
    conn.execute("INSERT INTO activity_log (username, action, details) VALUES (?, ?, ?)",
                 (username, action, details))


def recent(limit: int = 200) -> list[dict]:
    with connect() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM activity_log ORDER BY log_id DESC LIMIT ?", (limit,))]
