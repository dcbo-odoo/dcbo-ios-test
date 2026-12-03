"""Logged-in proxy to an Odoo database, for the iPhone simulator.

    python3 proxy.py serve <port> <log file>   serve http://localhost:<port> -> $ODOO_URL
    python3 proxy.py pick                      print test pages: "<label> /odoo/documents/<token>"

Settings come from the environment (GitHub Actions secrets): ODOO_URL, ODOO_LOGIN, ODOO_PASSWORD
(the login form picks the database, so ODOO_URL can be a custom address that follows rebuilds).
The proxy logs in once and sends that session with every request, so Safari never
needs to log in; Safari never gets the session cookie itself. Odoo pages get probe.js added: it
POSTs what it measured to /__log once the PDF preview has loaded (or after 120 s).
"""
import http.client
import http.server
import json
import os
import re
import sys
import threading
from pathlib import Path
from urllib.parse import urlencode, urlsplit

TARGET = os.environ["ODOO_URL"].rstrip("/")
TARGET_HOST = urlsplit(TARGET).netloc
HERE = Path(__file__).parent
SKIP_REQUEST = {"host", "cookie", "accept-encoding", "connection", "origin", "referer", "content-length"}
SKIP_RESPONSE = {"transfer-encoding", "connection", "content-length", "strict-transport-security",
                 "content-encoding", "keep-alive"}

WARMUP_PAGE = (b'<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width">'
               b'</head><body><h1>Safari is ready</h1><script>fetch("/__ready")</script></body></html>')

_session = {"id": None}
_lock = threading.Lock()


def connection():
    return http.client.HTTPSConnection(TARGET_HOST, timeout=120)


def _cookie(resp):
    for header, value in resp.getheaders():
        if header.lower() == "set-cookie" and value.startswith("session_id="):
            return value.split(";", 1)[0].split("=", 1)[1]
    return None


def login():
    """Logs in through Odoo's login form, as a browser does: no database name needed (odoo.sh
    serves one database per address), so a custom address keeps working after a rebuild."""
    with _lock:
        if _session["id"]:
            return _session["id"]
        conn = connection()
        conn.request("GET", "/web/login")
        resp = conn.getresponse()
        page = resp.read().decode("utf-8", "replace")
        session = _cookie(resp)
        token = re.search(r'name="csrf_token" value="([^"]+)"', page)
        if not session or not token:
            sys.exit(f"Login page without session or CSRF token (HTTP {resp.status})")
        form = urlencode({"csrf_token": token.group(1), "login": os.environ["ODOO_LOGIN"],
                          "password": os.environ["ODOO_PASSWORD"], "redirect": "/odoo"})
        conn = connection()
        conn.request("POST", "/web/login", form, {
            "Content-Type": "application/x-www-form-urlencoded", "Cookie": f"session_id={session}",
            "Origin": TARGET, "Referer": f"{TARGET}/web/login"})
        resp = conn.getresponse()
        resp.read()
        session = _cookie(resp) or session
        conn = connection()
        conn.request("POST", "/web/session/get_session_info", json.dumps({"jsonrpc": "2.0", "params": {}}),
                     {"Content-Type": "application/json", "Cookie": f"session_id={session}"})
        info = json.loads(conn.getresponse().read()).get("result") or {}
        if not info.get("uid"):
            sys.exit(f"Login failed for {os.environ['ODOO_LOGIN']} (HTTP {resp.status} on the login form)")
        print(f"Logged in as {info.get('username')}", file=sys.stderr)
        _session["id"] = session
        return session


def rpc(model, method, args, kwargs=None):
    body = json.dumps({"jsonrpc": "2.0", "params": {
        "model": model, "method": method, "args": args, "kwargs": kwargs or {}}})
    conn = connection()
    conn.request("POST", "/web/dataset/call_kw", body,
                 {"Content-Type": "application/json", "Cookie": f"session_id={login()}"})
    data = json.loads(conn.getresponse().read())
    if "error" in data:
        sys.exit(f"RPC error: {data['error'].get('message')}")
    return data["result"]


def pick_listed(ids):
    """The documents listed in staging-documents.txt (ids only: the tokens are looked up here)."""
    for doc in rpc("documents.document", "read", [ids, ["id", "access_token", "file_size", "folder_id", "mimetype"]]):
        count = rpc("documents.document", "search_count", [[["folder_id", "=", doc["folder_id"][0]]]]) if doc["folder_id"] else 0
        print(f"document-{doc['id']} /odoo/documents/{doc['access_token']}")
        print(f"document-{doc['id']}: {doc['mimetype']}, {doc['file_size']} bytes, {count} documents in its folder",
              file=sys.stderr)


def pick():
    """The documents in staging-documents.txt if it lists any, otherwise picked automatically."""
    listed = HERE / "staging-documents.txt"
    ids = [int(line.split("#")[0]) for line in listed.read_text().splitlines()
           if line.split("#")[0].strip()] if listed.exists() else []
    if ids:
        return pick_listed(ids)
    pick_auto()


def pick_auto():
    """A PDF in the folder with the most documents (the list scrolls) and one in a small folder.

    Only PDFs with content of at most 2 MB: some documents have an empty file, and a big one would
    still be loading when the screenshot is taken."""
    docs = rpc("documents.document", "search_read",
               [[["type", "=", "binary"], ["mimetype", "=", "application/pdf"], ["folder_id", "!=", False],
                 ["file_size", ">", 0], ["file_size", "<=", 2_000_000]]],
               {"fields": ["folder_id", "access_token", "file_size"], "limit": 2000, "order": "id desc"})
    by_folder = {}
    for doc in docs:
        by_folder.setdefault(doc["folder_id"][0], []).append(doc)
    counts = {folder: rpc("documents.document", "search_count", [[["folder_id", "=", folder]]])
              for folder in by_folder}
    big = max(counts, key=counts.get)
    small = min(counts, key=counts.get)
    big_pdf = rpc("documents.document", "search_read",
                  [[["type", "=", "binary"], ["mimetype", "=", "application/pdf"], ["folder_id", "!=", False],
                    ["file_size", ">", 2_000_000], ["file_size", "<=", 4_000_000]]],
                  {"fields": ["id", "access_token", "file_size"], "limit": 1, "order": "file_size desc"})
    if big_pdf:
        doc = big_pdf[0]
        print(f"staging-big-pdf /odoo/documents/{doc['access_token']}")
        print(f"staging-big-pdf: document {doc['id']}, {doc['file_size']} bytes", file=sys.stderr)
    for label, folder in (("staging-large-folder", big), ("staging-small-folder", small)):
        print(f"{label} /odoo/documents/{by_folder[folder][0]['access_token']}")
        doc = by_folder[folder][0]
        print(f"{label}: document {doc['id']}, {doc['file_size']} bytes, {counts[folder]} documents in its folder",
              file=sys.stderr)


class Proxy(http.server.BaseHTTPRequestHandler):
    log_file = None
    local = None

    def log_message(self, fmt, *args):  # no URLs (document tokens) in the job log
        pass

    def _local(self):
        if self.path == "/__warmup":  # run.sh opens it until Safari calls /__ready
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(WARMUP_PAGE)))
            self.end_headers()
            self.wfile.write(WARMUP_PAGE)
            return True
        if self.path == "/__ready":
            Path(self.log_file).with_name("safari-ready").touch()
            self.send_response(204)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return True
        if self.path == "/__probe.js":
            body = (HERE / "probe.js").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return True
        if self.path == "/__log" and self.command == "POST":
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            with open(self.log_file, "ab") as f:
                f.write(body + b"\n")
            self.send_response(204)
            self.end_headers()
            return True
        if self.path.startswith("/websocket"):  # the bus falls back to polling
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return True
        return False

    def _forward(self):
        try:
            self._forward_request()
        except (BrokenPipeError, ConnectionResetError):
            # Safari dropped the request (pdf.js cancels its full download once it reads by ranges)
            self.close_connection = True
        except (OSError, http.client.HTTPException) as e:
            print(f"Odoo did not answer {self.command} (path hidden): {type(e).__name__}", file=sys.stderr)
            try:
                self.send_error(502)
            except OSError:
                pass

    def _forward_request(self):
        if self._local():
            return
        length = int(self.headers.get("Content-Length", 0) or 0)
        body = self.rfile.read(length) if length else None
        headers = {k: v for k, v in self.headers.items() if k.lower() not in SKIP_REQUEST}
        headers.update({"Host": TARGET_HOST, "Cookie": f"session_id={login()}", "Accept-Encoding": "identity"})
        for name in ("Origin", "Referer"):
            if self.headers.get(name):
                headers[name] = self.headers[name].replace(self.local, TARGET)
        conn = connection()
        conn.request(self.command, self.path, body, headers)
        resp = conn.getresponse()
        data = resp.read()
        ctype = resp.getheader("Content-Type", "")
        if (resp.status == 200 and ctype.startswith("text/html") and b"</body>" in data
                and not self.path.startswith("/web/static/")):
            data = data.replace(b"</body>", b'<script src="/__probe.js"></script></body>', 1)
        self.send_response(resp.status)
        for name, value in resp.getheaders():
            low = name.lower()
            if low in SKIP_RESPONSE or (low == "set-cookie" and value.startswith("session_id=")):
                continue
            if low == "location":
                value = value.replace(TARGET, self.local)
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    do_GET = do_POST = do_HEAD = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = _forward


def serve(port, log_file):
    login()
    Proxy.log_file = log_file
    Proxy.local = f"http://localhost:{port}"
    http.server.ThreadingHTTPServer(("127.0.0.1", port), Proxy).serve_forever()


if __name__ == "__main__":
    if sys.argv[1] == "pick":
        pick()
    else:
        serve(int(sys.argv[2]), sys.argv[3])
