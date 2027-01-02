"""Real local GUI HTTP requests reuse the ordinary production CPU queue."""

from __future__ import annotations

import json
import shutil
import sys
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


@pytest.mark.parametrize("aurora", [False, True])
def test_reference_gui_ribbons(tmp_path: Path, aurora: bool) -> None:
    root = tmp_path / "output"
    jobs = []
    for i, name in enumerate(("ribbon-scaled", "ribbon-centered")):
        audio = tmp_path / f"episode-{i}.wav"
        write_mono(audio, frequency=330)
        jobs.append({"preset": "ribbon-aurora" if aurora else name, "audio": str(audio),
                     **({"color": ("#00AEEF", "#F2C55B")[i]} if aurora else {})})
    controller = LocalGUIController()
    controller.save_editor({"revision": 0, "editor": {
        "output": str(root), "queued": jobs, "idle_percent": 2, "preview": True,
    }})
    controller.start({"jobs": jobs, "output_root": str(root), "revision": 1})
    with pytest.raises(RuntimeError):
        controller.clear_results({"revision": 2, "index": None})
    controller.wait(120)
    for index, job in enumerate(controller.snapshot()["jobs"]):
        assert job["state"] == "SUCCEEDED", job
        result = json.loads(Path(job["result_json"]).read_bytes())
        assert not result_payload_errors(result)
        assert result["normalization"]["mode"] == "reference"
        assert result["normalization"]["soft_clip"] is False
        assert result["normalization"]["gain"] > 0
        if aurora:
            assert result["resolved_visual_config"]["color"] == jobs[index]["color"]
            assert result["analysis"]["render_pix_fmt"] == "rgba"
            assert not result["resolved_performance_config"]["ribbon_finish_lut"]
            assert result["analysis"]["ribbon_appearance"]["aurora_revision"] == 1
        else:
            assert result["performance"]["extras"]["ribbon_finish_lut"]["qualification"]["passed"]
        assert result["resolved_visual_config"]["fixed_axis_recipe"]["idle_activity"] == .02
        assert Path(job["preview"]).is_file()
        _transparent_mov(Path(job["mov"]), "ffmpeg", "ffprobe", 6)


@pytest.mark.parametrize(("same_style", "bad_index", "colored"), [
    (False, None, False), (False, 0, False), (False, 1, False), (True, None, False),
    (True, 1, False), (False, None, True),
])
def test_gui_http_real_ordered_presets_and_input_failure(
    tmp_path: Path, same_style: bool, bad_index: int | None, colored: bool,
) -> None:
    trailing = "" if sys.platform == "win32" else " "
    inputs = tmp_path / (" wejście Łódź with spaces" + trailing)
    inputs.mkdir()
    first, second = inputs / " pierwsze żółć.wav", inputs / " drugie źródło.wav"
    if colored:
        first = inputs / "Odcinek 01 - głos.wav"
    ordered = [first, second]
    if same_style or colored:
        ordered.append(inputs / " A trzecie.wav")
    for index, source in enumerate(ordered):
        if index == bad_index:
            source.write_bytes(b"not a WAV: controlled recoverable input failure")
        else:
            write_mono(source, frequency=330 + index * 220)
    sources = [(identity(p), p.stat().st_mtime_ns) for p in ordered]
    root = tmp_path / (" fresh GUI output" + trailing)
    data = tmp_path / "Dane Łódź"
    (data / "output").mkdir(parents=True)
    preset = "iuris-ribbon-refined-production"
    presets = (
        [preset] * len(ordered) if same_style else ["iuris-ribbon-refined", "iuris-moving-mouth"]
    )
    colors = ["#F2C558", "#3D5D73", "#C7E6EC"]
    if colored:
        presets = [preset, "iuris-moving-mouth", preset]
    controller = LocalGUIController(
        execution_options=ExecutionOptions(timeout_seconds=45, max_growth_gib=0.125),
        data_root=data,
    )
    server = create_server(controller, port=0)
    assert server.server_address[0] == "127.0.0.1"
    serving = threading.Thread(target=server.serve_forever, daemon=True)
    serving.start()
    base = f"http://127.0.0.1:{server.server_port}"

    # Most endpoints return JSON objects. /api/history returns an array.
    def request(path: str, payload: dict[str, Any] | None = None) -> tuple[int, Any]:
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
            query = "?mode=same-style" if same_style else "?mode=queue"
            _, suggestion = request("/api/output-suggestion" + query)
            root = Path(suggestion["output_root"])
            assert root.parent == data / "output" and not root.exists()
            if same_style:
                assert root.name.startswith(preset)
        payload: dict[str, Any] = {"output_root": str(root)}
        if same_style:
            payload["audio"] = [str(p) for p in ordered]
        else:
            payload["jobs"] = [
                {"audio": str(p), "preset": name} for p, name in zip(ordered, presets, strict=True)
            ]
            if colored:
                for i in range(2):
                    payload["jobs"][i]["color"] = colors[i].lower()
                _, saved = request("/api/workspace", {"revision": 0, "editor": {
                    "queued": payload["jobs"], "output": str(root), "preview": True,
                    "idle_percent": 3,
                }})
                payload["revision"] = saved["revision"]
        start = time.monotonic()
        status, accepted = request("/api/start", payload)
        assert status == 202 and accepted["busy"]
        assert [j["audio"] for j in accepted["jobs"]] == [str(p) for p in ordered]
        assert accepted["output_root"] == str(root)
        assert time.monotonic() - start < 3  # admission is not a synchronous render
        with pytest.raises(HTTPError) as busy:
            request("/api/start", payload)
        assert busy.value.code == 409
        snapshots = []
        first_held = None
        visible: dict[Path, dict[str, Any]] = {}
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            tick = time.monotonic()
            _, state = request("/api/state")
            assert time.monotonic() - tick < 3
            snapshots.append(state)
            if state["jobs"][0]["state"] == "SUCCEEDED" and first_held is None:
                first_held = frozen_tree(root / "tracks/01/output", root / "logs/01")
                if colored:
                    for kind in ("mov", "result_json", "preview"):
                        path = Path(state["jobs"][0][kind])
                        visible[path] = identity(path)
            if not state["busy"]:
                break
            time.sleep(0.05)
        else:
            pytest.fail("GUI queue did not finish within bounded test time")
        assert any(s["busy"] for s in snapshots)
        assert any(j["state"] == "RUNNING" for s in snapshots for j in s["jobs"])
        assert [j["state"] for j in state["jobs"]] == [
            "FAILED" if index == bad_index else "SUCCEEDED" for index in range(len(ordered))
        ], state
        controller.wait(5)
        with pytest.raises(ValueError, match="already open"):
            LocalGUIController(data_root=data)
        if bad_index != 0:
            assert first_held == frozen_tree(root / "tracks/01/output", root / "logs/01")
            assert visible == {path: identity(path) for path in visible}
        ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
        assert ffmpeg and ffprobe
        previous_end = 0
        publications = []
        for index, job in enumerate(state["jobs"], 1):
            logs = root / "logs" / f"{index:02d}"
            cli = json.loads((logs / "ordinary-cli/result.json").read_bytes())
            assert cli["shutdown_verified"]
            assert (logs / "ordinary-cli/command.json").stat().st_mtime_ns >= previous_end
            previous_end = (logs / "ordinary-cli/result.json").stat().st_mtime_ns
            selected = json.loads((logs / "request.json").read_bytes())
            assert selected["audio"] == sources[index - 1][0]
            if presets[index - 1] == preset:
                assert Path(selected["base_performance"]["path"]).name == "ribbon-lut.toml"
                assert "CPU serial/LUT" in selected["mode"]
            else:
                assert selected["effective_preset"]["name"] == presets[index - 1]
            assert Path(selected["preset"]["path"]).stem == presets[index - 1]
            if job["state"] == "FAILED":
                assert job["error"] and "Traceback" not in job["error"]
                assert "Check" in job["error"] or "check" in job["error"]
                assert str(logs) in job["error"]
                assert job["log_path"] == str(logs / "failure.json")
                failure = json.loads((logs / "failure.json").read_bytes())["error"]
                assert "Traceback" in failure
                diagnostics = (logs / "ordinary-cli/stderr.txt").read_bytes().decode(
                    errors="replace",
                )
                assert "Traceback" in diagnostics
                assert "command failed" in failure
                assert not job["mov"] and not job["result_json"]
                assert not (logs / "publication.json").exists()
                continue
            publication = json.loads((logs / "publication.json").read_bytes())
            assert job["log_path"] == str(logs)
            assert job["mov"] == publication["output"]["path"]
            assert job["result_json"] == publication["result_json"]
            result = json.loads(Path(job["result_json"]).read_bytes())
            assert result_payload_errors(result) == []
            assert result["preset"]["name"] == presets[index - 1]
            assert result["resolved_performance_config"]["jobs"] == 1
            uses_lut = presets[index - 1] == preset
            assert result["resolved_performance_config"]["ribbon_finish_lut"] is uses_lut
            if colored:
                assert result["resolved_visual_config"]["color"] == colors[index - 1]
                assert ("--waveform-color" in selected["argv"]) == (index <= 2)
            if uses_lut:
                assert publication["lut_qualified"]
                lut = result["performance"]["extras"]["ribbon_finish_lut"]
                assert lut["qualification"]["passed"]
            _transparent_mov(Path(job["mov"]), ffmpeg, ffprobe, 6)
            if colored:
                if uses_lut:
                    assert result["resolved_visual_config"]["fixed_axis_recipe"][
                        "idle_activity"
                    ] == 0.03
                else:
                    assert "--idle-activity" not in selected["argv"]
                viewing = Path(job["preview"])
                master = Path(job["mov"])
                assert viewing.parent == master.parent == root / "output"
                assert viewing.stem == master.stem
                assert Path(job["result_json"]) == master.with_name(master.stem + "_results.json")
                assert result["outputs"][0]["path"] == str(master)
                assert not list((root / "tracks").glob("*/output/*/*.mov"))
                assert publication["preview"] == identity(viewing)
                assert viewing.suffix == ".mp4"
                probe = json.loads((logs / "preview-probe/stdout.txt").read_bytes())
                stream, = probe["streams"]
                assert stream["codec_name"] == "h264" and stream["pix_fmt"] == "yuv420p"
                assert int(stream["nb_read_frames"]) == 6
            else:
                assert not job["preview"] and "preview" not in publication
            publications.append(publication)
        assert sources == [(identity(p), p.stat().st_mtime_ns) for p in ordered]
        held = frozen_tree(root)
        with pytest.raises(HTTPError) as collision:
            request("/api/start", payload)
        assert collision.value.code == 409
        assert frozen_tree(root) == held
        if colored:
            # Start a one-item batch with MP4 off. The preceding mixed batch
            # stays independently available after the new run and a restart.
            following = tmp_path / "next"
            previous = request("/api/workspace")[1]
            row = payload["jobs"][0]
            _, saved = request("/api/workspace", {"revision": previous["revision"], "editor": {
                "queued": [row], "output": str(following), "preview": False,
            }})
            request("/api/start", {"revision": saved["revision"], "jobs": [row],
                                   "output_root": str(following)})
            controller.wait(60)
            new_job, = request("/api/state")[1]["jobs"]
            assert new_job["state"] == "SUCCEEDED" and not new_job["preview"]
            assert Path(new_job["mov"]).parent == following / "output"
            assert not list(following.rglob("*.mp4"))
            history = request("/api/history")[1]
            assert isinstance(history, list)
            earlier, = history
            assert isinstance(earlier, dict)
            assert earlier["jobs"] == state["jobs"]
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
    restored = LocalGUIController(data_root=data)
    try:
        assert restored.snapshot() == controller.snapshot()
        if colored:
            assert restored.history() == [earlier]
        else:
            assert restored.snapshot() == state
        for index, row in enumerate(state["jobs"]):
            if row["state"] == "SUCCEEDED":
                assert restored.published_mov(index, str(root)) == Path(row["mov"])
                with pytest.raises(ValueError):
                    restored.published_mov(index, str(tmp_path))
        assert frozen_tree(root) == held
    finally:
        restored.close_admission()
