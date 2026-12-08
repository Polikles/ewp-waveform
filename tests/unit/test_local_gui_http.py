"""Exercise the real loopback HTTP server; never launch a renderer."""

from __future__ import annotations

import argparse
import http.client
import json
from collections.abc import Iterator
from pathlib import Path
from threading import Event, Thread
from urllib.parse import quote

import pytest

from ewp_waveform import gui
from ewp_waveform.application import production_render as production
from ewp_waveform.application.local_gui import LocalGUIController


@pytest.fixture
def server() -> Iterator[gui.LocalGUIServer]:
    instance = gui.create_server(LocalGUIController(), port=0)
    thread = Thread(target=instance.serve_forever, daemon=True)
    thread.start()
    try:
        yield instance
    finally:
        instance.shutdown()
        instance.server_close()
        thread.join(5)
        instance.controller.wait(5)


def request(
    server: gui.LocalGUIServer, path: str = "/api/state", *, method: str = "GET",
    headers: dict[str, str] | None = None, body: bytes | None = None, auth: bool = True,
) -> tuple[int, dict[str, str], bytes]:
    connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
    selected = {"X-Waveform-Token": server.token} if auth else {}
    selected.update(headers or {})
    try:
        connection.request(method, path, body=body, headers=selected)
        response = connection.getresponse()
        return response.status, dict(response.getheaders()), response.read()
    finally:
        connection.close()


def test_loopback_token_no_cors_and_snapshot(server: gui.LocalGUIServer) -> None:
    assert server.server_address[0] == "127.0.0.1"
    status, headers, body = request(server)
    assert status == 200 and json.loads(body) == {
        "busy": False, "jobs": [], "error": "", "output_root": "",
    }
    assert headers["Cache-Control"] == "no-store"
    assert not any(key.lower().startswith("access-control-") for key in headers)
    assert len(server.token) >= 32
    other = gui.create_server(LocalGUIController(), port=0)
    try:
        assert other.token != server.token
    finally:
        other.server_close()


@pytest.mark.parametrize("path", ["/api/state", "/api/presets", "/api/browse", "/api/start"])
@pytest.mark.parametrize("token", [None, "wrong"])
def test_unauthenticated_api_forbidden(
    server: gui.LocalGUIServer, path: str, token: str | None
) -> None:
    headers = {} if token is None else {"X-Waveform-Token": token}
    assert request(server, path, headers=headers, auth=False)[0] == 403


@pytest.mark.parametrize("headers", [
    {"Host": "evil.example:8765"}, {"Host": "localhost:8765"}, {"Host": "127.0.0.1"},
    {"Origin": "https://evil.example"}, {"Origin": "null"}, {"Sec-Fetch-Site": "cross-site"},
    {"Sec-Fetch-Site": "same-site"},
])
@pytest.mark.parametrize("path", ["/api/state", "/"])
def test_bad_host_or_cross_origin_forbidden(
    server: gui.LocalGUIServer, headers: dict[str, str], path: str
) -> None:
    assert request(server, path, headers=headers)[0] == 403


def test_same_origin_and_absolute_request_target(server: gui.LocalGUIServer) -> None:
    origin = f"http://127.0.0.1:{server.server_port}"
    assert request(server, headers={"Origin": origin, "Sec-Fetch-Site": "same-origin"})[0] == 200
    assert request(server, origin + "/api/state")[0] == 403
    assert request(
        server, "http://[bad", headers={"Host": f"127.0.0.1:{server.server_port}"}
    )[0] == 403


def test_duplicate_host_and_token_forbidden(server: gui.LocalGUIServer) -> None:
    for duplicate in ("Host", "X-Waveform-Token"):
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        try:
            connection.putrequest("GET", "/api/state", skip_host=True)
            connection.putheader("Host", f"127.0.0.1:{server.server_port}")
            connection.putheader("X-Waveform-Token", server.token)
            connection.putheader(duplicate, "duplicate")
            connection.endheaders()
            response = connection.getresponse()
            assert response.status == 403
            response.read()
        finally:
            connection.close()


def test_exact_static_whitelist(
    server: gui.LocalGUIServer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Backend asset dispatch is tested independently of the frontend author's files.
    for name in ("index.html", "app.js", "style.css"):
        (tmp_path / name).write_text(f"controlled {name}")
    (tmp_path / "private.txt").write_text("must not be served")
    monkeypatch.setattr(gui, "WEB_ROOT", tmp_path)
    for path in ("/", "/index.html", "/app.js", "/style.css"):
        status, headers, body = request(server, path, auth=False)
        assert status == 200 and body.startswith(b"controlled")
        assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]
    for path in ("/private.txt", "/../private.txt", "/%2e%2e/private.txt", "/assets/app.js"):
        assert request(server, path)[0] == 404


def test_browse_and_builtin_presets(server: gui.LocalGUIServer, tmp_path: Path) -> None:
    status, _, body = request(server, "/api/browse?path=")
    assert status == 200 and json.loads(body)["path"] == str(Path.home().resolve())
    (tmp_path / "space name.MP3").write_bytes(b"not decoded")
    (tmp_path / "secret.txt").write_text("not exposed")
    path = "/api/browse?path=" + quote(str(tmp_path), safe="")
    status, _, body = request(server, path)
    assert status == 200
    assert json.loads(body)["entries"] == [{
        "name": "space name.MP3", "path": str(tmp_path / "space name.MP3"), "directory": False,
    }]
    assert request(server, "/api/browse?path=relative")[0] == 400
    assert request(server, path + "&path=another")[0] == 400
    assert request(server, "/api/browse?path=" + quote(str(tmp_path / "missing")))[0] == 400
    status, _, body = request(server, "/api/presets")
    assert status == 200 and "iuris-moving-mouth" in json.loads(body)["presets"]


@pytest.mark.parametrize("body,headers,expected", [
    (b"{}", {}, 400),
    (b"{}", {"Content-Type": "text/plain"}, 400),
    (b"not json", {"Content-Type": "application/json"}, 400),
    (b"\xff", {"Content-Type": "application/json"}, 400),
    (b"[]", {"Content-Type": "application/json"}, 400),
    (b"{}", {"Content-Type": "application/json", "Transfer-Encoding": "chunked"}, 400),
    (b"x" * (gui.MAX_REQUEST_BYTES + 1), {"Content-Type": "application/json"}, 413),
])
def test_mutation_body_contract(
    server: gui.LocalGUIServer, body: bytes, headers: dict[str, str], expected: int
) -> None:
    assert request(server, "/api/start", method="POST", body=body, headers=headers)[0] == expected
    assert not server.controller.snapshot()["busy"]


def test_start_accepted_immediate_busy_and_existing_collision(
    server: gui.LocalGUIServer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    entered, release = Event(), Event()

    def render(args: argparse.Namespace, source: Path, media: Path, evidence: Path) -> None:
        entered.set()
        assert release.wait(5)
        raise ValueError("controlled input failure; no renderer invoked")

    monkeypatch.setattr(production, "_render_one", render)
    selected = {
        "jobs": [{"audio": str(tmp_path / "missing.wav"), "preset": "iuris-default"}] * 2,
        "output_root": str(tmp_path / "out"),
    }
    body = json.dumps(selected).encode()
    headers = {"Content-Type": "application/json"}
    try:
        status, _, response = request(
            server, "/api/start", method="POST", body=body, headers=headers
        )
        assert status == 202 and json.loads(response)["busy"]
        assert entered.wait(5)
        state = json.loads(request(server)[2])
        assert state["busy"] and state["jobs"][0]["state"] == "RUNNING"
        assert request(server, "/api/start", method="POST", body=body, headers=headers)[0] == 409
    finally:
        release.set()
        server.controller.wait(5)
    assert not json.loads(request(server)[2])["busy"]
    assert request(server, "/api/start", method="POST", body=body, headers=headers)[0] == 409


@pytest.mark.parametrize("method", ["OPTIONS", "PUT", "DELETE", "PATCH", "HEAD"])
def test_no_cross_origin_preflight_or_other_mutations(
    server: gui.LocalGUIServer, method: str
) -> None:
    assert request(server, "/api/start", method=method, auth=False)[0] == 403
    assert request(server, "/api/start", method=method)[0] == 405


def test_http_shutdown_does_not_cancel_worker(
    server: gui.LocalGUIServer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    entered, release = Event(), Event()

    def render(args: argparse.Namespace, source: Path, media: Path, evidence: Path) -> None:
        entered.set()
        assert release.wait(5)
        raise ValueError("controlled input failure; no renderer invoked")

    monkeypatch.setattr(production, "_render_one", render)
    try:
        server.controller.start({
            "jobs": [{"audio": str(tmp_path / "missing.wav"), "preset": "iuris-default"}] * 2,
            "output_root": str(tmp_path / "out"),
        })
        assert entered.wait(5)
        server.shutdown()
        server.server_close()
        assert server.controller.snapshot()["busy"]
        worker = server.controller._worker
        assert worker is not None and worker.is_alive() and not worker.daemon
    finally:
        release.set()
        server.controller.wait(5)
    assert not server.controller.snapshot()["busy"]
