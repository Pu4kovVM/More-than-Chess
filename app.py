import time
from http.server import BaseHTTPRequestHandler, HTTPServer

class SimpleHandler(BaseHTTPRequestHandler):
    def handle_one_request(self):
        self._request_start_time = time.perf_counter()
        super().handle_one_request()

    def log_message(self, format, *args):
        duration_ms = (time.perf_counter() - getattr(self, "_request_start_time", time.perf_counter())) * 1000
        message = format % args
        print(f"{self.address_string()} - - [{self.log_date_time_string()}] {message} {duration_ms:.2f}ms", flush=True)

    def do_GET(self):
        if self.path == '/health':
            self.send_response(200)
            self.send_header('Content-type', 'text/plain')
            self.end_headers()
            self.wfile.write(b"More than Chess is healthy and running!")
        else:
            self.send_response(200)
            self.send_header('Content-type', 'text/plain')
            self.end_headers()
            self.wfile.write(b"Welcome to More than Chess!")

if __name__ == "__main__":
    print("Starting server on port 80...")
    server = HTTPServer(('0.0.0.0', 80), SimpleHandler)
    server.serve_forever()
