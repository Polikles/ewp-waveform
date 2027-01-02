"""Real competing GUI processes on one local checkpoint. No browser or media."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from ewp_waveform import gui
from ewp_waveform.application.local_gui import LocalGUIController


def _workspace(url: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    target = urlsplit(url)
    assert target.hostname == "127.0.0.1" and target.port and target.fragment
    connection = HTTPConnection(target.hostname, target.port, timeout=10)
    try:
        body = json.dumps(payload).encode() if payload is not None else None
        connection.request(
            "POST" if body else "GET", "/api/workspace", body=body,
            headers={"X-Waveform-Token": target.fragment, "Content-Type": "application/json"},
        )
        response = connection.getresponse()
        assert response.status == 200
        result = json.loads(response.read())
        assert isinstance(result, dict)
        return result
    finally:
        connection.close()


def test_racing_servers_and_abrupt_exit(tmp_path: Path) -> None:
    data = tmp_path / "Wspólna kolejka"
    (data / "output").mkdir(parents=True)
    source = str(Path(gui.__file__).resolve().parents[1])
    environment = {**os.environ, "PYTHONPATH": source}
    command = [sys.executable, "-B", "-m", "ewp_waveform.gui", "--no-browser",
               "--port", "0", "--data-root", str(data)]
    children: list[subprocess.Popen[bytes]] = []
    with ThreadPoolExecutor(max_workers=2) as pool:
        try:
            for _ in range(2):
                children.append(subprocess.Popen(
                    command, cwd=tmp_path, env=environment,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                ))
            lines = [pool.submit(p.stdout.readline) for p in children if p.stdout]
            started = [bool(line.result(timeout=30)) for line in lines]
            assert sorted(started) == [False, True]
            loser = children[started.index(False)]
            assert loser.wait(timeout=10) == 2
            assert loser.stderr and b"already open" in loser.stderr.read()
            line = lines[started.index(True)].result()
            url = line.decode().strip().removeprefix("Local waveform UI: ")
            assert _workspace(url)["revision"] == 0
            saved = _workspace(url, {"revision": 0, "editor": {"plans": {"Próba": {}}}})
            checkpoint = data / "state/Waveform queue.json"
            original = checkpoint.read_bytes()
            again = subprocess.run(
                command, cwd=tmp_path, env=environment,
                capture_output=True, timeout=30, check=False,
            )
            assert again.returncode == 2 and not again.stdout and b"already open" in again.stderr
            assert checkpoint.read_bytes() == original
        finally:
            for child in children:
                if child.poll() is None:
                    child.kill()
                child.wait(timeout=10)
                if child.stdout:
                    child.stdout.close()
                if child.stderr:
                    child.stderr.close()
    restarted = LocalGUIController(data_root=data)
    try:
        assert restarted.workspace() == saved
        assert list(saved["editor"]["plans"]) == ["Próba"]
        assert checkpoint.read_bytes() == original
    finally:
        restarted.close_admission()
