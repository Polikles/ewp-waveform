"""Local queue recovery and effective-job equivalence."""

from __future__ import annotations

import json
import wave
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from typing import Any

import pytest

from ewp_waveform.application.frame_progress import read_percent, write_frames
from ewp_waveform.application.gui_publication import deliver_job
from ewp_waveform.application.gui_workspace import Workspace
from ewp_waveform.application.local_gui import BusyError, LocalGUIController, match_drop
from ewp_waveform.application.portable_experiments_state import identity
from tests.unit.test_local_gui_output import data_root


def test_exclude_before_recovery_and_release_on_load_error(tmp_path: Path) -> None:
    root = data_root(tmp_path)
    state = root / "state"
    state.mkdir()
    first = LocalGUIController(data_root=root)
    checkpoint = state / "Waveform queue.json"
    checkpoint.write_bytes(b"malformed")
    with pytest.raises(ValueError, match="already open"):
        LocalGUIController(state_dir=state)
    first.close_admission()
    with pytest.raises(ValueError, match="Invalid saved queue"):
        LocalGUIController(data_root=root)
    assert checkpoint.read_bytes() == b"malformed"
    Workspace(revision=7).write(checkpoint)
    second = LocalGUIController(state_dir=state)
    assert second.workspace()["revision"] == 7
    first.close_admission()
    with pytest.raises(ValueError, match="already open"):
        LocalGUIController(data_root=root)
    with pytest.raises(BusyError):
        first.save_editor({"revision": 0, "editor": {}})
    second.close_admission()


def test_relative_state_directory_stays_with_its_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    other = tmp_path / "second"
    other.mkdir()
    monkeypatch.chdir(tmp_path)
    owner = LocalGUIController(state_dir=Path("state"))
    try:
        monkeypatch.chdir(other)
        with pytest.raises(ValueError, match="already open"):
            LocalGUIController(state_dir=tmp_path / "state")
        saved = owner.save_editor({"revision": 0, "editor": {"plans": {"first": {}}}})
        assert not (other / "state").exists()
    finally:
        owner.close_admission()
    restored = LocalGUIController(state_dir=tmp_path / "state")
    try:
        assert restored.workspace() == saved
    finally:
        restored.close_admission()


def test_shutdown_keeps_ownership_until_final_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = data_root(tmp_path)
    entered, finish = Event(), Event()

    def render(*args: Any, **kwargs: Any) -> None:
        entered.set()
        assert finish.wait(10)
        raise ValueError("controlled failure")

    monkeypatch.setattr("ewp_waveform.application.production_render._render_one", render)
    controller = LocalGUIController(data_root=root)
    try:
        controller.start({"audio": [str(tmp_path / "input.wav")],
                          "output_root": str(tmp_path / "batch")})
        assert entered.wait(10)
        controller.close_admission()
        with pytest.raises(ValueError, match="already open"):
            LocalGUIController(data_root=root)
    finally:
        finish.set()
        controller.wait(10)
    recovered = LocalGUIController(data_root=root)
    assert recovered.snapshot()["jobs"][0]["state"] == "FAILED"
    recovered.close_admission()


def test_lock_path_is_never_truncated_or_followed(tmp_path: Path) -> None:
    state = tmp_path / "state"
    state.mkdir()
    lock = state / "Waveform queue.lock"
    lock.write_bytes(b"unrelated file")
    with pytest.raises(ValueError, match="lock"):
        LocalGUIController(state_dir=state)
    assert lock.read_bytes() == b"unrelated file"
    lock.unlink()
    other = tmp_path / "other"
    other.touch()
    lock.hardlink_to(other)
    with pytest.raises(ValueError, match="lock"):
        LocalGUIController(state_dir=state)
    assert other.read_bytes() == b""


@pytest.mark.parametrize("suffix", [".mov", ".mp4", "_results.json"])
def test_batch_delivery_never_overwrites_or_consumes_on_collision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, suffix: str,
) -> None:
    media = tmp_path / "tracks/01"
    output = tmp_path / "output"
    output.mkdir()
    existing = output / ("01 - recording" + suffix)
    existing.write_bytes(b"hold")
    master = media / "output/episode/recording.mov"
    preview = media / "previews/recording.mp4"
    result = master.with_name("recording_results.json")
    for path in (master, preview):
        path.parent.mkdir(parents=True)
        path.write_bytes(b"new")
    result.write_text(json.dumps({"outputs": [{"path": str(master)}]}))
    summary = {"output": identity(master), "preview": identity(preview), "result_json": str(result)}
    monkeypatch.setattr("ewp_waveform.application.gui_publication.result_payload_errors",
                        lambda _: [])
    with pytest.raises(FileExistsError):
        deliver_job(media, output, summary)
    assert existing.read_bytes() == b"hold" and list(output.iterdir()) == [existing]
    assert master.read_bytes() == preview.read_bytes() == b"new"


def test_plans_profiles_and_clear_only_state(tmp_path: Path) -> None:
    root = data_root(tmp_path)
    gui = LocalGUIController(data_root=root)
    choice = {"preset": gui.catalog()["baseline"], "color": "#00AEEF"}
    row = {**choice, "audio": str(tmp_path / "missing.wav")}
    options = {"preview": True, "reserve": 25.0, "idle_percent": 4}
    editor = {"plans": {"Próba": {**options, "draft": [row], "queued": [row]}},
              "profiles": {"Głos": {**choice, **options}}}
    with pytest.raises(ValueError):
        gui.save_editor({"revision": 0, "editor": {"plans": {"X": {"queued": [
            {**row, "audio": "relative.wav"}]}}}})
    saved = gui.save_editor({"revision": 0, "editor": editor})
    for label in ("one", "two"):
        gui.start({"audio": [row["audio"]], "output_root": str(tmp_path / label)})
        gui.wait(10)
    sentinel = tmp_path / "two" / "keep.mov"
    sentinel.parent.mkdir(exist_ok=True)
    sentinel.write_bytes(b"keep")
    gui.close_admission()
    gui = LocalGUIController(data_root=root)
    assert gui.workspace()["editor"] == saved["editor"]
    with pytest.raises(BusyError):
        gui.clear_results({"revision": 2, "index": None})
    with pytest.raises(ValueError):
        gui.clear_results({"revision": 3, "index": -1})
    gui.clear_results({"revision": 3, "index": 0})
    assert gui.snapshot()["output_root"] == str(tmp_path / "one")
    assert not gui.history()
    gui.clear_results({"revision": 4, "index": None})
    gui.close_admission()
    gui = LocalGUIController(data_root=root)
    assert not gui.snapshot()["jobs"] and not gui.history()
    assert gui.workspace() == {**saved, "revision": 5}
    assert sentinel.read_bytes() == b"keep"
    gui.close_admission()


def test_recover_editor_and_terminal_results(tmp_path: Path) -> None:
    root = data_root(tmp_path)
    controller = LocalGUIController(data_root=root)
    baseline = controller.catalog()["baseline"]
    first = {"audio": str(tmp_path / "Łukasz.wav"), "preset": baseline}
    second = {**first, "color": "#00AEEF"}
    output = str(tmp_path / "new")
    editor = {
        "draft": [second], "queued": [first], "output": output, "lang": "en",
        "defaults": {"preset": baseline}, "profiles": {"Żółty": {"preset": baseline}},
    }
    saved = controller.save_editor({"revision": 0, "editor": editor})
    assert saved["revision"] == 1
    with pytest.raises(BusyError):
        controller.save_editor({"revision": 0, "editor": editor})
    controller.close_admission()
    again = LocalGUIController(data_root=root)
    assert again.workspace() == saved
    assert not Path(output).exists()
    with pytest.raises(BusyError):
        again.start({"jobs": [first], "revision": 0, "output_root": output})
    again.start({"jobs": [first], "revision": 1, "output_root": output})
    again.wait(10)
    again.close_admission()
    final = LocalGUIController(data_root=root)
    assert final.snapshot() == again.snapshot()
    assert final.snapshot()["jobs"][0]["state"] == "FAILED"
    restored = final.workspace()["editor"]
    assert restored["queued"] == [] and restored["draft"] == [second]
    assert restored["lang"] == "en" and restored["profiles"] == editor["profiles"]
    assert restored["output"] == ""
    final.close_admission()


def test_previous_queue_survives_another_batch_and_restart(tmp_path: Path) -> None:
    root = data_root(tmp_path)
    controller = LocalGUIController(data_root=root)
    for label in ("first", "second"):
        controller.start({"audio": [str(tmp_path / "missing.wav")],
                          "output_root": str(tmp_path / label)})
        controller.wait(10)
    controller.close_admission()
    restored = LocalGUIController(data_root=root)
    assert restored.snapshot()["output_root"] == str(tmp_path / "second")
    previous, = restored.history()
    assert previous["output_root"] == str(tmp_path / "first")
    assert previous["jobs"][0]["state"] == "FAILED"
    restored.save_editor({"revision": 2, "editor": {"reserve": 11e9 / 1024**3}})
    assert restored.history() == [previous]
    with pytest.raises(ValueError):
        restored.published_mov(0, previous["output_root"])
    restored.close_admission()


def test_interrupted_jobs_never_restart(tmp_path: Path) -> None:
    root = data_root(tmp_path)
    controller = LocalGUIController(data_root=root)
    output = str(tmp_path / "unused")
    controller.start({"audio": [str(tmp_path / f"{n}.wav") for n in range(2)],
                      "output_root": output})
    controller.wait(10)
    controller.close_admission()
    checkpoint = root / "state" / "Waveform queue.json"
    state = json.loads(checkpoint.read_text("utf-8"))
    state["jobs"][0]["state"] = "RUNNING"
    state["jobs"][1]["state"] = "QUEUED"
    checkpoint.write_text(json.dumps(state), encoding="utf-8")
    recovered = LocalGUIController(data_root=root)
    restarted = recovered.snapshot()
    recovered.close_admission()
    assert not restarted["busy"] and "interrupt" in restarted["error"].lower()
    assert [job["state"] for job in restarted["jobs"]] == ["INTERRUPTED", "NOT_ATTEMPTED"]
    checkpoint.write_bytes(b"broken")
    with pytest.raises(ValueError):
        LocalGUIController(data_root=root)
    assert checkpoint.read_bytes() == b"broken"


def test_identical_effective_choices_dispatch_once(tmp_path: Path) -> None:
    controller = LocalGUIController()
    catalog = controller.catalog()
    first = {"audio": str(tmp_path / "one.wav"), "preset": catalog["baseline"]}
    jobs = [
        first, {**first, "color": "#c7e6ec"}, {**first, "color": "#00aeef"},
        {**first, "preset": "iuris-moving-mouth"}, first,
    ]
    accepted = controller.start({"jobs": jobs, "output_root": str(tmp_path / "new")})
    controller.wait(10)
    assert [job["color"] for job in accepted["jobs"]] == [None, "#00AEEF", None]
    assert accepted["duplicates"] == [2, 5]
    assert len(controller.snapshot()["jobs"]) == 3


def test_disk_plan_and_refusal_before_any_dispatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "long.wav"
    with wave.open(str(source), "wb") as stream:
        stream.setparams((1, 1, 100, 0, "NONE", ""))
        stream.writeframes(bytes(49 * 60 * 100))
    controller = LocalGUIController()
    row = {"audio": str(source), "preset": controller.catalog()["baseline"]}
    output = str(tmp_path / "fresh")
    editor = {"queued": [row, row], "output": output, "reserve": 30}
    monkeypatch.setattr("shutil.disk_usage", lambda _: SimpleNamespace(free=100 * 1024**3))
    controller.save_editor({"revision": 0, "editor": editor})
    plan = controller.storage(1)
    assert 71 < plan["output"] < 72 and plan["scratch"] > plan["output"]
    assert plan["reserve"] == 30 and plan["required"] > 170
    with pytest.raises(ValueError, match="Insufficient space"):
        controller.start({"jobs": [row, row], "output_root": output, "revision": 1})
    assert not Path(output).exists() and not controller.snapshot()["jobs"]
    with pytest.raises(ValueError):
        controller.save_editor({"revision": 1, "editor": {**editor, "reserve": 9}})


def test_frame_telemetry_never_claims_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    scratch = tmp_path / "tmp"
    scratch.mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TMPDIR", str(scratch))
    assert read_percent(tmp_path) is None
    write_frames(300, 1200)
    assert read_percent(tmp_path) == 25
    write_frames(1200, 1200)
    assert read_percent(tmp_path) == 99
    (scratch / "frame-count").write_bytes(b"bad")
    assert read_percent(tmp_path) is None


def test_drop_requires_matching_local_metadata(tmp_path: Path) -> None:
    recording = tmp_path / "Głos.wav"
    recording.write_bytes(b"abc")
    item = {"name": recording.name, "size": 3,
            "modified": recording.stat().st_mtime_ns // 1_000_000}
    assert match_drop({"directory": str(tmp_path), "files": [item]}) == [str(recording)]
    for changed in ({"size": 4}, {"modified": 0}, {"data": "xyz"},
                    {"name": "../Głos.wav"}, {"name": str(recording)}):
        with pytest.raises(ValueError):
            match_drop({"directory": str(tmp_path), "files": [{**item, **changed}]})


def test_reveal_is_bound_to_verified_job_and_its_output(tmp_path: Path) -> None:
    controller = LocalGUIController()
    request = {"jobs": [{"audio": str(tmp_path / "gone.wav"), "preset": "iuris-default"}],
               "output_root": str(tmp_path / "out")}
    controller.start(request)
    controller.wait(10)
    for index in (0, -1, True, "0"):
        with pytest.raises(ValueError):
            controller.published_mov(index, request["output_root"])
