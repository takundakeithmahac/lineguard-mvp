"""Vercel serverless function: POST /api/audit"""
import os
import sys
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from lineguard.service import handle  # noqa: E402
from _http import send, body  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        send(self, *handle(body(self), headers=dict(self.headers)))

    def do_GET(self):
        send(self, 405, "text/plain", b"POST the three CSV files as JSON to run an audit.")
