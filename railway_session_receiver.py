"""Temporary, one-time HTTPS session receiver for a Railway volume.

Run only while SESSION_UPLOAD_TOKEN is set, then remove this helper/start command.
Railway terminates HTTPS at its public edge; this process binds to PORT.
"""
from __future__ import annotations

import hmac
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

TOKEN = os.environ.get("SESSION_UPLOAD_TOKEN", "")
PORT = int(os.environ.get("PORT", "8080"))
DEST = Path("/app/secrets/tg.session")
MAX_BYTES = 2_000_000
SQLITE_HEADER = b"SQLite format 3\x00"

if not TOKEN or len(TOKEN) < 32:
    raise SystemExit("SESSION_UPLOAD_TOKEN must be set to a random value of at least 32 characters")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, _format: str, *_args: object) -> None:
        # Do not log request headers, tokens, or file contents.
        return

    def _reply(self, status: int, message: str) -> None:
        body = (message + "\n").encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)
        self.close_connection = True

    def do_GET(self) -> None:
        if self.path != "/health":
            self._reply(404, "not found")
            return
        self._reply(200, "receiver ready")

    def do_POST(self) -> None:
        if self.path != "/upload":
            self._reply(404, "not found")
            return

        expected = "Bearer " + TOKEN
        supplied = self.headers.get("Authorization", "")
        if not hmac.compare_digest(supplied, expected):
            self._reply(401, "unauthorized")
            return

        raw_length = self.headers.get("Content-Length", "")
        try:
            length = int(raw_length)
        except ValueError:
            self._reply(411, "content length required")
            return

        if length <= 0 or length > MAX_BYTES:
            self._reply(413, "file size must be between 1 byte and 2 MB")
            return

        payload = self.rfile.read(length)
        if len(payload) != length:
            self._reply(400, "incomplete upload")
            return
        if not payload.startswith(SQLITE_HEADER):
            self._reply(400, "file is not a Telethon SQLite session")
            return

        DEST.parent.mkdir(parents=True, exist_ok=True)
        temp_path = DEST.with_name("tg.session.uploading")
        fd = os.open(temp_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_path, DEST)
            os.chmod(DEST, 0o600)
        except Exception:
            try:
                temp_path.unlink(missing_ok=True)
            finally:
                raise

        self._reply(200, f"saved {len(payload)} bytes to persistent session volume")


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    server.daemon_threads = True
    print(f"Temporary session receiver listening on port {PORT}", flush=True)
    server.serve_forever()
