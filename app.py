# -*- coding: utf-8 -*-
"""Entry point for More than Chess.

Starts an HTTP health-check server on port 80 in a background thread,
then launches the Tkinter GUI (hot-seat chess with abilities).

The /health endpoint is preserved for CI/Docker checks.
"""

from __future__ import annotations

import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST = "0.0.0.0"
PORT = 80


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802 (stdlib naming)
        if self.path == "/health":
            body = b"More than Chess is healthy and running!"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if self.path == "/":
            body = b"Welcome to More than Chess!"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        body = b"Not Found"
        self.send_response(404)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:  # noqa: A003
        # Keep console output quiet in GUI mode.
        return


def start_health_server() -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((HOST, PORT), HealthHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True, name="health-server")
    thread.start()
    return server


def main() -> None:
    server = start_health_server()
    # In headless environments (CI/Docker without display), keep health server running.
    headless = os.environ.get("MORE_THAN_CHESS_HEADLESS", "").strip().lower() in {"1", "true", "yes"}
    if headless:
        print("Running in headless mode (health server only).")
        server.serve_forever()
        return

    # Lazy import: only try to load GUI if we're not in headless mode.
    try:
        from gui import run_gui
        run_gui()
    except Exception as exc:
        # If no DISPLAY/Tk unavailable (common in containers), fall back to health-server-only mode.
        print(f"GUI unavailable ({exc}). Running in health-server mode.")
        server.serve_forever()


if __name__ == "__main__":
    main()