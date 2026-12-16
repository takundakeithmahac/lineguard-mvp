"""Shared response writer for the Vercel functions."""


def send(h, status, ctype, data, filename=None):
    h.send_response(status)
    h.send_header("Content-Type", ctype)
    h.send_header("Cache-Control", "no-store")
    if filename:
        h.send_header("Content-Disposition", f'attachment; filename="{filename}"')
    h.end_headers()
    h.wfile.write(data)


def body(h):
    n = int(h.headers.get("content-length") or 0)
    return h.rfile.read(n) if n else b""
