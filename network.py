# -*- coding: utf-8 -*-
"""Simple TCP game networking for More than Chess (stdlib only)."""

from __future__ import annotations

import json
import socket
import threading
import uuid
from typing import Any, Callable, Dict, Optional


def _send(sock: socket.socket, obj: Any) -> None:
    data = (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
    sock.sendall(data)


def _recv_lines(sock: socket.socket, callback: Callable[[dict], None], on_disconnect: Callable[[], None] | None = None) -> None:
    buf = b""
    try:
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line.decode("utf-8"))
                except Exception:
                    continue
                if isinstance(obj, dict):
                    callback(obj)
    except Exception:
        pass
    finally:
        if on_disconnect is not None:
            try:
                on_disconnect()
            except Exception:
                pass


class GameServer:
    def __init__(self, host: str = "0.0.0.0", port: int = 0, room_code: str | None = None):
        self.host = host
        self.port = port
        self.room_code = room_code or uuid.uuid4().hex[:6].upper()
        self.settings: Dict[str, Any] = {}
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind((host, port))
        self._sock.listen(4)
        self.port = self._sock.getsockname()[1]
        self._clients: list[socket.socket] = []
        self._lock = threading.Lock()
        self.on_client_connect: Callable[[socket.socket], None] | None = None
        self.on_message: Callable[[socket.socket, dict], None] | None = None
        self.on_client_disconnect: Callable[[socket.socket], None] | None = None
        self._running = True
        self._thread = threading.Thread(target=self._accept_loop, daemon=True)
        self._thread.start()

    def _accept_loop(self) -> None:
        while self._running:
            try:
                client, _ = self._sock.accept()
            except Exception:
                break
            with self._lock:
                self._clients.append(client)
            if self.on_client_connect is not None:
                try:
                    self.on_client_connect(client)
                except Exception:
                    pass
            threading.Thread(target=_recv_lines, args=(client, lambda o, c=client: self._handle(c, o), lambda: self._disconnect(c)), daemon=True).start()

    def _handle(self, client: socket.socket, obj: dict) -> None:
        if self.on_message is not None:
            try:
                self.on_message(client, obj)
            except Exception:
                pass

    def _disconnect(self, client: socket.socket) -> None:
        with self._lock:
            if client in self._clients:
                self._clients.remove(client)
        if self.on_client_disconnect is not None:
            try:
                self.on_client_disconnect(client)
            except Exception:
                pass

    def broadcast(self, obj: dict) -> None:
        with self._lock:
            clients = list(self._clients)
        for c in clients:
            try:
                _send(c, obj)
            except Exception:
                pass

    def send(self, client: socket.socket, obj: dict) -> None:
        try:
            _send(client, obj)
        except Exception:
            pass

    def stop(self) -> None:
        self._running = False
        try:
            self._sock.close()
        except Exception:
            pass


class GameClient:
    def __init__(self, host: str, port: int):
        self.host = host
        self.port = port
        self.sock: Optional[socket.socket] = None
        self.on_message: Callable[[dict], None] | None = None
        self.on_disconnect: Callable[[], None] | None = None
        self._thread: Optional[threading.Thread] = None

    def connect(self) -> bool:
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.connect((self.host, self.port))
        except Exception:
            self.sock = None
            return False
        self._thread = threading.Thread(target=_recv_lines, args=(self.sock, self._handle, self._on_disconnect), daemon=True)
        self._thread.start()
        return True

    def _handle(self, obj: dict) -> None:
        if self.on_message is not None:
            try:
                self.on_message(obj)
            except Exception:
                pass

    def _on_disconnect(self) -> None:
        if self.on_disconnect is not None:
            try:
                self.on_disconnect()
            except Exception:
                pass

    def send(self, obj: dict) -> None:
        if self.sock is not None:
            try:
                _send(self.sock, obj)
            except Exception:
                pass

    def close(self) -> None:
        try:
            if self.sock is not None:
                self.sock.close()
        except Exception:
            pass
        self.sock = None
