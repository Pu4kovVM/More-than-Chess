"""Simple HTTP server for the More than Chess application.

This module exposes a minimal HTTP endpoint handler that serves a health check
response and a default welcome response.
"""

from http.server import BaseHTTPRequestHandler, HTTPServer
import time


class SimpleHandler(BaseHTTPRequestHandler):
    """HTTP request handler for basic GET endpoints.

    This handler responds to GET requests with plain-text messages. It provides
    a dedicated health endpoint used to verify that the service is running.
    """

    def do_GET(self):
        """Handle incoming HTTP GET requests.

        Routes:
            /health: Returns HTTP 200 with a plain-text health message.
            Any other path: Returns HTTP 200 with a plain-text welcome message.

        The response includes a Content-Type header set to text/plain and writes
        the appropriate message body to the client.
        """
        start = time.perf_counter()
        # Check whether the client requested the health check endpoint.
        if self.path == '/health':
            status = 200
            body = b"More than Chess is healthy and running!"
        else:
            # For all non-health paths, return a successful default response.
            status = 200
            body = b"Welcome to More than Chess!"

        # Send a successful HTTP status code for the response.
        self.send_response(status)
        # Declare the response body format as plain text.
        self.send_header('Content-type', 'text/plain')
        # Finalize response headers before writing the body.
        self.end_headers()
        # Write the response message to the response stream.
        self.wfile.write(body)

        duration_ms = (time.perf_counter() - start) * 1000
        print(f"{self.command} {self.path} -> {status} ({duration_ms:.2f}ms)", flush=True)


if __name__ == "__main__":
    # Print a startup message so operators know the server is initializing.
    print("Starting server on port 80...")
    # Create an HTTP server bound to all interfaces on port 80 using SimpleHandler.
    server = HTTPServer(('0.0.0.0', 80), SimpleHandler)
    # Start serving requests indefinitely until the process is stopped.
    server.serve_forever()
