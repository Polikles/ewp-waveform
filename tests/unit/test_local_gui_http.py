"""Exercise the real loopback HTTP server; never launch a renderer."""

from __future__ import annotations

import argparse
import http.client
import json
import sys
from collections.abc import Iterator
from pathlib import Path
from threading import Event, Thread
from urllib.parse import quote

import pytest

from ewp_waveform import gui, native_picker
from ewp_waveform.application import production_render as production
from ewp_waveform.application.local_gui import LocalGUIController
from ewp_waveform.native_picker import _parse_selection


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


def test_independent_servers_reject_cross_tokens_and_keep_distinct_plans(tmp_path: Path) -> None:
    roots = [tmp_path / name for name in ("left", "right")]
    for root in roots:
        (root / "output").mkdir(parents=True)
    with (
        gui.create_server(LocalGUIController(data_root=roots[0]), port=0) as a,
        gui.create_server(LocalGUIController(data_root=roots[1]), port=0) as b,
    ):
        assert a.server_port != b.server_port
        assert a.token != b.token
        threads = [Thread(target=s.serve_forever, daemon=True) for s in (a, b)]
        for thread in threads:
            thread.start()
        try:
            for own, other, name in ((a, b, "left"), (b, a, "right")):
                body = json.dumps({"revision": 0, "editor": {"plans": {name: {}}}}).encode()
                headers = {"Content-Type": "application/json"}
                wrong = {**headers, "X-Waveform-Token": other.token}
                assert request(own, "/api/workspace", headers=wrong)[0] == 403
                for selected, code in ((wrong, 403), (headers, 200)):
                    status, _, _ = request(
                        own, "/api/workspace", headers=selected, method="POST", body=body,
                    )
                    assert status == code
        finally:
            for instance in (a, b):
                instance.shutdown()
            for thread in threads:
                thread.join(5)
    for root in roots:
        restored = LocalGUIController(data_root=root)
        saved = restored.workspace()
        restored.close_admission()
        assert saved["revision"] == 1
        assert list(saved["editor"]["plans"]) == [root.name]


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


@pytest.mark.parametrize("path", ["/api/state", "/api/presets", "/api/browse", "/api/start",
                                  "/api/workspace", "/api/clear-results",
                                  "/api/reveal", "/api/pick-folder",
                                  "/api/history",
                                  "/api/drop-match", "/api/storage"])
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
    for name in ("index.html", "app.js", "style.css", "gear.svg"):
        (tmp_path / name).write_text(f"controlled {name}")
    (tmp_path / "private.txt").write_text("must not be served")
    monkeypatch.setattr(gui, "WEB_ROOT", tmp_path)
    for path in ("/", "/index.html", "/app.js", "/style.css", "/gear.svg"):
        status, headers, body = request(server, path, auth=False)
        assert status == 200 and body.startswith(b"controlled")
        assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]
    assert request(server, "/api/history", auth=False)[0] == 403
    assert request(server, "/api/history")[2] == b"[]"
    for path in ("/private.txt", "/../private.txt", "/%2e%2e/private.txt", "/assets/app.js"):
        assert request(server, path)[0] == 404


def test_native_picker_only_returns_paths_and_requires_token(
    server: gui.LocalGUIServer, monkeypatch: pytest.MonkeyPatch,
) -> None:
    paths = [rf"D:\Łódź\odcinek {i}.wav" for i in range(53)]
    calls = []

    def pick(*, multiple: bool, cancelled: object) -> list[str]:
        calls.append(multiple)
        return paths if multiple else paths[:1]

    monkeypatch.setattr(gui, "pick_audio", pick)

    def post(data: object, auth: bool = True) -> tuple[int, dict[str, str], bytes]:
        return request(
            server, "/api/pick-audio", method="POST", auth=auth,
            body=json.dumps(data).encode(), headers={"Content-Type": "application/json"},
        )

    assert post({"multiple": True}, auth=False)[0] == 403
    for data in ({}, {"multiple": 1}, {"multiple": True, "path": "x"}, ["x"]):
        assert post(data)[0] == 400
    with server.picker_lock:
        assert post({"multiple": True})[0] == 409
    assert not calls
    for multiple in (True, False):
        status, _, body = post({"multiple": multiple})
        assert status == 200 and json.loads(body) == {"paths": paths if multiple else paths[:1]}
    assert calls == [True, False]
    assert _parse_selection(json.dumps(paths), True) == paths
    assert _parse_selection("[]", False) == []
    for invalid in (paths, ["relative.wav"], [r"D:\audio.txt"], [3], "file.wav"):
        with pytest.raises(ValueError):
            _parse_selection(json.dumps(invalid), False)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows desktop adapter")
def test_powershell_winforms_with_controlled_selection(monkeypatch: pytest.MonkeyPatch) -> None:
    # Exercise the actual Windows PowerShell, WinForms configuration, JSON and UTF-8
    # transport without requiring interaction with a live modal dialog in CI.
    script = native_picker._DIALOG.replace(
        "$dialog.ShowDialog($owner)", "[System.Windows.Forms.DialogResult]::OK",
    ).replace(
        "@($dialog.FileNames)",
        r"@(1..$(if ($dialog.Multiselect) { 53 } else { 1 }) | "
        r"ForEach-Object { 'D:\Łódź\źródło ' + $_ + '.wav' })",
    )
    monkeypatch.setattr(native_picker, "_DIALOG", script)
    paths = [rf"D:\Łódź\źródło {i}.wav" for i in range(1, 54)]
    assert native_picker.pick_audio(multiple=False) == paths[:1]
    assert native_picker.pick_audio(multiple=True) == paths
    monkeypatch.setattr(native_picker, "_DIALOG", native_picker._DIALOG.replace(
        "[System.Windows.Forms.DialogResult]::OK", "[System.Windows.Forms.DialogResult]::Cancel", 1,
    ))
    assert native_picker.pick_audio(multiple=True) == []


def test_picker_timeout_releases_lock(
    server: gui.LocalGUIServer, monkeypatch: pytest.MonkeyPatch,
) -> None:
    def failed(**kwargs: object) -> list[str]:
        raise RuntimeError("Picker timeout")

    monkeypatch.setattr(gui, "pick_audio", failed)
    options = {"Content-Type": "application/json"}
    for code in (400, 200):
        assert request(server, "/api/pick-audio", method="POST", headers=options,
                       body=b'{"multiple":true}')[0] == code
        assert not server.picker_lock.locked()
        monkeypatch.setattr(gui, "pick_audio", lambda **kwargs: [])


def test_disconnected_write_does_not_send_a_second_response(
    server: gui.LocalGUIServer, monkeypatch: pytest.MonkeyPatch,
) -> None:
    writes = []

    def disconnected(handler: gui.LocalGUIHandler) -> None:
        writes.append(1)
        raise ConnectionAbortedError(10053, "disconnected")

    monkeypatch.setattr(gui.LocalGUIHandler, "end_headers", disconnected)
    with pytest.raises(http.client.RemoteDisconnected):
        request(server)
    assert writes == [1]


def test_long_unicode_backlog_is_metadata_only(
    server: gui.LocalGUIServer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    jobs = [
        {"audio": str(tmp_path / ("ł" * 60 + f" {i}.wav")), "preset": production.PRESET.stem}
        for i in range(53)
    ]
    body = json.dumps({"jobs": jobs, "output_root": str(tmp_path / "out")}).encode()
    assert len(body) > 16 * 1024

    def refuse(*args: object) -> None:
        raise ValueError("input unavailable: controlled refusal")

    monkeypatch.setattr(production, "_render_one", refuse)
    status, _, data = request(
        server, "/api/start", method="POST", body=body,
        headers={"Content-Type": "application/json"},
    )
    assert status == 202
    assert [job["audio"] for job in json.loads(data)["jobs"]] == [j["audio"] for j in jobs]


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
    catalog = json.loads(body)
    assert catalog["baseline"] == production.PRESET.stem
    assert catalog["colors"][catalog["baseline"]] == "#C7E6EC"


@pytest.mark.parametrize("body,headers,expected", [
    (b"{}", {}, 400),
    (b"{}", {"Content-Type": "text/plain"}, 400),
    (b"not json", {"Content-Type": "application/json"}, 400),
    (b"\xff", {"Content-Type": "application/json"}, 400),
    (b"[]", {"Content-Type": "application/json"}, 400),
    (b"{}", {"Content-Type": "application/json", "Transfer-Encoding": "chunked"}, 400),
    (b"x", {"Content-Type": "application/json", "Content-Length": str(gui.MAX_REQUEST_BYTES + 1)},
     413),
])
def test_mutation_body_contract(
    server: gui.LocalGUIServer, body: bytes, headers: dict[str, str], expected: int
) -> None:
    assert request(server, "/api/start", method="POST", body=body, headers=headers)[0] == expected
    assert not server.controller.snapshot()["busy"]


def test_header_refusal_while_client_still_writing(server: gui.LocalGUIServer) -> None:
    for _ in range(24):
        status, _, body = request(
            server, "/api/start", method="POST", body=b"{}",
            headers={"Content-Type": "application/json", "Transfer-Encoding": "chunked"},
        )
        assert status == 400 and "Transfer-Encoding" in json.loads(body)["error"]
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
        "jobs": [{"audio": str(tmp_path / name), "preset": "iuris-default"}
                 for name in ("missing.wav", "other.wav")],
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
