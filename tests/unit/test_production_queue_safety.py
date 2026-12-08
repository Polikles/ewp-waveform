"""Controlled queue faults; no subprocess, media decode, or installer is admitted."""

from __future__ import annotations

import argparse
import errno
import json
import os
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from ewp_waveform.application import portable_experiments_state as state
from ewp_waveform.application import production_render as production
from ewp_waveform.application.portable_experiments_process import (
    MonitorFailureError,
    ProcessOwnershipError,
    ResourceAdmissionError,
    StorageObservationError,
)

GLOBAL_ERRORS = (
    ProcessOwnershipError,
    ResourceAdmissionError,
    StorageObservationError,
    MonitorFailureError,
)


def queue_argv(tmp_path: Path, sources: list[Path]) -> list[str]:
    return [
        *(arg for source in sources for arg in ("--audio", str(source))),
        "--python",
        sys.executable,
        "--output-root",
        str(tmp_path / "batch"),
        "--evidence-root",
        str(tmp_path / "logs"),
    ]


def source_files(tmp_path: Path) -> list[Path]:
    sources = [tmp_path / f"source-{index}.wav" for index in range(3)]
    for source in sources:
        source.write_bytes(b"controlled fixture; never decoded")
    return sources


@pytest.mark.parametrize("error_type", GLOBAL_ERRORS)
@pytest.mark.parametrize("prior_success", [False, True])
def test_typed_global_fault_stops_queue(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    error_type: type[Exception],
    prior_success: bool,
) -> None:
    sources = source_files(tmp_path)
    attempted: list[Path] = []
    stop_index = int(prior_success)

    def render(args: argparse.Namespace, source: Path, media: Path, evidence: Path) -> None:
        attempted.append(source)
        if source == sources[stop_index]:
            raise error_type("controlled global fault")

    monkeypatch.setattr(production, "_render_one", render)
    assert production.main(queue_argv(tmp_path, sources)) == (6 if prior_success else 2)
    assert attempted == sources[: stop_index + 1]
    streams = capsys.readouterr()
    assert f"{stop_index} succeeded, 1 failed, {2 - stop_index} not attempted" in streams.out
    assert "controlled global fault" in streams.err


@pytest.mark.parametrize("error_number", [errno.ENOSPC, errno.EIO, errno.EDQUOT])
@pytest.mark.parametrize("site", ["monitor", "admission.json", "environment.json"])
def test_raw_storage_fault_in_real_render_one_stops_queue(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    error_number: int,
    site: str,
) -> None:
    sources = source_files(tmp_path)
    checks: list[Path] = []
    commands: list[Path] = []
    real_save = state.save

    def check(evidence: Path, media: Path, limits: dict[str, Any]) -> dict[str, Any]:
        checks.append(evidence)
        if site == "monitor":
            raise OSError(error_number, "injected accounting I/O failure")
        return {}

    def save(path: Path, value: Any) -> None:
        if path.name == site:
            raise OSError(error_number, "injected evidence persistence failure")
        real_save(path, value)

    def command(argv: list[str], folder: Path, **kwargs: Any) -> dict[str, Any]:
        commands.append(folder)
        folder.mkdir(parents=True)
        (folder / "stdout.txt").write_text("{}", encoding="utf-8")
        return {"returncode": 0, "error": None, "shutdown_verified": True}

    monkeypatch.setattr(production, "check_budget", check)
    monkeypatch.setattr(production, "save", save)
    monkeypatch.setattr(production, "run_command", command)
    assert production.main(queue_argv(tmp_path, sources)) == 2
    assert checks == [tmp_path / "logs/01"]
    assert commands == ([tmp_path / "logs/01/runtime"] if site == "environment.json" else [])
    assert not (tmp_path / "batch/tracks/02").exists()
    assert "0 succeeded, 1 failed, 2 not attempted" in capsys.readouterr().out


@pytest.mark.parametrize("error_type", [ValueError, RuntimeError, TypeError])
def test_unexpected_direct_monitor_error_is_typed_global_and_stops_queue(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    error_type: type[Exception],
) -> None:
    sources = source_files(tmp_path)
    observed: list[Exception] = []
    original = error_type("controlled monitor defect")
    real_render = production._render_one

    def check(*args: Any) -> dict[str, Any]:
        raise original

    def render(args: argparse.Namespace, source: Path, media: Path, evidence: Path) -> None:
        try:
            real_render(args, source, media, evidence)
        except Exception as exc:
            observed.append(exc)
            raise

    monkeypatch.setattr(production, "check_budget", check)
    monkeypatch.setattr(production, "_render_one", render)
    assert production.main(queue_argv(tmp_path, sources)) == 2
    assert len(observed) == 1 and isinstance(observed[0], MonitorFailureError)
    assert observed[0].__cause__ is original
    assert not (tmp_path / "batch/tracks/02").exists()
    assert "0 succeeded, 1 failed, 2 not attempted" in capsys.readouterr().out


@pytest.mark.parametrize("local_fault", ["input", "command"])
def test_failure_log_io_fault_promotes_otherwise_local_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    local_fault: str,
) -> None:
    sources = source_files(tmp_path)
    commands: list[Path] = []
    real_save = state.save
    real_identity = state.identity

    def identity(path: Path) -> dict[str, Any]:
        if local_fault == "input":
            raise ValueError("controlled local input rejection")
        return real_identity(path)

    def save(path: Path, value: Any) -> None:
        if path.name == "failure.json":
            raise OSError(errno.ENOSPC, "controlled failure-log fault")
        real_save(path, value)

    def command(argv: list[str], folder: Path, **kwargs: Any) -> dict[str, Any]:
        commands.append(folder)
        return {
            "returncode": 3,
            "error": None,
            "stdout": "controlled local command rejection",
            "stderr": "",
            "shutdown_verified": True,
        }

    monkeypatch.setattr(production, "identity", identity)
    monkeypatch.setattr(production, "save", save)
    monkeypatch.setattr(production, "check_budget", lambda *args: {})
    monkeypatch.setattr(production, "run_command", command)
    assert production.main(queue_argv(tmp_path, sources)) == 2
    assert commands == ([tmp_path / "logs/01/runtime"] if local_fault == "command" else [])
    assert not (tmp_path / "batch/tracks/02").exists()
    streams = capsys.readouterr()
    assert "controlled failure-log fault" in streams.err
    assert "0 succeeded, 1 failed, 2 not attempted" in streams.out


@pytest.mark.parametrize("error_type", GLOBAL_ERRORS)
def test_failure_log_fault_preserves_original_typed_global_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error_type: type[Exception]
) -> None:
    source = source_files(tmp_path)[0]
    args = production.parser().parse_args(queue_argv(tmp_path, [source]))
    original = error_type("original global owner")
    real_save = state.save

    def check(*args: Any) -> dict[str, Any]:
        raise original

    def save(path: Path, value: Any) -> None:
        if path.name == "failure.json":
            raise OSError(errno.EIO, "secondary logging fault")
        real_save(path, value)

    monkeypatch.setattr(production, "check_budget", check)
    monkeypatch.setattr(production, "save", save)
    with pytest.raises(error_type) as caught:
        production._render_one(args, source, tmp_path / "media", tmp_path / "evidence")
    assert caught.value is original


@pytest.mark.parametrize("unreadable", [False, True])
def test_missing_or_unreadable_source_is_local(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    unreadable: bool,
) -> None:
    sources = source_files(tmp_path)
    if not unreadable:
        sources[0] = tmp_path / "missing.wav"
    real_identity = state.identity
    checked: list[Path] = []
    commands: list[Path] = []

    def identity(path: Path) -> dict[str, Any]:
        checked.append(path)
        if unreadable and path == sources[0]:
            raise PermissionError(errno.EACCES, "controlled unreadable source", str(path))
        return real_identity(path)

    def command(argv: list[str], folder: Path, **kwargs: Any) -> dict[str, Any]:
        commands.append(folder)
        return {
            "returncode": 3,
            "error": None,
            "stdout": "controlled local rejection",
            "stderr": "",
            "shutdown_verified": True,
        }

    monkeypatch.setattr(production, "identity", identity)
    monkeypatch.setattr(production, "check_budget", lambda *args: {})
    monkeypatch.setattr(production, "run_command", command)
    assert production.main(queue_argv(tmp_path, sources)) == 2
    assert commands == [tmp_path / "logs/02/runtime", tmp_path / "logs/03/runtime"]
    assert sources[1:] == checked[-2:]
    assert "0 succeeded, 3 failed, 0 not attempted" in capsys.readouterr().out


def test_105_controlled_inputs_keep_order_independent_slots_and_never_rerun(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # Deliberately not 105 media renders: only queue/path orchestration is real.
    sources = [Path(f"speaker-{index}/same.wav") for index in range(1, 106)]
    attempted: list[tuple[Path, Path, Path]] = []

    def render(args: argparse.Namespace, source: Path, media: Path, evidence: Path) -> None:
        attempted.append((source, media, evidence))
        media.mkdir(parents=True)
        evidence.mkdir()
        (media / "marker.json").write_text(json.dumps({"source": str(source)}), encoding="utf-8")
        if source == sources[49]:
            raise ValueError("controlled input-local failure")

    monkeypatch.setattr(production, "_render_one", render)
    argv = queue_argv(tmp_path, sources)
    assert production.main(argv) == 6
    assert attempted == [
        (source, tmp_path / "batch/tracks" / f"{index:02d}", tmp_path / "logs" / f"{index:02d}")
        for index, source in enumerate(sources, 1)
    ]
    assert Counter(source for source, _, _ in attempted) == Counter(sources)
    assert len({media for _, media, _ in attempted}) == 105
    for index in (1, 99, 100, 105):
        assert json.loads(
            (tmp_path / "batch/tracks" / f"{index:02d}" / "marker.json").read_text()
        ) == {"source": str(sources[index - 1])}
    held = {
        path: (path.read_bytes(), path.stat().st_mtime_ns)
        for path in (tmp_path / "batch").rglob("*")
        if path.is_file()
    }
    assert "104 succeeded, 1 failed, 0 not attempted" in capsys.readouterr().out
    assert production.main(argv) == 2
    assert len(attempted) == 105
    assert held == {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in held}


def test_source_device_io_error_is_not_an_input_local_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    sources = source_files(tmp_path)
    checked: list[Path] = []

    def identity(path: Path) -> dict[str, Any]:
        checked.append(path)
        raise OSError(errno.EIO, "controlled source device fault")

    def command(*args: Any, **kwargs: Any) -> Any:
        pytest.fail("source device failure must stop before any command")

    monkeypatch.setattr(production, "identity", identity)
    monkeypatch.setattr(production, "check_budget", lambda *args: {})
    monkeypatch.setattr(production, "run_command", command)
    assert production.main(queue_argv(tmp_path, sources)) == 2
    assert checked == sources[:1]
    assert not (tmp_path / "batch/tracks/02").exists()
    assert "0 succeeded, 1 failed, 2 not attempted" in capsys.readouterr().out


def test_not_directory_source_is_local(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    sources = source_files(tmp_path)
    commands: list[Path] = []

    def command(argv: list[str], folder: Path, **kwargs: Any) -> dict[str, Any]:
        commands.append(folder)
        return {
            "returncode": 3,
            "error": None,
            "stdout": "controlled local rejection",
            "stderr": "",
            "shutdown_verified": True,
        }

    monkeypatch.setattr(production, "check_budget", lambda *args: {})
    monkeypatch.setattr(production, "run_command", command)
    selected = [sources[0] / "not-a-directory.wav", sources[1]]
    assert production.main(queue_argv(tmp_path, selected)) == 2
    assert commands == [tmp_path / "logs/02/runtime"]
    assert "0 succeeded, 2 failed, 0 not attempted" in capsys.readouterr().out


def test_real_save_fsync_failure_stops_before_next_input(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    sources = source_files(tmp_path)
    syncs: list[int] = []

    def fsync(fd: int) -> None:
        syncs.append(fd)
        raise OSError(errno.EIO, "controlled fsync fault")

    def command(*args: Any, **kwargs: Any) -> Any:
        pytest.fail("failed evidence fsync must stop before any command")

    monkeypatch.setattr(os, "fsync", fsync)
    monkeypatch.setattr(production, "check_budget", lambda *args: {})
    monkeypatch.setattr(production, "run_command", command)
    assert production.main(queue_argv(tmp_path, sources)) == 2
    assert len(syncs) == 2  # Admission and best-effort failure evidence both failed.
    assert not (tmp_path / "batch/tracks/02").exists()
    assert "0 succeeded, 1 failed, 2 not attempted" in capsys.readouterr().out


def test_broken_secondary_diagnostic_preserves_primary_ownership_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = source_files(tmp_path)[0]
    args = production.parser().parse_args(queue_argv(tmp_path, [source]))
    original = ProcessOwnershipError("original shutdown unverified")

    def check(*args: Any) -> dict[str, Any]:
        raise original

    def save(path: Path, value: Any) -> None:
        raise OSError(errno.ENOSPC, "controlled failed failure-log write")

    def broken_print(*args: Any, **kwargs: Any) -> None:
        raise BrokenPipeError("controlled diagnostic stream fault")

    monkeypatch.setattr(production, "check_budget", check)
    monkeypatch.setattr(production, "save", save)
    monkeypatch.setattr(production, "print", broken_print, raising=False)
    with pytest.raises(ProcessOwnershipError) as caught:
        production._render_one(args, source, tmp_path / "media", tmp_path / "evidence")
    assert caught.value is original
