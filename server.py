"""Static file server for the test pages, plus POST /log: the pages report what they measured."""
import http.server
import sys
from pathlib import Path

LOG = Path(sys.argv[2] if len(sys.argv) > 2 else "results/log.jsonl")
READY = LOG.with_name("safari-ready")
WARMUP_PAGE = (b'<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width">'
               b'</head><body><h1>Safari is ready</h1><script>fetch("/__ready")</script></body></html>')


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                      ".js": "text/javascript", ".mjs": "text/javascript", ".ftl": "text/plain"}

    def handle(self):
        try:
            super().handle()
        except (BrokenPipeError, ConnectionResetError):
            pass  # Safari dropped the request (pdf.js cancels its full download once it reads by ranges)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        # run.sh opens /__warmup until Safari calls /__ready: then Safari is up and running
        if self.path == "/__warmup":
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(WARMUP_PAGE)))
            self.end_headers()
            self.wfile.write(WARMUP_PAGE)
        elif self.path == "/__ready":
            READY.touch()
            self.send_response(204)
            self.end_headers()
        else:
            super().do_GET()

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("ab") as f:
            f.write(body + b"\n")
        self.send_response(204)
        self.end_headers()


http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), Handler).serve_forever()
