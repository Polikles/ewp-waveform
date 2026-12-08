"""Real local GUI HTTP requests reuse the ordinary production CPU queue."""

from __future__ import annotations

import json
import shutil
import threading
import time
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from ewp_waveform.application.local_gui import ExecutionOptions, LocalGUIController
from ewp_waveform.application.portable_experiments_state import identity
from ewp_waveform.application.results import result_payload_errors
from ewp_waveform.gui import create_server
from tests.integration.test_production_mixed_styles import _transparent_mov
from tests.integration.test_production_queue import frozen_tree
from tests.integration.test_production_render_cli import write_mono


@pytest.mark.parametrize("bad_index", [None, 0, 1])
def test_gui_http_real_mixed_presets_and_input_failure(
    tmp_path: Path, bad_index: int | None
) -> None:
    inputs = tmp_path / " wejście Łódź with spaces "
    inputs.mkdir()
    first, second = inputs / " pierwsze żółć.wav", inputs / " drugie źródło.wav"
    for index, source in enumerate((first, second)):
        if index == bad_index:
            source.write_bytes(b"not a WAV: controlled recoverable input failure")
        else:
            write_mono(source, frequency=330 + index * 220)
    sources = [(identity(p), p.stat().st_mtime_ns) for p in (first, second)]
    root = tmp_path / " fresh GUI output "
    data = tmp_path / "Dane Łódź"
    (data / "output").mkdir(parents=True)
    presets = ["iuris-ribbon-refined", "iuris-moving-mouth"]
    controller = LocalGUIController(
        execution_options=ExecutionOptions(timeout_seconds=45, max_growth_gib=0.125),
        data_root=data,
    )
    server = create_server(controller, port=0)
    assert server.server_address[0] == "127.0.0.1"
    serving = threading.Thread(target=server.serve_forever, daemon=True)
    serving.start()
    base = f"http://127.0.0.1:{server.server_port}"

    def request(path: str, payload: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
        req = Request(
            base + path,
            data=json.dumps(payload).encode() if payload is not None else None,
            headers={"X-Waveform-Token": server.token, "Content-Type": "application/json"},
        )
        with urlopen(req, timeout=5) as response:
            return response.status, json.loads(response.read())

    try:
        _, catalog = request("/api/presets")
        assert set(presets) <= set(catalog["presets"])
        if bad_index is None:
            _, suggestion = request("/api/output-suggestion")
            root = Path(suggestion["output_root"])
            assert root.parent == data / "output" and not root.exists()
        payload = {
            "jobs": [{"audio": str(p), "preset": preset} for p, preset in zip(
                (first, second), presets, strict=True
            )],
            "output_root": str(root),
        }
        start = time.monotonic()
        status, accepted = request("/api/start", payload)
        assert status == 202 and accepted["busy"]
        assert [j["audio"] for j in accepted["jobs"]] == [str(first), str(second)]
        assert accepted["output_root"] == str(root)
        assert time.monotonic() - start < 3  # admission is not a synchronous render
        with pytest.raises(HTTPError) as busy:
            request("/api/start", payload)
        assert busy.value.code == 409
        snapshots = []
        first_held = None
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            tick = time.monotonic()
            _, state = request("/api/state")
            assert time.monotonic() - tick < 3
            snapshots.append(state)
            if state["jobs"][0]["state"] == "SUCCEEDED" and first_held is None:
                first_held = frozen_tree(root / "tracks/01/output", root / "logs/01")
            if not state["busy"]:
                break
            time.sleep(0.05)
        else:
            pytest.fail("GUI queue did not finish within bounded test time")
        assert any(s["busy"] for s in snapshots)
        assert any(j["state"] == "RUNNING" for s in snapshots for j in s["jobs"])
        assert [j["state"] for j in state["jobs"]] == [
            "FAILED" if index == bad_index else "SUCCEEDED" for index in range(2)
        ], state
        if bad_index != 0:
            assert first_held == frozen_tree(root / "tracks/01/output", root / "logs/01")
        ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
        assert ffmpeg and ffprobe
        previous_end = 0
        publications = []
        for index, job in enumerate(state["jobs"], 1):
            logs = root / "logs" / f"{index:02d}"
            cli = json.loads((logs / "ordinary-cli/result.json").read_text())
            assert cli["shutdown_verified"]
            assert (logs / "ordinary-cli/command.json").stat().st_mtime_ns >= previous_end
            previous_end = (logs / "ordinary-cli/result.json").stat().st_mtime_ns
            selected = json.loads((logs / "request.json").read_text())
            assert selected["effective_preset"]["name"] == presets[index - 1]
            assert Path(selected["preset"]["path"]).stem == presets[index - 1]
            if job["state"] == "FAILED":
                assert job["error"] and "Traceback" not in job["error"]
                assert "Check" in job["error"] or "check" in job["error"]
                assert str(logs) in job["error"]
                failure = json.loads((logs / "failure.json").read_text())["error"]
                assert "Traceback" in failure
                diagnostics = (logs / "ordinary-cli/stderr.txt").read_text()
                assert "Traceback" in diagnostics
                assert "command failed" in failure
                assert not job["mov"] and not job["result_json"]
                assert not (logs / "publication.json").exists()
                continue
            publication = json.loads((logs / "publication.json").read_text())
            assert job["mov"] == publication["output"]["path"]
            assert job["result_json"] == publication["result_json"]
            result = json.loads(Path(job["result_json"]).read_text())
            assert result_payload_errors(result) == []
            assert result["preset"]["name"] == presets[index - 1]
            assert result["resolved_performance_config"]["jobs"] == 1
            assert not result["resolved_performance_config"]["ribbon_finish_lut"]
            _transparent_mov(Path(job["mov"]), ffmpeg, ffprobe, 6)
            publications.append(publication)
        assert sources == [(identity(p), p.stat().st_mtime_ns) for p in (first, second)]
        held = frozen_tree(root)
        with pytest.raises(HTTPError) as collision:
            request("/api/start", payload)
        assert collision.value.code == 409
        assert frozen_tree(root) == held
        (tmp_path / "gui-summary.json").write_text(json.dumps({
            "status": "PASSED", "state": state, "publications": publications,
            "responsive_snapshots": len(snapshots), "source_unchanged": True,
            "first_publication_preserved": bad_index != 0, "sequential_cli_intervals": True,
            "collision_preserved": True,
        }, indent=2))
    finally:
        controller.wait(120)
        server.shutdown()
        server.server_close()
        serving.join(5)
