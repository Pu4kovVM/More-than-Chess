from http.server import BaseHTTPRequestHandler, HTTPServer


class SimpleHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        """
        Handle HTTP GET requests.

        Routes:
            - /health: Returns a plain-text health check response indicating the
              service is healthy and running.
            - Any other path: Returns a plain-text welcome message.

        Behavior:
            - Sends an HTTP 200 status code for supported GET requests.
            - Sets the Content-Type header to 'text/plain'.
            - Writes the response body as bytes to the client.
        """
        # Check the requested path and respond with the health check message.
        if self.path == '/health':
            # Send a successful HTTP response status.
            self.send_response(200)
            # Specify that the response body is plain text.
            self.send_header('Content-type', 'text/plain')
            # Finalize the response headers.
            self.end_headers()
            # Write the health check message body to the response stream.
            self.wfile.write(b"More than Chess is healthy and running!")
        else:
            # For all non-health paths, return the default welcome response.
            # Send a successful HTTP response status.
            self.send_response(200)
            # Specify that the response body is plain text.
            self.send_header('Content-type', 'text/plain')
            # Finalize the response headers.
            self.end_headers()
            # Write the welcome message body to the response stream.
            self.wfile.write(b"Welcome to More than Chess!")


if __name__ == "__main__":
    # Create and start the HTTP server on all interfaces at port 80 using SimpleHandler.
    print("Starting server on port 80...")
    server = HTTPServer(('0.0.0.0', 80), SimpleHandler)
    # Serve requests indefinitely until the process is stopped.
    server.serve_forever()
