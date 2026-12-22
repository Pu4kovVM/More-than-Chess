# -*- coding: utf-8 -*-
"""Client wrapper for the local More than Chess authentication API."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Dict, Optional

from auth_server import get_host, get_port, get_db_path


def default_base_url() -> str:
    env = os.environ.get("AUTH_SERVER_URL") or os.environ.get("AUTH_URL")
    if env:
        return env.rstrip("/")
    host = os.environ.get("AUTH_CLIENT_HOST") or get_host()
    port = os.environ.get("AUTH_CLIENT_PORT") or get_port()
    return f"http://{host}:{port}"


class AuthClient:
    def __init__(self, base_url: Optional[str] = None, token: Optional[str] = None, login: Optional[str] = None):
        self.base_url = (base_url or default_base_url()).rstrip("/")
        self.token = token
        self.current_login = login
        self.username = login

    def _request(self, method: str, path: str, payload: Optional[Dict[str, Any]] = None, token: Optional[str] = None) -> Dict[str, Any]:
        url = self.base_url + path
        data = None
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Content-Type", "application/json; charset=utf-8")
        tok = token if token is not None else self.token
        if tok:
            req.add_header("Authorization", f"Bearer {tok}")
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                raw = resp.read().decode("utf-8")
                try:
                    parsed = json.loads(raw) if raw else {}
                except json.JSONDecodeError:
                    parsed = {"raw": raw}
                if isinstance(parsed, dict):
                    parsed.setdefault("status_code", resp.status)
                    return parsed
                return {"ok": True, "data": parsed, "status_code": resp.status}
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                parsed = {"error": raw or exc.reason}
            if not isinstance(parsed, dict):
                parsed = {"error": str(parsed)}
            parsed.setdefault("ok", False)
            parsed.setdefault("status_code", exc.code)
            return parsed
        except Exception as exc:
            return {"ok": False, "error": str(exc), "status_code": 0}

    def register(self, login: str, password: str) -> Dict[str, Any]:
        result = self._request("POST", "/auth/register", {"login": login, "password": password})
        if result.get("ok"):
            self.current_login = result.get("login", login)
            self.username = self.current_login
        return result

    def signup(self, login: str, password: str) -> Dict[str, Any]:
        return self.register(login, password)

    def create_account(self, login: str, password: str) -> Dict[str, Any]:
        return self.register(login, password)

    def login(self, login: str, password: str) -> Dict[str, Any]:
        result = self._request("POST", "/auth/login", {"login": login, "password": password})
        if result.get("ok"):
            self.token = result.get("token")
            self.current_login = result.get("login", login)
            self.username = self.current_login
        return result

    def sign_in(self, login: str, password: str) -> Dict[str, Any]:
        return self.login(login, password)

    def authenticate(self, login: str, password: str) -> Dict[str, Any]:
        return self.login(login, password)

    def logout(self) -> Dict[str, Any]:
        result = self._request("POST", "/auth/logout", {})
        if result.get("ok"):
            self.token = None
            self.current_login = None
            self.username = None
        return result

    def sign_out(self) -> Dict[str, Any]:
        return self.logout()

    def me(self) -> Optional[Dict[str, Any]]:
        if not self.token:
            return None
        result = self._request("GET", "/auth/me")
        if result.get("ok"):
            return result.get("user") or {"login": result.get("login"), "username": result.get("username")}
        return None

    def current_user(self) -> Optional[Dict[str, Any]]:
        return self.me()

    def is_authenticated(self) -> bool:
        return bool(self.token)


# Module-level convenience
_default_client: Optional[AuthClient] = None


def get_client(base_url: Optional[str] = None) -> AuthClient:
    global _default_client
    if base_url is not None:
        return AuthClient(base_url=base_url)
    if _default_client is None:
        _default_client = AuthClient()
    return _default_client


def register(login: str, password: str, base_url: Optional[str] = None) -> Dict[str, Any]:
    return get_client(base_url).register(login, password)


def login(login: str, password: str, base_url: Optional[str] = None) -> Dict[str, Any]:
    return get_client(base_url).login(login, password)


def logout(base_url: Optional[str] = None) -> Dict[str, Any]:
    return get_client(base_url).logout()


def me(base_url: Optional[str] = None) -> Optional[Dict[str, Any]]:
    return get_client(base_url).me()


# Aliases
AuthClientWrapper = AuthClient
Client = AuthClient
AccountClient = AuthClient
UserClient = AuthClient
