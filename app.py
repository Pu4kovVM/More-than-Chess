"""
Simple HTTP server module for the "More than Chess" application.

This module exposes a minimal HTTP server that responds to health checks and
general requests with plain-text messages.
"""

from http.server import BaseHTTPRequestHandler, HTTPServer


class SimpleHandler(BaseHTTPRequestHandler):
    """
    HTTP request handler for the application's basic endpoints.

    This handler serves plain-text responses for GET requests. It includes a
    dedicated health-check route and a default response for all other paths.
    """

    def do_GET(self):
        """
        Handle incoming HTTP GET requests.

        Behavior:
        - If the requested path is '/health', return HTTP 200 with a plain-text
          health message indicating the service is running.
        - For any other path, return HTTP 200 with a plain-text welcome message.

        The method sets the appropriate status code and Content-Type header,
        then writes the response body to the client connection.
        """
        if self.path == '/health':
            # Send a successful HTTP status for the health-check endpoint.
            self.send_response(200)
            # Declare the response payload as plain text.
            self.send_header('Content-type', 'text/plain')
            # Finish the HTTP response headers section.
            self.end_headers()
            # Write the health-check message body to the response stream.
            self.wfile.write(b"More than Chess is healthy and running!")
        else:
            # Send a successful HTTP status for all non-health routes.
            self.send_response(200)
            # Declare the response payload as plain text.
            self.send_header('Content-type', 'text/plain')
            # Finish the HTTP response headers section.
            self.end_headers()
            # Write the default welcome message body to the response stream.
            self.wfile.write(b"Welcome to More than Chess!")


if __name__ == "__main__":
    # Log server startup to the console for visibility during local runs.
    print("Starting server on port 80...")
    # Create an HTTP server bound to all interfaces on port 80 using SimpleHandler.
    server = HTTPServer(('0.0.0.0', 80), SimpleHandler)
    # Start serving requests indefinitely until the process is interrupted.
    server.serve_forever()
