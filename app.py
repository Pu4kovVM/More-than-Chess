from http.server import BaseHTTPRequestHandler, HTTPServer

class SimpleHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/health':
            self.send_response(200)
            self.send_header('Content-type', 'text/plain')
            self.end_headers()
            self.wfile.write(b"More than Chess is healthy and running!")
        elif self.path == '/':
            self.send_response(200)
            self.send_header('Content-type', 'text/plain')
            self.end_headers()
            self.wfile.write(b"Welcome to More than Chess!")
        else:
            self.send_response(404)          # ← НЕИЗВЕСТНЫЙ ПУТЬ = 404
            self.send_header('Content-type', 'text/plain')
            self.end_headers()
            self.wfile.write(b"Not Found")

if __name__ == "__main__":
    print("Starting server on port 80...")
    server = HTTPServer(('0.0.0.0', 80), SimpleHandler)
    server.serve_forever()
