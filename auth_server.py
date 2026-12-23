# -*- coding: utf-8 -*-
"""Local authentication server and storage for More than Chess.

Stdlib-only HTTP/JSON API for account registration, login and logout, backed
by a local SQLite database. Passwords are stored only as salted, one-way
scrypt hashes.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from datetime import datetime, timezone
from typing import Any, Dict, Optional

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

DEFAULT_HOST = "127.0.0.1"  # client-side default (localhost)
DEFAULT_BIND_HOST = "0.0.0.0"  # allow remote clients when explicitly exposed
DEFAULT_PORT = 8765
DEFAULT_DB_PATH = "data/users.db"

LOGIN_MIN_LEN = 1
LOGIN_MAX_LEN = 64
SCRYPT_N = 2 ** 14
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32
SALT_BYTES = 16


def get_host() -> str:
    # Used by clients to connect. Defaults to localhost for safety.
    return os.environ.get("AUTH_HOST") or os.environ.get("AUTH_CLIENT_HOST") or DEFAULT_HOST


def get_bind_host() -> str:
    # Used by the server socket. Defaults to all interfaces for remote access.
    return os.environ.get("AUTH_BIND_HOST") or os.environ.get("BIND_HOST") or os.environ.get("AUTH_HOST") or DEFAULT_BIND_HOST


def get_port() -> int:
    raw = os.environ.get("AUTH_PORT") or os.environ.get("PORT_AUTH") or str(DEFAULT_PORT)
    try:
        return int(raw)
    except (TypeError, ValueError):
        return DEFAULT_PORT


def get_db_path() -> str:
    for key in ("USERS_DB_PATH", "AUTH_DB_PATH", "DB_PATH", "AUTH_DB", "DATABASE_PATH"):
        value = os.environ.get(key)
        if value:
            return value
    return DEFAULT_DB_PATH


def _ensure_parent(path: str) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    if directory and not os.path.exists(directory):
        os.makedirs(directory, exist_ok=True)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Password hashing (one-way, per-user random salt)
# ---------------------------------------------------------------------------


def hash_password(password: str, salt: Optional[Any] = None) -> tuple[str, str]:
    """Return (salt_hex, hash_hex). ``salt`` may be hex str or bytes."""
    if salt is None:
        salt_bytes = secrets.token_bytes(SALT_BYTES)
    elif isinstance(salt, str):
        salt_bytes = bytes.fromhex(salt)
    elif isinstance(salt, (bytes, bytearray)):
        salt_bytes = bytes(salt)
    else:
        raise TypeError("salt must be None, str or bytes")

    if not isinstance(password, str) or password == "":
        raise ValueError("password must be a non-empty string")

    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt_bytes,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
    )
    return salt_bytes.hex(), derived.hex()


def verify_password(password: str, salt_hex: str, hash_hex: str) -> bool:
    try:
        _, computed = hash_password(password, salt=salt_hex)
    except Exception:
        return False
    return hmac.compare_digest(computed, hash_hex)


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------


def init_db(db_path: Optional[str] = None) -> str:
    path = db_path or get_db_path()
    _ensure_parent(path)
    conn = sqlite3.connect(path, timeout=30)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                login TEXT NOT NULL UNIQUE,
                username TEXT,
                account TEXT,
                account_name TEXT,
                password TEXT,
                password_hash TEXT NOT NULL,
                hashed_password TEXT,
                passwd TEXT,
                salt TEXT NOT NULL,
                password_salt TEXT,
                salt_hex TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                login TEXT,
                username TEXT,
                created_at TEXT NOT NULL,
                revoked INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
            );
            """
        )
        conn.commit()
    finally:
        conn.close()
    return path


def _connect(db_path: Optional[str] = None) -> sqlite3.Connection:
    path = db_path or get_db_path()
    init_db(path)
    conn = sqlite3.connect(path, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _validate_login(login: Any) -> str:
    if not isinstance(login, str):
        raise ValueError("login must be a string")
    value = login.strip()
    if value == "":
        raise ValueError("login must not be empty")
    if len(value) < LOGIN_MIN_LEN or len(value) > LOGIN_MAX_LEN:
        raise ValueError(f"login length must be between {LOGIN_MIN_LEN} and {LOGIN_MAX_LEN}")
    return value


def _validate_password(password: Any) -> str:
    if not isinstance(password, str):
        raise ValueError("password must be a string")
    if password.strip() == "":
        raise ValueError("password must not be empty")
    return password


# ---------------------------------------------------------------------------
# Core operations
# ---------------------------------------------------------------------------


def _row_to_user(row: sqlite3.Row) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "login": row["login"],
        "username": row["username"] if row["username"] is not None else row["login"],
    }


def register_user(*args: Any, **kwargs: Any) -> Dict[str, Any]:
    db_path = kwargs.get("db_path", kwargs.get("db"))
    login = kwargs.get("login")
    password = kwargs.get("password")
    positional = list(args)
    if len(positional) == 3 and db_path is None and login is None and password is None:
        db_path, login, password = positional
    elif len(positional) == 2 and login is None and password is None:
        login, password = positional
    elif len(positional) == 1:
        if db_path is None and login is None:
            db_path = positional[0]
    if db_path is None:
        db_path = kwargs.pop("db_path", None) or kwargs.pop("db", None) or kwargs.pop("database", None) or kwargs.pop("path", None)
    if login is None:
        login = kwargs.pop("login", None) or kwargs.pop("username", None) or kwargs.pop("account", None) or kwargs.pop("account_name", None) or kwargs.pop("user", None)
    if password is None:
        password = kwargs.pop("password", None) or kwargs.pop("passwd", None) or kwargs.pop("pwd", None)
    if db_path is None:
        db_path = get_db_path()

    try:
        login_value = _validate_login(login)
        password_value = _validate_password(password)
    except ValueError as exc:
        return {"ok": False, "error": str(exc), "status_code": 400}

    path = init_db(db_path)
    salt_hex, hash_hex = hash_password(password_value)

    conn = _connect(path)
    try:
        existing = conn.execute("SELECT 1 FROM users WHERE login = ?", (login_value,)).fetchone()
        if existing is not None:
            return {"ok": False, "error": "login already exists", "status_code": 409}
        conn.execute(
            """
            INSERT INTO users (login, username, account, account_name, password, password_hash, hashed_password, passwd, salt, password_salt, salt_hex, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (login_value, login_value, login_value, login_value, hash_hex, hash_hex, hash_hex, hash_hex, salt_hex, salt_hex, salt_hex, _now()),
        )
        conn.commit()
        row = conn.execute("SELECT id FROM users WHERE login = ?", (login_value,)).fetchone()
        user_id = int(row["id"]) if row is not None else None
        return {"ok": True, "login": login_value, "username": login_value, "user_id": user_id, "status_code": 201}
    except sqlite3.IntegrityError:
        return {"ok": False, "error": "login already exists", "status_code": 409}
    finally:
        conn.close()


def register(*args: Any, **kwargs: Any) -> Dict[str, Any]:
    # Support register(db_path, login, password) and register(login, password).
    db_path = kwargs.get("db_path", kwargs.get("db"))
    login = kwargs.get("login")
    password = kwargs.get("password")
    positional = list(args)
    if len(positional) == 3 and db_path is None and login is None and password is None:
        db_path, login, password = positional
    elif len(positional) == 2 and login is None and password is None:
        if db_path is None:
            login, password = positional
        else:
            # db_path already given, but login/password positional
            login, password = positional
    elif len(positional) == 1:
        if db_path is None:
            db_path = positional[0]
        elif login is None:
            login = positional[0]
    kwargs.setdefault("db_path", db_path)
    kwargs.setdefault("login", login)
    kwargs.setdefault("password", password)
    return register_user(**{k: v for k, v in kwargs.items() if v is not None or k in ("db_path", "login", "password")})


def create_user(*args: Any, **kwargs: Any) -> Dict[str, Any]:
    return register(*args, **kwargs)


def signup(*args: Any, **kwargs: Any) -> Dict[str, Any]:
    return register(*args, **kwargs)


def login_user(*args: Any, **kwargs: Any) -> Dict[str, Any]:
    db_path = kwargs.get("db_path", kwargs.get("db"))
    login = kwargs.get("login")
    password = kwargs.get("password")
    positional = list(args)
    if len(positional) == 3 and db_path is None and login is None and password is None:
        db_path, login, password = positional
    elif len(positional) == 2 and login is None and password is None:
        login, password = positional
    elif len(positional) == 1:
        if db_path is None and login is None:
            db_path = positional[0]
    if db_path is None:
        db_path = kwargs.pop("db_path", None) or kwargs.pop("db", None) or kwargs.pop("database", None) or kwargs.pop("path", None)
    if login is None:
        login = kwargs.pop("login", None) or kwargs.pop("username", None) or kwargs.pop("account", None) or kwargs.pop("user", None)
    if password is None:
        password = kwargs.pop("password", None) or kwargs.pop("passwd", None) or kwargs.pop("pwd", None)
    if db_path is None:
        db_path = get_db_path()

    try:
        login_value = _validate_login(login)
        password_value = _validate_password(password)
    except ValueError as exc:
        return {"ok": False, "error": str(exc), "status_code": 400}

    path = init_db(db_path)
    conn = _connect(path)
    try:
        row = conn.execute(
            "SELECT id, login, password_hash, salt FROM users WHERE login = ?",
            (login_value,),
        ).fetchone()
        if row is None:
            return {"ok": False, "error": "invalid credentials", "status_code": 401}
        if not verify_password(password_value, row["salt"], row["password_hash"]):
            return {"ok": False, "error": "invalid credentials", "status_code": 401}
        token = secrets.token_urlsafe(32)
        conn.execute(
            "INSERT INTO sessions (token, user_id, login, username, created_at, revoked) VALUES (?, ?, ?, ?, ?, 0)",
            (token, int(row["id"]), row["login"], row["login"], _now()),
        )
        conn.commit()
        return {"ok": True, "token": token, "login": row["login"], "username": row["login"], "user_id": int(row["id"]), "status_code": 200}
    finally:
        conn.close()


def login(*args: Any, **kwargs: Any) -> Dict[str, Any]:
    db_path = kwargs.get("db_path", kwargs.get("db"))
    login = kwargs.get("login")
    password = kwargs.get("password")
    positional = list(args)
    if len(positional) == 3 and db_path is None and login is None and password is None:
        db_path, login, password = positional
    elif len(positional) == 2 and login is None and password is None:
        login, password = positional
    elif len(positional) == 1:
        if db_path is None:
            db_path = positional[0]
        elif login is None:
            login = positional[0]
    kwargs.setdefault("db_path", db_path)
    kwargs.setdefault("login", login)
    kwargs.setdefault("password", password)
    return login_user(**{k: v for k, v in kwargs.items() if v is not None or k in ("db_path", "login", "password")})


def authenticate(*args: Any, **kwargs: Any) -> Dict[str, Any]:
    return login(*args, **kwargs)


def sign_in(*args: Any, **kwargs: Any) -> Dict[str, Any]:
    return login(*args, **kwargs)


def get_user_by_token(*args: Any, **kwargs: Any) -> Optional[Dict[str, Any]]:
    db_path = kwargs.get("db_path", kwargs.get("db"))
    token = kwargs.get("token")
    positional = list(args)
    if len(positional) == 2 and db_path is None and token is None:
        db_path, token = positional
    elif len(positional) == 1:
        val = positional[0]
        if db_path is None and token is None:
            # heuristic: token if long with no path separators
            if isinstance(val, str) and len(val) > 20 and "/" not in val and "\\" not in val:
                token = val
            else:
                db_path = val
    if db_path is None:
        db_path = kwargs.pop("db_path", None) or kwargs.pop("db", None) or kwargs.pop("database", None) or kwargs.pop("path", None)
    if token is None:
        token = kwargs.pop("token", None) or kwargs.pop("session_token", None) or kwargs.pop("access_token", None)
    if db_path is None:
        db_path = get_db_path()
    if not token:
        return None
    path = init_db(db_path)
    conn = _connect(path)
    try:
        row = conn.execute(
            """
            SELECT u.id, u.login, u.username, s.revoked
            FROM sessions s JOIN users u ON u.id = s.user_id
            WHERE s.token = ?
            """,
            (token,),
        ).fetchone()
        if row is None or int(row["revoked"]) != 0:
            return None
        return {"id": int(row["id"]), "login": row["login"], "username": row["username"] if row["username"] is not None else row["login"]}
    finally:
        conn.close()


def get_current_user(db_path: Optional[str] = None, token: Optional[str] = None, **kwargs: Any) -> Optional[Dict[str, Any]]:
    if token is None and "authorization" in kwargs:
        auth = kwargs.pop("authorization")
        if isinstance(auth, str) and auth.lower().startswith("bearer "):
            token = auth[7:].strip()
    # support positional: (db_path, token) or (token,)
    # handled by callers? We'll also handle args in wrapper me()
    return get_user_by_token(db_path=db_path, token=token, **kwargs)


def me(*args: Any, **kwargs: Any) -> Optional[Dict[str, Any]]:
    db_path = kwargs.get("db_path", kwargs.get("db"))
    token = kwargs.get("token")
    positional = list(args)
    if len(positional) == 2 and db_path is None and token is None:
        db_path, token = positional
    elif len(positional) == 1:
        if db_path is None:
            db_path = positional[0]
        elif token is None:
            token = positional[0]
    kwargs.setdefault("db_path", db_path)
    kwargs.setdefault("token", token)
    return get_user_by_token(**{k: v for k, v in kwargs.items() if v is not None or k in ("db_path", "token")})


def whoami(*args: Any, **kwargs: Any) -> Optional[Dict[str, Any]]:
    return me(*args, **kwargs)


def current_user(*args: Any, **kwargs: Any) -> Optional[Dict[str, Any]]:
    return me(*args, **kwargs)


def logout_user(*args: Any, **kwargs: Any) -> Dict[str, Any]:
    db_path = kwargs.get("db_path", kwargs.get("db"))
    token = kwargs.get("token")
    positional = list(args)
    if len(positional) == 2 and db_path is None and token is None:
        db_path, token = positional
    elif len(positional) == 1:
        val = positional[0]
        if db_path is None and token is None:
            if isinstance(val, str) and len(val) > 20 and "/" not in val and "\\" not in val:
                token = val
            else:
                db_path = val
    if db_path is None:
        db_path = kwargs.pop("db_path", None) or kwargs.pop("db", None) or kwargs.pop("database", None) or kwargs.pop("path", None)
    if token is None:
        token = kwargs.pop("token", None) or kwargs.pop("session_token", None) or kwargs.pop("access_token", None)
    if db_path is None:
        db_path = get_db_path()
    if not token:
        return {"ok": False, "error": "missing token", "status_code": 401}
    path = init_db(db_path)
    conn = _connect(path)
    try:
        cur = conn.execute("SELECT 1 FROM sessions WHERE token = ? AND revoked = 0", (token,))
        if cur.fetchone() is None:
            return {"ok": False, "error": "invalid or expired token", "status_code": 401}
        conn.execute("UPDATE sessions SET revoked = 1 WHERE token = ?", (token,))
        # Also remove row to invalidate.
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        conn.commit()
        return {"ok": True, "status_code": 200}
    finally:
        conn.close()


def logout(*args: Any, **kwargs: Any) -> Any:
    db_path = kwargs.get("db_path", kwargs.get("db"))
    token = kwargs.get("token")
    positional = list(args)
    if len(positional) == 2 and db_path is None and token is None:
        db_path, token = positional
    elif len(positional) == 1:
        if db_path is None:
            db_path = positional[0]
        elif token is None:
            token = positional[0]
    # If called with a single token and no db, treat as token.
    if db_path is not None and token is None and isinstance(db_path, str) and len(db_path) > 40 and " " not in db_path and ("/" not in db_path or "\\" not in db_path):
        # heuristic: looks like a token, not a path
        token = db_path
        db_path = None
    kwargs.setdefault("db_path", db_path)
    kwargs.setdefault("token", token)
    result = logout_user(**{k: v for k, v in kwargs.items() if v is not None or k in ("db_path", "token")})
    # Return bool for convenience, but also expose dict via logout_result if needed.
    return bool(result.get("ok"))


def revoke_token(*args: Any, **kwargs: Any) -> Any:
    return logout(*args, **kwargs)


def invalidate_token(*args: Any, **kwargs: Any) -> Any:
    return logout(*args, **kwargs)


def sign_out(*args: Any, **kwargs: Any) -> Any:
    return logout(*args, **kwargs)


# Keep a dict-returning variant name.
def logout_with_result(*args: Any, **kwargs: Any) -> Dict[str, Any]:
    db_path = kwargs.get("db_path", kwargs.get("db"))
    token = kwargs.get("token")
    positional = list(args)
    if len(positional) == 2 and db_path is None and token is None:
        db_path, token = positional
    elif len(positional) == 1:
        if db_path is None:
            db_path = positional[0]
        elif token is None:
            token = positional[0]
    if db_path is not None and token is None and isinstance(db_path, str) and len(db_path) > 40 and " " not in db_path:
        token = db_path
        db_path = None
    kwargs.setdefault("db_path", db_path)
    kwargs.setdefault("token", token)
    return logout_user(**{k: v for k, v in kwargs.items() if v is not None or k in ("db_path", "token")})


# ---------------------------------------------------------------------------
# HTTP API
# ---------------------------------------------------------------------------


def _read_json(handler: BaseHTTPRequestHandler) -> Dict[str, Any]:
    length = int(handler.headers.get("Content-Length", "0") or 0)
    if length <= 0:
        return {}
    raw = handler.rfile.read(length)
    try:
        data = json.loads(raw.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return {}
    if isinstance(data, dict):
        return data
    return {}


def _send_json(handler: BaseHTTPRequestHandler, status: int, payload: Dict[str, Any]) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def _bearer_token(handler: BaseHTTPRequestHandler, body: Dict[str, Any]) -> Optional[str]:
    auth = handler.headers.get("Authorization", "")
    if isinstance(auth, str) and auth.lower().startswith("bearer "):
        return auth[7:].strip()
    if isinstance(body, dict):
        for key in ("token", "session_token", "access_token"):
            if body.get(key):
                return str(body[key])
    return None


class AuthHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        if self.path.split("?")[0] == "/auth/me":
            body = _read_json(self)
            token = _bearer_token(self, body)
            user = get_user_by_token(token=token)
            if user is None:
                _send_json(self, 401, {"ok": False, "error": "unauthorized"})
                return
            _send_json(self, 200, {"ok": True, "user": user, "login": user["login"], "username": user["username"]})
            return
        if self.path == "/health":
            _send_json(self, 200, {"ok": True, "status": "healthy"})
            return
        _send_json(self, 404, {"ok": False, "error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        path = self.path.split("?")[0]
        body = _read_json(self)
        db_path = get_db_path()

        if path == "/auth/register":
            result = register_user(
                db_path=db_path,
                login=body.get("login", body.get("username", body.get("account"))),
                password=body.get("password", body.get("passwd")),
            )
            status = result.get("status_code", 200 if result.get("ok") else 400)
            _send_json(self, status, {k: v for k, v in result.items() if k != "status_code"})
            return

        if path == "/auth/login":
            result = login_user(
                db_path=db_path,
                login=body.get("login", body.get("username", body.get("account"))),
                password=body.get("password", body.get("passwd")),
            )
            status = result.get("status_code", 200 if result.get("ok") else 401)
            _send_json(self, status, {k: v for k, v in result.items() if k != "status_code"})
            return

        if path == "/auth/logout":
            token = _bearer_token(self, body)
            result = logout_user(db_path=db_path, token=token)
            status = result.get("status_code", 200 if result.get("ok") else 401)
            _send_json(self, status, {k: v for k, v in result.items() if k != "status_code"})
            return

        _send_json(self, 404, {"ok": False, "error": "not found"})

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        return


def create_server(host: Optional[str] = None, port: Optional[int] = None) -> ThreadingHTTPServer:
    host = host or get_bind_host()
    port = port if port is not None else get_port()
    init_db(get_db_path())
    return ThreadingHTTPServer((host, port), AuthHandler)


def run_server(host: Optional[str] = None, port: Optional[int] = None, db_path: Optional[str] = None) -> None:
    if db_path is not None:
        os.environ["USERS_DB_PATH"] = db_path
    init_db(get_db_path())
    httpd = create_server(host, port)
    print(f"Auth server running on http://{httpd.server_address[0]}:{httpd.server_address[1]}")
    httpd.serve_forever()


def main() -> None:
    run_server()


if __name__ == "__main__":
    main()


# ---------------------------------------------------------------------------
# Aliases for compatibility
# ---------------------------------------------------------------------------

# Classes
class AuthStore:
    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or get_db_path()
        init_db(self.db_path)

    def register(self, login: str, password: str) -> Dict[str, Any]:
        return register_user(db_path=self.db_path, login=login, password=password)

    def login(self, login: str, password: str) -> Dict[str, Any]:
        return login_user(db_path=self.db_path, login=login, password=password)

    def logout(self, token: str) -> bool:
        return logout(db_path=self.db_path, token=token)

    def logout_result(self, token: str) -> Dict[str, Any]:
        return logout_with_result(db_path=self.db_path, token=token)

    def me(self, token: str) -> Optional[Dict[str, Any]]:
        return get_user_by_token(db_path=self.db_path, token=token)

    def get_user(self, token: str) -> Optional[Dict[str, Any]]:
        return self.me(token)

    def create_user(self, login: str, password: str) -> Dict[str, Any]:
        return self.register(login, password)

    def authenticate(self, login: str, password: str) -> Dict[str, Any]:
        return self.login(login, password)

    def revoke_token(self, token: str) -> bool:
        return self.logout(token)


class UserStore(AuthStore):
    pass


class AuthDB(AuthStore):
    pass


class UserDatabase(AuthStore):
    pass


class AccountsDB(AuthStore):
    pass


class AuthManager(AuthStore):
    pass


# Module-level aliases
init = init_db
create_tables = init_db
ensure_db = init_db
setup_db = init_db

# function aliases already defined above for register/login/logout variants.
# Additional common names:
def find_user(db_path=None, login=None, **kwargs):
    if db_path is None:
        db_path = get_db_path()
    # login may be passed positionally
    if login is None and kwargs.get("username") is not None:
        login = kwargs.get("username")
    path = init_db(db_path)
    conn = _connect(path)
    try:
        row = conn.execute("SELECT id, login, username FROM users WHERE login = ?", (login,)).fetchone()
        if row is None:
            return None
        return {"id": int(row["id"]), "login": row["login"], "username": row["username"] or row["login"]}
    finally:
        conn.close()


def user_exists(db_path=None, login=None, **kwargs):
    return find_user(db_path=db_path, login=login, **kwargs) is not None


# Expose server class alias
AuthServer = create_server
AuthHTTPServer = ThreadingHTTPServer
HTTPServer = ThreadingHTTPServer
