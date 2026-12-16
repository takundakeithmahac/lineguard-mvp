"""Local stand-in for Vercel: serves public/ and routes /api/audit and /api/ledger to the same code.

Uses a local SQLite ledger (out/dev-ledger.db) with no access key, unless Supabase env vars are set.
"""
import os
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "api"))
os.environ.setdefault("LINEGUARD_DEV", "1")
if not os.environ.get("SUPABASE_URL"):
    (ROOT / "out").mkdir(exist_ok=True)
    os.environ.setdefault("LINEGUARD_DB", str(ROOT / "out" / "dev-ledger.db"))

from lineguard.service import handle, handle_ledger  # noqa: E402
from _http import send, body  # noqa: E402


class Dev(SimpleHTTPRequestHandler):
    def do_GET(self):
        u = urlsplit(self.path)
        if u.path == "/api/ledger":
            return send(self, *handle_ledger("GET", u.query, headers=dict(self.headers)))
        return super().do_GET()

    def do_POST(self):
        u = urlsplit(self.path)
        if u.path == "/api/audit":
            return send(self, *handle(body(self), headers=dict(self.headers)))
        if u.path == "/api/ledger":
            return send(self, *handle_ledger("POST", u.query, body(self), headers=dict(self.headers)))
        send(self, 404, "text/plain", b"Not found")


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    ThreadingHTTPServer(("127.0.0.1", port), partial(Dev, directory=str(ROOT / "public"))).serve_forever()
