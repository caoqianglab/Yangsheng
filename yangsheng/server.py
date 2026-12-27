"""Local desktop service with a per-launch capability and one result in memory."""

import hmac
import http.server
import json
import os
import secrets
import socket
import threading
import time
import webbrowser
from pathlib import Path

from .analysis import DataError, canonical, demo, inspect, run
from .export import archive, snapshot
from .review import evidence, prompt, review

ASSETS = Path(__file__).with_name("web")
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/logo.svg": ("logo.svg", "image/svg+xml"),
}
MAX_BYTES = 64 * 1024 * 1024


class Studio(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, port=0):
        super().__init__(("127.0.0.1", port), Handler)
        self.origin = f"http://127.0.0.1:{self.server_port}"
        self.token = secrets.token_urlsafe(32)
        self.last = None
        self.busy = threading.Lock()
        self.touched = time.monotonic()
        self.closed = False

    @property
    def url(self):
        return self.origin + "/#" + self.token

    def handle_error(self, *args):
        pass

    def service_actions(self):
        if self.closed or (not self.busy.locked() and time.monotonic() - self.touched > 600):
            self.closed = False
            self.touched = time.monotonic()
            threading.Thread(target=self.shutdown, daemon=True).start()


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "Yangsheng"
    sys_version = ""

    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(35)

    def reply(self, status, payload, ctype="application/json; charset=utf-8", filename=None):
        if not isinstance(payload, bytes):
            payload = canonical(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; connect-src 'self'; form-action 'none'; frame-ancestors 'none'; base-uri 'none'",
        )
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(payload)

    def finish(self):
        # On Windows, closing a socket with a pending body can discard the
        # response to an early rejection. Finish writing and drain only a
        # bounded amount of unread data, without decoding the body.
        if getattr(self, "drain", False):
            try:
                self.wfile.flush()
                self.connection.shutdown(socket.SHUT_WR)
                self.connection.settimeout(0.15)
                until = time.monotonic() + 0.15
                remaining = 65536
                while remaining > 0 and time.monotonic() < until:
                    chunk = self.rfile.read1(min(remaining, 8192))
                    if not chunk:
                        break
                    remaining -= len(chunk)
            except OSError:
                pass
        super().finish()

    def host_ok(self):
        return self.headers.get_all("Host", []) == [self.server.origin[7:]]

    def do_GET(self):
        self.drain = self.headers.get("Content-Length", "0") != "0"
        if not self.host_ok() or self.path not in STATIC:
            return self.reply(404, dict(error="Unknown page."))
        filename, mime = STATIC[self.path]
        return self.reply(200, (ASSETS / filename).read_bytes(), mime)

    def do_POST(self):
        service = self.server
        self.drain = True
        if (
            not self.host_ok()
            or self.headers.get_all("Origin", []) != [service.origin]
            or len(self.headers.get_all("X-Studio", [])) != 1
            or not hmac.compare_digest(
                self.headers.get("X-Studio", "").encode("utf8"), service.token.encode()
            )
            or len(self.headers.get_all("Content-Type", [])) != 1
            or self.headers.get_content_type() != "application/json"
        ):
            return self.reply(403, dict(error="Launch the app from its original local link."))
        try:
            n = int(self.headers.get("Content-Length", "-1"))
        except ValueError:
            n = -1
        if (
            not 0 < n <= MAX_BYTES
            or len(self.headers.get_all("Content-Length", [])) != 1
            or "Transfer-Encoding" in self.headers
        ):
            return self.reply(413, dict(error="Keep the project under 64 MB and use UTF-8 files."))
        service.touched = time.monotonic()
        try:
            raw = self.rfile.read(n)
            if len(raw) != n:
                raise ValueError()
            self.drain = False
            job = json.loads(raw.decode("utf8"))
            if not isinstance(job, dict):
                raise ValueError()
        except (ValueError, RecursionError):
            return self.reply(400, dict(error="Check the project format."))
        if self.path == "/pulse":
            return self.reply(200, dict(active=True))
        if not service.busy.acquire(blocking=False):
            return self.reply(
                409, dict(error="Another operation is running. Try again when it finishes.")
            )
        try:
            if self.path == "/inspect":
                return self.reply(200, inspect(job))
            if self.path == "/demo":
                return self.reply(200, demo())
            if self.path == "/run":
                result = run(job, desktop=True)
                pack = canonical(result).encode("utf8")
                if len(pack) > MAX_BYTES:
                    raise DataError("Reduce project size or use the command line.")
                service.last = result
                return self.reply(200, pack)
            if self.path in ("/clear", "/quit"):
                service.last = None
                if self.path == "/quit":
                    service.closed = True
                return self.reply(200, dict(cleared=True))
            if self.path not in ("/preview", "/review", "/bundle", "/report"):
                return self.reply(404, dict(error="Unknown operation."))
            r = service.last
            if r is None or job.get("id") != r["id"]:
                raise DataError("Run this analysis again to refresh the active result.")
            if self.path == "/preview":
                return self.reply(200, dict(messages=prompt(evidence(r), job.get("focus"))))
            if self.path == "/review":
                return self.reply(200, review(job, evidence(r)))
            if self.path == "/bundle":
                return self.reply(
                    200, archive(r, job.get("private") is True), "application/zip", "Yangsheng.zip"
                )
            if self.path == "/report":
                return self.reply(
                    200, snapshot(r).encode("utf8"), "text/html; charset=utf-8", "Yangsheng.html"
                )
        except DataError as exc:
            return self.reply(422, dict(error=str(exc)))
        except Exception:
            return self.reply(
                500,
                dict(
                    error="Unable to complete this operation. Check the input dimensions and analysis settings."
                ),
            )
        finally:
            service.touched = time.monotonic()
            service.busy.release()


def start(no_open=False, port=0):
    with Studio(port) as service:
        if no_open:
            print(service.url, flush=True)
        else:
            try:
                if os.name == "nt":
                    os.startfile(service.url)
                elif not webbrowser.open(service.url, new=2):
                    raise OSError()
            except OSError:
                if os.name == "nt":
                    import ctypes

                    ctypes.windll.user32.MessageBoxW(
                        0, "Open this local link in your browser.\n" + service.url, "Yangsheng", 64
                    )
                else:
                    print(service.url, flush=True)
        try:
            service.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            service.last = None
