"""Exercise the setup verifier's real CPU HTTP/render/probe/alpha path on this OS."""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from ewp_waveform.installed_setup import smoke


def test_installer_setup_real_cpu_smoke(tmp_path: Path) -> None:
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("real CPU verifier requires explicit fixture tools")
    result = smoke(
        {"python": sys.executable, "ffmpeg": ffmpeg, "ffprobe": ffprobe},
        tmp_path / "setup smoke - żółć",
    )
    assert result["ok"] and result["loopback_ready"] and result["sequential_workers"]
    assert result["input_immutable"]
    assert result["production_policy"] == "sequential CPU / ProRes 4444 / ribbon-lut"
    assert result["native_windows_qualification"] == "not-run"
    assert len(result["publications"]) == 2
    for publication in result["publications"]:
        assert publication["probe"]["codec_name"] == "prores"
        assert publication["alpha_min"] == 0 and publication["alpha_max"] > 0
        assert Path(publication["mov"]).is_file()


def test_real_smoke_subprocess_protocol_manager_consumption_and_proxy_bypass(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("real CPU verifier requires explicit fixture tools")
    # This listener records only request metadata, never token values, and never
    # forwards a request anywhere. Both it and the real GUI are IPv4 loopback.
    proxy_hits: list[tuple[str, str, bool]] = []

    class RecordingProxy(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            proxy_hits.append((self.command, self.path, "X-Waveform-Token" in self.headers))
            self.send_response(502)
            self.end_headers()

        do_POST = do_GET

        def log_message(self, format: str, *args: Any) -> None:
            pass

    proxy = ThreadingHTTPServer(("127.0.0.1", 0), RecordingProxy)
    serving = threading.Thread(target=proxy.serve_forever, daemon=True)
    serving.start()
    proxy_url = f"http://127.0.0.1:{proxy.server_port}"
    for key in ("http_proxy", "HTTP_PROXY", "ALL_PROXY", "all_proxy"):
        monkeypatch.setenv(key, proxy_url)
    for key in ("no_proxy", "NO_PROXY"):
        monkeypatch.setenv(key, "")
    root = Path(__file__).resolve().parents[2]
    selection = tmp_path / "selection.json"
    selection.write_text(
        json.dumps(
            {
                "python": sys.executable,
                "ffmpeg": ffmpeg,
                "ffprobe": ffprobe,
            }
        ),
        encoding="utf-8",
    )
    # Only installed admission is mocked: checkout cannot satisfy private-wheel
    # origins. The actual CLI/report wrapper and complete CPU smoke run in a
    # fresh isolated interpreter. Parent runs full admission on the rebuilt wheel.
    script = """
import sys
sys.path.insert(0, sys.argv.pop(1))
from ewp_waveform import installed_setup as setup
def verify(selection):
    print('checkout admission fixture diagnostic')
    return {'ok': True, 'native_windows_qualification': 'not-run',
            'scope': 'mocked admission; actual CPU smoke protocol regression'}
setup.verify = verify
raise SystemExit(setup.main())
"""

    def command(work: Path) -> list[str]:
        return [
            sys.executable,
            "-I",
            "-B",
            "-c",
            script,
            str(root / "src"),
            "--selection",
            str(selection),
            "--smoke-root",
            str(work),
        ]

    try:
        observed = subprocess.run(
            command(tmp_path / "real CLI smoke - żółć"),
            cwd=tmp_path,
            capture_output=True,
            timeout=180,
            check=False,
        )
        assert observed.returncode == 0, observed.stdout.decode() + observed.stderr.decode()
        # Consume complete stdout bytes directly, exactly as the production
        # manager does. Progress must stay on the separately captured stderr.
        payload = json.loads(observed.stdout)
        assert b"checkout admission fixture diagnostic" in observed.stderr
        assert b"Input 1/2:" in observed.stderr and b"Batch: 2 succeeded" in observed.stderr
        assert b"Input 1/2:" not in observed.stdout
        assert payload["ok"] and payload["smoke"]["ok"]
        assert len(payload["smoke"]["publications"]) == 2
        assert payload["native_windows_qualification"] == "not-run"
        assert payload["smoke"]["native_windows_qualification"] == "not-run"
        assert proxy_hits == []

        spec = importlib.util.spec_from_file_location(
            "installer_protocol_consumer", root / "installer/manager.py"
        )
        assert spec and spec.loader
        manager = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(manager)
        # A second real smoke also exercises manager.run's actual subprocess,
        # environment sanitization, capture and strict json.loads boundary.
        report_bytes = manager.run(command(tmp_path / "real manager smoke - żółć"), tmp_path)
        consumed = json.loads(report_bytes)
        assert consumed["ok"] and consumed["smoke"]["ok"]
        assert consumed["smoke"]["loopback_ready"]
        assert consumed["smoke"]["sequential_workers"] and consumed["smoke"]["input_immutable"]
        assert len(consumed["smoke"]["publications"]) == 2
        assert consumed["smoke"]["native_windows_qualification"] == "not-run"
        assert proxy_hits == []
    finally:
        proxy.shutdown()
        proxy.server_close()
        serving.join()
