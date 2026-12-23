"""Passwords, login sessions and user accounts."""
import hashlib
import hmac
import os
import secrets
import sqlite3
import time
from datetime import datetime, timedelta

from .database import connect
from .errors import Conflict, TooManyAttempts, Unauthorized
from .logbook import record
from .schemas import UserCreate

SESSION_HOURS = 8
MAX_FAILURES = 5
LOCK_SECONDS = 300
_failures: dict[str, list[float]] = {}  # recent failed logins per username


def hash_password(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600_000)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_user(user: UserCreate, actor: str = "system") -> dict:
    salt = os.urandom(16)
    try:
        with connect() as conn:
            cur = conn.execute(
                "INSERT INTO users (username, full_name, role, salt, password_hash)"
                " VALUES (?, ?, ?, ?, ?)",
                (user.username, user.full_name, user.role, salt,
                 hash_password(user.password, salt)))
            record(conn, actor, "User created", f"{user.username} ({user.role})")
            return {"user_id": cur.lastrowid, "username": user.username,
                    "full_name": user.full_name, "role": user.role}
    except sqlite3.IntegrityError:
        raise Conflict(f"Username '{user.username}' already exists")


def list_users() -> list[dict]:
    with connect() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT user_id, username, full_name, role FROM users ORDER BY user_id")]


def login(username: str, password: str) -> dict:
    key = username.strip().lower()
    recent = [t for t in _failures.get(key, []) if time.monotonic() - t < LOCK_SECONDS]
    if len(recent) >= MAX_FAILURES:
        raise TooManyAttempts("Too many failed logins. Try again in 5 minutes")
    with connect() as conn:
        user = conn.execute("SELECT * FROM users WHERE username = ?",
                            (username.strip(),)).fetchone()
        # Hash even for unknown users so both cases take similar time.
        given = hash_password(password, user["salt"] if user else b"0" * 16)
        if not user or not hmac.compare_digest(given, user["password_hash"]):
            _failures[key] = recent + [time.monotonic()]
            raise Unauthorized("Wrong username or password")
        _failures.pop(key, None)
        token = secrets.token_urlsafe(32)
        expires = datetime.now() + timedelta(hours=SESSION_HOURS)
        conn.execute("DELETE FROM sessions WHERE expires_at < ?", (datetime.now().isoformat(),))
        conn.execute("INSERT INTO sessions VALUES (?, ?, ?)",
                     (token_hash(token), user["user_id"], expires.isoformat()))
        record(conn, user["username"], "Login", "Signed in")
        return {"token": token, "username": user["username"],
                "full_name": user["full_name"], "role": user["role"]}


def user_for_token(token: str) -> dict:
    with connect() as conn:
        row = conn.execute(
            "SELECT u.username, u.full_name, u.role FROM sessions s"
            " JOIN users u ON u.user_id = s.user_id"
            " WHERE s.token_hash = ? AND s.expires_at > ?",
            (token_hash(token), datetime.now().isoformat())).fetchone()
    if row is None:
        raise Unauthorized("Please sign in again")
    return dict(row)


def logout(token: str) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash(token),))
