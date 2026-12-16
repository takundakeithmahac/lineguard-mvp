"""Local stand-in for Vercel: serves public/ and routes POST /api/audit to the same function."""
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from api.audit import handler

ROOT = Path(__file__).resolve().parent


class Dev(SimpleHTTPRequestHandler):
    do_POST = handler.do_POST


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    ThreadingHTTPServer(("127.0.0.1", port), partial(Dev, directory=str(ROOT / "public"))).serve_forever()
