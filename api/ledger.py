"""Vercel serverless function: GET/POST /api/ledger (the Value Ledger)"""
import os
import sys
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from lineguard.service import handle_ledger  # noqa: E402
from _http import send, body  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        send(self, *handle_ledger("GET", urlsplit(self.path).query, headers=dict(self.headers)))

    def do_POST(self):
        send(self, *handle_ledger("POST", urlsplit(self.path).query, body(self), headers=dict(self.headers)))
