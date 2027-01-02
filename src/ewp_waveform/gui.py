"""Loopback-only HTTP adapter for the local waveform application controller."""

from __future__ import annotations

import argparse
import contextlib
import hmac
import json
import secrets
import select
import socket
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from ewp_waveform.application.local_gui import (
    BusyError,
    ExecutionOptions,
    LocalGUIController,
    browse,
    match_drop,
)
from ewp_waveform.native_picker import pick_audio, reveal_file

MAX_REQUEST_BYTES = 1024 * 1024  # JSON metadata only, including long Unicode paths
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/gear.svg": ("gear.svg", "image/svg+xml"),
}
WEB_ROOT = Path(__file__).with_name("web")


class LocalGUIServer(ThreadingHTTPServer):
    """HTTP request threads are separate from the non-daemon render worker."""

    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, controller: LocalGUIController, port: int) -> None:
        self.controller = controller
        self.picker_lock = threading.Lock()
        self.closing = threading.Event()
        self.token = secrets.token_urlsafe(32)
        super().__init__(("127.0.0.1", port), LocalGUIHandler)

    def get_request(self) -> tuple[socket.socket, Any]:
        connection, address = super().get_request()
        connection.settimeout(5.0)
        return connection, address

    def server_close(self) -> None:
        self.closing.set()
        self.controller.close_admission()
        super().server_close()


class LocalGUIHandler(BaseHTTPRequestHandler):
    server: LocalGUIServer
    server_version = "WaveformLocal"
    sys_version = ""

    def log_message(self, format: str, *args: Any) -> None:
        # Avoid recording local filenames or accidental credentials in requests.
        pass

    def _reply(self, status: int, payload: object) -> None:
        self._send(
            status, json.dumps(payload, ensure_ascii=True).encode("utf-8"), "application/json"
        )

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        # Permit only the embedded motion rule in the original EwP gear.
        motion = (" 'sha256-+ofmwl8C0LfVC0NWIY+m/gaSyXmSOBladdCFOJyIBis='"
                  if content_type == "image/svg+xml" else "")
        self.send_header(
            "Content-Security-Policy",
            f"default-src 'none'; script-src 'self'; style-src 'self'{motion}; connect-src 'self'; "
            "img-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
        )
        self.send_header("Connection", "close")
        self.close_connection = True
        # A browser can leave mid-response. Never attempt a second HTTP
        # response on that socket. Application/storage errors still propagate.
        with contextlib.suppress(ConnectionError, TimeoutError):
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
            # A header refusal can race the client's final TCP packet. On
            # Windows an immediate close with unread bytes can reset the
            # response. Finish sending first, then discard at most one small
            # packet without ever interpreting it as JSON or another request.
            if self.command == "POST" and status >= 400:
                with contextlib.suppress(OSError):
                    self.connection.shutdown(socket.SHUT_WR)
                    self.connection.settimeout(0.1)
                    self.connection.recv(4096)

    def _disconnected(self) -> bool:
        if self.server.closing.is_set():
            return True
        try:
            ready, _, _ = select.select([self.connection], [], [], 0)
            return bool(ready) and not self.connection.recv(1, socket.MSG_PEEK)
        except OSError:
            return True

    def _authorize(self) -> str | None:
        expected_host = f"127.0.0.1:{self.server.server_port}"
        hosts = self.headers.get_all("Host", [])
        origins = self.headers.get_all("Origin", [])
        sites = self.headers.get_all("Sec-Fetch-Site", [])
        try:
            parsed = urlsplit(self.path)
        except ValueError:
            self._reply(403, {"error": "invalid request target"})
            return None
        if (
            hosts != [expected_host]
            or (origins and origins != [f"http://{expected_host}"])
            or (sites and sites not in (["same-origin"], ["none"]))
            or parsed.scheme
            or parsed.netloc
            or not self.path.startswith("/")
            or self.path.startswith("//")
        ):
            self._reply(403, {"error": "forbidden host or origin"})
            return None
        if parsed.path == "/api" or parsed.path.startswith("/api/"):
            tokens = self.headers.get_all("X-Waveform-Token", [])
            if len(tokens) != 1 or not hmac.compare_digest(
                tokens[0].encode("utf-8"), self.server.token.encode("ascii")
            ):
                self._reply(403, {"error": "authentication required"})
                return None
        return parsed.path

    def do_GET(self) -> None:
        path = self._authorize()
        if path is None:
            return
        try:
            if path == "/api/state":
                self._reply(200, self.server.controller.snapshot())
            elif path == "/api/history":
                self._reply(200, self.server.controller.history())
            elif path == "/api/workspace":
                self._reply(200, self.server.controller.workspace())
            elif path == "/api/presets":
                self._reply(200, self.server.controller.catalog())
            elif path == "/api/output-suggestion":
                params = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
                if params == {"mode": ["queue"]}:
                    suggestion = self.server.controller.output_suggestion(queue=True)
                elif params == {"mode": ["same-style"]}:
                    suggestion = self.server.controller.output_suggestion(same_style=True)
                else:
                    if set(params) - {"first", "second"} or any(
                        len(v) != 1 for v in params.values()
                    ):
                        raise ValueError("expected same-style mode or two preset names")
                    suggestion = self.server.controller.output_suggestion(
                        first=params.get("first", ["iuris-ribbon-refined"])[0],
                        second=params.get("second", ["iuris-moving-mouth"])[0],
                    )
                self._reply(200, suggestion)
            elif path == "/api/browse":
                params = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
                if set(params) - {"path"} or len(params.get("path", [])) > 1:
                    raise ValueError("expected one path parameter")
                self._reply(200, browse(params["path"][0] if "path" in params else None))
            elif path in ASSETS:
                name, content_type = ASSETS[path]
                asset = WEB_ROOT / name
                if asset.is_symlink():
                    raise ValueError("symlink assets are not supported")
                self._send(200, asset.read_bytes(), content_type)
            else:
                self._reply(404, {"error": "not found"})
        except (OSError, ValueError, RuntimeError) as exc:
            self._reply(400, {"error": str(exc)})

    def do_POST(self) -> None:
        path = self._authorize()
        if path is None:
            return
        if path not in ("/api/start", "/api/pick-audio", "/api/pick-folder",
                        "/api/workspace", "/api/clear-results", "/api/reveal",
                        "/api/storage", "/api/drop-match"):
            self._reply(404, {"error": "not found"})
            return
        try:
            types = self.headers.get_all("Content-Type", [])
            if len(types) != 1 or types[0].split(";", 1)[0].strip().lower() != "application/json":
                raise ValueError("Content-Type must be application/json")
            lengths = self.headers.get_all("Content-Length", [])
            if self.headers.get_all("Transfer-Encoding") or len(lengths) != 1:
                raise ValueError("one Content-Length and no Transfer-Encoding required")
            if not lengths[0].isascii() or not lengths[0].isdecimal():
                raise ValueError("invalid Content-Length")
            length = int(lengths[0])
            if length > MAX_REQUEST_BYTES:
                self._reply(413, {"error": "request too large"})
                return
            if length == 0:
                raise ValueError("JSON body required")
            data = self.rfile.read(length)
            if len(data) != length:
                raise ValueError("incomplete request body")
            payload = json.loads(data.decode("utf-8"))
            if path == "/api/clear-results":
                self._reply(200, self.server.controller.clear_results(payload))
                return
            if path == "/api/workspace":
                self._reply(200, self.server.controller.save_editor(payload))
                return
            if path == "/api/drop-match":
                self._reply(200, {"paths": match_drop(payload)})
                return
            if path == "/api/storage":
                if not isinstance(payload, dict) or set(payload) != {"revision"}:
                    raise ValueError("expected revision")
                self._reply(200, self.server.controller.storage(payload["revision"]))
                return
            if path == "/api/reveal":
                if sys.platform != "win32" or not isinstance(payload, dict) or set(payload) != {
                    "index", "output_root"
                }:
                    raise ValueError("expected Windows queue result index and output_root")
                mov = self.server.controller.published_mov(payload["index"], payload["output_root"])
                self._reply(200, {"ok": True, "foreground": reveal_file(mov)})
                return
            if path in {"/api/pick-audio", "/api/pick-folder"}:
                folder = path == "/api/pick-folder"
                if folder and payload != {}:
                    raise ValueError("expected empty folder request")
                if not folder and (
                    not isinstance(payload, dict) or set(payload) != {"multiple"}
                    or not isinstance(payload["multiple"], bool)
                ):
                    raise ValueError("expected only a boolean multiple flag")
                if self.server.controller.snapshot()["busy"] or not self.server.picker_lock.acquire(
                    blocking=False
                ):
                    raise BusyError("queue or file picker already active")
                try:
                    cancelled = self._disconnected
                    if folder:
                        paths = pick_audio(multiple=False, cancelled=cancelled, folder=True)
                    else:
                        paths = pick_audio(multiple=payload["multiple"], cancelled=cancelled)
                    self._reply(200, {"paths": paths})
                finally:
                    self.server.picker_lock.release()
                return
            self._reply(202, self.server.controller.start(payload))
        except (BusyError, FileExistsError) as exc:
            self._reply(409, {"error": str(exc)})
        except (OSError, ValueError, RuntimeError) as exc:
            self._reply(400, {"error": str(exc)})

    def do_OPTIONS(self) -> None:
        if self._authorize() is not None:
            self._reply(405, {"error": "method not allowed"})

    do_HEAD = do_OPTIONS
    do_PUT = do_OPTIONS
    do_DELETE = do_OPTIONS
    do_PATCH = do_OPTIONS


def create_server(controller: LocalGUIController, port: int = 8765) -> LocalGUIServer:
    """Bind only IPv4 loopback; port zero supports safe ephemeral test servers."""
    if isinstance(port, bool) or not isinstance(port, int) or not 0 <= port <= 65535:
        raise ValueError("port must be between 0 and 65535")
    return LocalGUIServer(controller, port)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument(
        "--data-root",
        help="trusted existing data root; offers fresh children under its output directory",
    )
    parser.add_argument(
        "--python", type=Path, default=Path(sys.executable),
        help="trusted existing Python 3.12 executable; no installation attempted",
    )
    parser.add_argument("--ffmpeg", type=Path, help="trusted existing absolute FFmpeg path")
    parser.add_argument("--ffprobe", type=Path, help="trusted existing absolute ffprobe path")
    args = parser.parse_args(argv)
    try:
        if bool(args.ffmpeg) != bool(args.ffprobe):
            raise ValueError("supply both --ffmpeg and --ffprobe, or neither")
        for label in ("python", "ffmpeg", "ffprobe"):
            selected = getattr(args, label)
            if selected is not None and (not selected.is_absolute() or not selected.is_file()):
                raise ValueError(f"--{label} must name an existing absolute executable path")
        controller = LocalGUIController(
            data_root=args.data_root,
            state_dir=Path.home() / ".ewp-waveform" / "state",
            execution_options=ExecutionOptions(
                python=args.python, ffmpeg=args.ffmpeg, ffprobe=args.ffprobe,
            )
        )
        try:
            server = create_server(controller, port=args.port)
        except BaseException:
            controller.close_admission()
            raise
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    try:
        url = f"http://127.0.0.1:{server.server_port}/#{server.token}"
        print(f"Local waveform UI: {url}", flush=True)
        print(
            "Keep this server running until all jobs finish. "
            "Closing the browser does not cancel jobs."
        )
        if not args.no_browser:
            webbrowser.open(url)
        server.serve_forever()
    except KeyboardInterrupt:
        print("Waiting for the active queue, if any; no cancellation is performed.", flush=True)
    finally:
        server.server_close()
        while True:
            try:
                controller.wait()
                break
            except KeyboardInterrupt:
                print("Still waiting; active jobs cannot be cancelled by this server.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
