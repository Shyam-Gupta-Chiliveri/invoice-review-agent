#!/usr/bin/env python3
"""Static site. The app opens directly; there is no login."""

from __future__ import annotations

import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(os.environ.get("SITE_ROOT", "/srv/site")).resolve()
PORT = int(os.environ.get("PORT", "80"))

TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".csv": "text/csv; charset=utf-8",
    ".md": "text/markdown; charset=utf-8",
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".wasm": "application/wasm",
    ".txt": "text/plain; charset=utf-8",
}


def safe_file(url_path: str) -> Path | None:
    rel = unquote(url_path.split("?", 1)[0]).lstrip("/")
    if not rel:
        rel = "index.html"
    candidate = (ROOT / rel).resolve()
    root = str(ROOT)
    if candidate != ROOT and not str(candidate).startswith(root + os.sep):
        return None
    if candidate.is_dir():
        candidate = candidate / "index.html"
    return candidate if candidate.is_file() else None


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args) -> None:
        if self.path.split("?", 1)[0] != "/healthz":
            super().log_message(fmt, *args)

    def _send(self, code: int, body: bytes, content_type: str, extra: list[tuple[str, str]] | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Cache-Control", "no-store")
        for key, value in extra or []:
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _redirect(self, location: str) -> None:
        self._send(302, b"", "text/plain", [("Location", location)])

    def do_HEAD(self) -> None:
        path = urlparse(self.path).path
        if path == "/healthz":
            self._send(200, b"", "text/plain")
            return
        if path in {"/login", "/logout"}:
            self._redirect("/")
            return
        target = safe_file(path)
        if target is None:
            self._send(404, b"", "text/plain")
            return
        ctype = TYPES.get(target.suffix.lower(), "application/octet-stream")
        self._send(200, b"", ctype)

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/healthz":
            self._send(200, b"ok\n", "text/plain")
            return
        if path in {"/login", "/logout"}:
            self._redirect("/")
            return
        target = safe_file(path)
        if target is None:
            self._send(404, b"Not found\n", "text/plain")
            return
        data = target.read_bytes()
        ctype = TYPES.get(target.suffix.lower(), "application/octet-stream")
        extra = [("Cache-Control", "public, max-age=3600")] if target.suffix.lower() in {".js", ".wasm", ".pdf", ".jpg", ".jpeg", ".png"} else []
        self._send(200, data, ctype, extra)

    def do_POST(self) -> None:
        self._send(404, b"Not found\n", "text/plain")


def main() -> None:
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
