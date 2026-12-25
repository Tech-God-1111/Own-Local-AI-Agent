"""Persistent multi-user identity and session storage for OWN-JARVIS.

Passwords use PBKDF2-HMAC-SHA256 with per-password random salts. Session
bearer tokens are random and only their SHA-256 digests are stored.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import time
from pathlib import Path
from contextlib import contextmanager
from typing import Any

_PASSWORD_ROUNDS = 600_000
_SESSION_TTL = 12 * 60 * 60
_USERNAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{2,31}$")


class IdentityError(Exception):
    """Base error for identity operations."""


class AuthenticationError(IdentityError):
    """Credentials or session are invalid."""


class AuthorizationError(IdentityError):
    """The authenticated profile lacks permission."""


class ValidationError(IdentityError):
    """A profile field is invalid."""


def _connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


@contextmanager
def _database(path: Path):
    conn = _connect(path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _password_hash(password: str, salt: bytes | None = None) -> tuple[bytes, bytes]:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PASSWORD_ROUNDS)
    return salt, digest


class IdentityStore:
    """SQLite-backed profiles and opaque bearer sessions."""

    def __init__(self, database: str | Path, bootstrap_file: str | Path):
        self.database = Path(database)
        self.bootstrap_file = Path(bootstrap_file)
        self._initialize()

    def _initialize(self) -> None:
        with _database(self.database) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS profiles (
                    id TEXT PRIMARY KEY,
                    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    display_name TEXT NOT NULL,
                    password_salt BLOB NOT NULL,
                    password_hash BLOB NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('owner','user')),
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY,
                    profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                    created_at REAL NOT NULL,
                    expires_at REAL NOT NULL,
                    revoked_at REAL
                );
                CREATE INDEX IF NOT EXISTS idx_sessions_profile ON sessions(profile_id);
                CREATE TABLE IF NOT EXISTS identity_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
            """)
            count = db.execute("SELECT COUNT(*) FROM profiles").fetchone()[0]
            if count == 0:
                row = db.execute(
                    "SELECT value FROM identity_meta WHERE key='bootstrap_hash'"
                ).fetchone()
                if row is None or not self.bootstrap_file.exists():
                    # Recover safely if the unconsumed setup secret was deleted.
                    setup_key = secrets.token_urlsafe(24)
                    digest = hashlib.sha256(setup_key.encode()).hexdigest()
                    db.execute(
                        """INSERT INTO identity_meta(key,value) VALUES('bootstrap_hash',?)
                           ON CONFLICT(key) DO UPDATE SET value=excluded.value""",
                        (digest,),
                    )
                    self.bootstrap_file.parent.mkdir(parents=True, exist_ok=True)
                    self.bootstrap_file.write_text(setup_key, encoding="utf-8")
                    try:
                        os.chmod(self.bootstrap_file, 0o600)
                    except OSError:
                        pass
            else:
                # A crash after setup may leave the one-time file behind.
                self.bootstrap_file.unlink(missing_ok=True)

    @property
    def needs_setup(self) -> bool:
        with _database(self.database) as db:
            return db.execute("SELECT COUNT(*) FROM profiles").fetchone()[0] == 0

    def setup_owner(self, setup_key: str, username: str, password: str,
                    display_name: str = "") -> dict[str, Any]:
        self._validate_profile(username, password, display_name)
        with _database(self.database) as db:
            row = db.execute(
                "SELECT value FROM identity_meta WHERE key='bootstrap_hash'"
            ).fetchone()
            supplied = hashlib.sha256(setup_key.encode()).hexdigest()
            if row is None or not hmac.compare_digest(row["value"], supplied):
                raise AuthenticationError("Invalid setup key")
            if db.execute("SELECT COUNT(*) FROM profiles").fetchone()[0]:
                raise AuthorizationError("Initial setup has already been completed")
            profile = self._insert_profile(db, username, password, display_name, "owner")
            db.execute("DELETE FROM identity_meta WHERE key='bootstrap_hash'")
        try:
            self.bootstrap_file.unlink(missing_ok=True)
        except OSError:
            pass
        return profile

    @staticmethod
    def _validate_profile(username: str, password: str, display_name: str) -> None:
        if not _USERNAME_RE.fullmatch(username.strip()):
            raise ValidationError("Username must be 3-32 characters: letters, numbers, ., _ or -")
        if len(password) < 12 or len(password) > 256:
            raise ValidationError("Password must contain 12-256 characters")
        if display_name and len(display_name.strip()) > 64:
            raise ValidationError("Display name must be 64 characters or fewer")

    @staticmethod
    def _insert_profile(db: sqlite3.Connection, username: str, password: str,
                        display_name: str, role: str) -> dict[str, Any]:
        salt, digest = _password_hash(password)
        profile_id = secrets.token_urlsafe(18)
        shown = display_name.strip() or username.strip()
        db.execute(
            """INSERT INTO profiles
               (id,username,display_name,password_salt,password_hash,role,created_at)
               VALUES(?,?,?,?,?,?,?)""",
            (profile_id, username.strip(), shown, salt, digest, role, time.time()),
        )
        return {"id": profile_id, "username": username.strip(),
                "display_name": shown, "role": role}

    def create_profile(self, actor: dict[str, Any], username: str, password: str,
                       display_name: str = "") -> dict[str, Any]:
        if actor.get("role") != "owner":
            raise AuthorizationError("Only the owner can create profiles")
        self._validate_profile(username, password, display_name)
        with _database(self.database) as db:
            return self._insert_profile(db, username, password, display_name, "user")

    def login(self, username: str, password: str) -> tuple[str, dict[str, Any]]:
        with _database(self.database) as db:
            row = db.execute(
                "SELECT * FROM profiles WHERE username=? COLLATE NOCASE AND active=1",
                (username.strip(),),
            ).fetchone()
            if row is None:
                # Keep missing-user and wrong-password paths similarly expensive.
                _password_hash(password, b"jarvis-dummy-salt")
                raise AuthenticationError("Invalid username or password")
            candidate = hashlib.pbkdf2_hmac(
                "sha256", password.encode("utf-8"), row["password_salt"], _PASSWORD_ROUNDS
            )
            if not hmac.compare_digest(candidate, row["password_hash"]):
                raise AuthenticationError("Invalid username or password")
            token = secrets.token_urlsafe(32)
            now = time.time()
            db.execute(
                "INSERT INTO sessions(token_hash,profile_id,created_at,expires_at) VALUES(?,?,?,?)",
                (hashlib.sha256(token.encode()).hexdigest(), row["id"], now, now + _SESSION_TTL),
            )
            profile = {"id": row["id"], "username": row["username"],
                       "display_name": row["display_name"], "role": row["role"]}
            return token, profile

    def authenticate(self, token: str) -> dict[str, Any] | None:
        if not token or len(token) > 256:
            return None
        digest = hashlib.sha256(token.encode()).hexdigest()
        now = time.time()
        with _database(self.database) as db:
            row = db.execute(
                """SELECT p.id,p.username,p.display_name,p.role
                   FROM sessions s JOIN profiles p ON p.id=s.profile_id
                   WHERE s.token_hash=? AND s.revoked_at IS NULL
                     AND s.expires_at>? AND p.active=1""",
                (digest, now),
            ).fetchone()
            return dict(row) if row else None

    def logout(self, token: str) -> bool:
        digest = hashlib.sha256(token.encode()).hexdigest()
        with _database(self.database) as db:
            cur = db.execute(
                "UPDATE sessions SET revoked_at=? WHERE token_hash=? AND revoked_at IS NULL",
                (time.time(), digest),
            )
            return cur.rowcount > 0

    def revoke_profile_sessions(self, actor: dict[str, Any], profile_id: str) -> int:
        if actor.get("role") != "owner":
            raise AuthorizationError("Only the owner can revoke another profile's sessions")
        with _database(self.database) as db:
            cur = db.execute(
                "UPDATE sessions SET revoked_at=? WHERE profile_id=? AND revoked_at IS NULL",
                (time.time(), profile_id),
            )
            return cur.rowcount

    def list_profiles(self, actor: dict[str, Any]) -> list[dict[str, Any]]:
        if actor.get("role") != "owner":
            raise AuthorizationError("Only the owner can list profiles")
        with _database(self.database) as db:
            rows = db.execute(
                "SELECT id,username,display_name,role,active,created_at FROM profiles ORDER BY created_at"
            ).fetchall()
            return [dict(row) for row in rows]

    def set_profile_active(self, actor: dict[str, Any], profile_id: str,
                           active: bool) -> None:
        if actor.get("role") != "owner":
            raise AuthorizationError("Only the owner can manage profiles")
        with _database(self.database) as db:
            cur = db.execute("UPDATE profiles SET active=? WHERE id=? AND role!='owner'",
                             (1 if active else 0, profile_id))
            if cur.rowcount == 0:
                raise ValidationError("Profile not found or cannot be disabled")
            if not active:
                db.execute(
                    "UPDATE sessions SET revoked_at=? WHERE profile_id=? AND revoked_at IS NULL",
                    (time.time(), profile_id),
                )
