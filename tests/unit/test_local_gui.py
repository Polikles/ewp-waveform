"""Local controller and observer unit faults, not render/appearance acceptance."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from threading import Event
from typing import Any

import pytest

from ewp_waveform.application import production_render as production
from ewp_waveform.application.local_gui import (
    BusyError,
    ExecutionOptions,
    LocalGUIController,
    browse,
)
from ewp_waveform.application.portable_experiments_process import (
    MonitorFailureError,
    ProcessOwnershipError,
)


def payload(tmp_path: Path, root: str = "out") -> dict[str, Any]:
    return {
        "jobs": [
            {"audio": str(tmp_path / "missing.wav"), "preset": "iuris-ribbon-refined"},
            {"audio": str(tmp_path / "invalid.mp3"), "preset": "iuris-moving-mouth"},
        ],
        "output_root": str(tmp_path / root),
    }


def test_real_queue_missing_audio_is_entry_local(tmp_path: Path) -> None:
    controller = LocalGUIController()
    accepted = controller.start(payload(tmp_path))
    assert accepted["busy"] and [j["state"] for j in accepted["jobs"]] == ["QUEUED"] * 2
    controller.wait(5)
    state = controller.snapshot()
    assert not state["busy"]
    assert [job["state"] for job in state["jobs"]] == ["FAILED", "FAILED"]
    assert all("input unavailable" in job["error"] for job in state["jobs"])
    assert all(not job["mov"] and not job["result_json"] for job in state["jobs"])
    # Known input-local failures do not fence a later fresh-root request.
    controller.start(payload(tmp_path, "retry"))
    controller.wait(5)
    assert not controller.snapshot()["busy"]


@pytest.mark.parametrize("change", ["count", "relative", "preset_path", "unknown", "extra"])
def test_invalid_structure_is_refused_without_output(tmp_path: Path, change: str) -> None:
    request = payload(tmp_path)
    if change == "count":
        request["jobs"].pop()
    elif change == "relative":
        request["jobs"][0]["audio"] = "relative.wav"
    elif change == "preset_path":
        request["jobs"][0]["preset"] = str(tmp_path / "arbitrary.toml")
    elif change == "unknown":
        request["jobs"][0]["preset"] = "../iuris-default"
    else:
        request["python"] = "/untrusted/python"
    controller = LocalGUIController()
    with pytest.raises(ValueError):
        controller.start(request)
    assert not (tmp_path / "out").exists()
    assert not controller.snapshot()["busy"]


def test_existing_git_source_and_symlink_roots_refused(tmp_path: Path) -> None:
    controller = LocalGUIController()
    request = payload(tmp_path)
    (tmp_path / "out").mkdir()
    with pytest.raises(FileExistsError):
        controller.start(request)
    request["output_root"] = str(production.ROOT / "gui-must-not-create")
    with pytest.raises(ValueError, match="outside Git"):
        controller.start(request)
    request["output_root"] = str(tmp_path / "fresh")
    request["jobs"][0]["audio"] = str(tmp_path / "fresh/source.wav")
    with pytest.raises(ValueError, match="source audio"):
        controller.start(request)
    (tmp_path / "dangling").symlink_to(tmp_path / "not-there", target_is_directory=True)
    request["output_root"] = str(tmp_path / "dangling")
    with pytest.raises(FileExistsError):
        controller.start(request)


def test_running_busy_snapshot_and_known_failure_continues(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    entered, release = Event(), Event()
    seen: list[tuple[str, bool, Path]] = []

    def render(args: argparse.Namespace, source: Path, media: Path, evidence: Path) -> None:
        seen.append((args.job_preset, args.reserve_gib == 10.0, args.python))
        entered.set()
        assert release.wait(5)
        raise ValueError("controlled input failure; no renderer invoked")

    monkeypatch.setattr(production, "_render_one", render)
    options = ExecutionOptions(
        python=tmp_path / "controlled-python", timeout_seconds=1, max_growth_gib=1
    )
    controller = LocalGUIController(execution_options=options)
    try:
        controller.start(payload(tmp_path))
        assert entered.wait(5)
        state = controller.snapshot()
        assert [j["state"] for j in state["jobs"]] == ["RUNNING", "QUEUED"]
        state["jobs"][0]["state"] = "tampered"
        assert controller.snapshot()["jobs"][0]["state"] == "RUNNING"
        with pytest.raises(BusyError):
            controller.start(payload(tmp_path, "other"))
    finally:
        release.set()
        controller.wait(5)
    assert len(seen) == 2
    assert all(reserve and python == options.python for _, reserve, python in seen)
    assert [j["state"] for j in controller.snapshot()["jobs"]] == ["FAILED", "FAILED"]


@pytest.mark.parametrize(
    "error", [ProcessOwnershipError("unverified shutdown"), TypeError("defect")]
)
def test_unknown_or_global_failure_fences_future_queue(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    attempted: list[Path] = []

    def render(args: argparse.Namespace, source: Path, media: Path, evidence: Path) -> None:
        attempted.append(source)
        raise error

    monkeypatch.setattr(production, "_render_one", render)
    controller = LocalGUIController()
    controller.start(payload(tmp_path))
    controller.wait(5)
    state = controller.snapshot()
    assert not state["busy"]
    assert [j["state"] for j in state["jobs"]] == ["FAILED", "NOT_ATTEMPTED"]
    assert len(attempted) == 1
    with pytest.raises(BusyError):
        controller.start(payload(tmp_path, "later"))


@pytest.mark.parametrize("failure", ["start", "success", "failure"])
def test_observer_failure_never_dispatches_next_job(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    attempted: list[Path] = []
    events: list[production.JobEvent] = []

    def render(args: argparse.Namespace, source: Path, media: Path, evidence: Path) -> None:
        attempted.append(source)
        if failure == "failure":
            raise ValueError("controlled input failure")

    def observe(event: production.JobEvent) -> None:
        events.append(event)
        target = {"start": "RUNNING", "success": "SUCCEEDED", "failure": "FAILED"}[failure]
        if event.state == target:
            raise ValueError("controlled observer defect")

    monkeypatch.setattr(production, "_render_one", render)
    argv = [
        "--job", str(tmp_path / "a.wav"), "iuris-default",
        "--job", str(tmp_path / "b.wav"), "iuris-default",
        "--output-root", str(tmp_path / "out"),
    ]
    if failure == "failure":
        with pytest.raises(MonitorFailureError):
            production.main(argv, observer=observe)
    else:
        assert production.main(argv, observer=observe) == 2
    assert len(attempted) == (0 if failure == "start" else 1)
    assert events[-1].index == 2 and events[-1].state == "NOT_ATTEMPTED"


def test_success_callback_only_after_render_returns_and_publication_is_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Controlled artifacts exercise the controller's readback contract only.
    # They are not media and are never presented as render acceptance evidence.
    entered, release = Event(), Event()

    def render(args: argparse.Namespace, source: Path, media: Path, evidence: Path) -> None:
        output = media / "output/unit"
        output.mkdir(parents=True)
        evidence.mkdir(parents=True)
        mov = output / "controlled-not-a-render.mov"
        result = output / "controlled-not-a-result.json"
        mov.write_bytes(b"unit fixture, not media")
        result.write_text("{}")
        (evidence / "publication.json").write_text(json.dumps({
            "status": "SUCCEEDED", "source_unchanged": True,
            "output": {"path": str(mov)}, "result_json": str(result),
        }))
        entered.set()
        assert release.wait(5)

    monkeypatch.setattr(production, "_render_one", render)
    controller = LocalGUIController()
    try:
        controller.start(payload(tmp_path))
        assert entered.wait(5)
        assert controller.snapshot()["jobs"][0]["mov"] == ""
    finally:
        release.set()
        controller.wait(5)
    state = controller.snapshot()
    assert not state["busy"]
    assert [j["state"] for j in state["jobs"]] == ["SUCCEEDED", "SUCCEEDED"]
    assert all(Path(j["mov"]).is_file() and Path(j["result_json"]).is_file() for j in state["jobs"])


def test_provisional_publication_not_exposed_after_final_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def render(args: argparse.Namespace, source: Path, media: Path, evidence: Path) -> None:
        evidence.mkdir(parents=True)
        (evidence / "publication.json").write_text("{}")
        raise ProcessOwnershipError("controlled final-check failure")

    monkeypatch.setattr(production, "_render_one", render)
    controller = LocalGUIController()
    controller.start(payload(tmp_path))
    controller.wait(5)
    assert all(not j["mov"] and not j["result_json"] for j in controller.snapshot()["jobs"])


def test_browser_filters_and_symlinks(tmp_path: Path) -> None:
    (tmp_path / "folder").mkdir()
    for name in ("a.wav", "b.MP3", "private.txt"):
        (tmp_path / name).write_bytes(b"unit fixture")
    (tmp_path / "link.wav").symlink_to(tmp_path / "a.wav")
    listing = browse(str(tmp_path))
    assert [entry["name"] for entry in listing["entries"]] == ["folder", "a.wav", "b.MP3"]
    assert listing["parent"] == str(tmp_path.parent)
    (tmp_path / "linked").symlink_to(tmp_path / "folder", target_is_directory=True)
    with pytest.raises(ValueError, match="symlink"):
        browse(str(tmp_path / "linked"))


def test_admission_refusal_observes_all_not_attempted(tmp_path: Path) -> None:
    events: list[production.JobEvent] = []
    (tmp_path / "exists").mkdir()
    code = production.main([
        "--job", str(tmp_path / "a.wav"), "iuris-default",
        "--job", str(tmp_path / "b.wav"), "iuris-default",
        "--output-root", str(tmp_path / "exists"),
    ], observer=events.append)
    assert code == 2
    assert [(event.index, event.state) for event in events] == [
        (1, "NOT_ATTEMPTED"), (2, "NOT_ATTEMPTED"),
    ]
    assert all("already exists" in event.error for event in events)


def test_missing_publication_fences_following_job(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    attempted: list[Path] = []

    def render(args: argparse.Namespace, source: Path, media: Path, evidence: Path) -> None:
        attempted.append(source)

    monkeypatch.setattr(production, "_render_one", render)
    controller = LocalGUIController()
    controller.start(payload(tmp_path))
    controller.wait(5)
    state = controller.snapshot()
    assert not state["busy"] and len(attempted) == 1
    assert [job["state"] for job in state["jobs"]] == ["FAILED", "NOT_ATTEMPTED"]
    assert all(not job["mov"] and not job["result_json"] for job in state["jobs"])
    with pytest.raises(BusyError):
        controller.start(payload(tmp_path, "later"))


def test_trusted_options_cannot_override_paths_or_reserve() -> None:
    for options in (["--reserve-gib", "0"], ["--output-root", "elsewhere"], ["--python"]):
        with pytest.raises(ValueError):
            LocalGUIController(options=options)
