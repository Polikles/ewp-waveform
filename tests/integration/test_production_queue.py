"""Tiny real publications and real reaped child commands, never full/private media."""

from __future__ import annotations

import argparse
import errno
import json
import os
import sys
from pathlib import Path
from typing import Any

import pytest

from ewp_waveform.application import portable_experiments_process as process
from ewp_waveform.application import portable_experiments_state as state
from ewp_waveform.application import production_render as production
from ewp_waveform.application.portable_experiments_state import identity
from ewp_waveform.application.results import result_payload_errors
from tests.integration.test_production_render_cli import write_mono
from tests.render_oracles import assert_prores_contract


def queue_argv(tmp_path: Path, sources: list[Path]) -> list[str]:
    return [
        *(arg for source in sources for arg in ("--audio", str(source))),
        "--python",
        sys.executable,
        "--output-root",
        str(tmp_path / "batch"),
        "--evidence-root",
        str(tmp_path / "evidence"),
        "--max-growth-gib",
        "0.125",
        "--reserve-gib",
        "10",
        "--timeout-seconds",
        "90",
    ]


def frozen_tree(*roots: Path) -> dict[Path, tuple[dict[str, Any], int]]:
    return {
        path: (identity(path), path.stat().st_mtime_ns)
        for root in roots
        for path in root.rglob("*")
        if path.is_file()
    }


def test_real_valid_invalid_valid_preserves_prior_publication_and_collision_bytes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    sources = [
        tmp_path / "speaker one/same name.wav",
        tmp_path / "unsupported.txt",
        tmp_path / "speaker two/same name.wav",
    ]
    for source in (sources[0], sources[2]):
        source.parent.mkdir()
        write_mono(source, frequency=330 if source == sources[0] else 550)
    sources[1].write_text("synthetic unsupported fixture", encoding="utf-8")
    original_sources = {source: (identity(source), source.stat().st_mtime_ns) for source in sources}
    first_media, first_logs = tmp_path / "batch/tracks/01", tmp_path / "evidence/01"
    first_held: dict[Path, tuple[dict[str, Any], int]] = {}
    attempted: list[Path] = []
    real_render = production._render_one

    def render(args: argparse.Namespace, source: Path, media: Path, evidence: Path) -> None:
        attempted.append(source)
        if first_held:
            assert frozen_tree(first_media, first_logs) == first_held
        try:
            real_render(args, source, media, evidence)
        finally:
            if source == sources[0]:
                first_held.update(frozen_tree(first_media, first_logs))
                assert first_held
            else:
                assert frozen_tree(first_media, first_logs) == first_held

    monkeypatch.setattr(production, "_render_one", render)
    argv = queue_argv(tmp_path, sources)
    assert production.main(argv) == 6
    assert attempted == sources
    streams = capsys.readouterr()
    assert "2 succeeded, 1 failed, 0 not attempted" in streams.out
    assert "MVP inputs are WAV and MP3" in streams.err
    assert not (tmp_path / "batch/tracks/02/output").exists()
    assert not (tmp_path / "evidence/02/publication.json").exists()
    assert (tmp_path / "evidence/02/failure.json").is_file()
    for index in (1, 3):
        evidence = tmp_path / "evidence" / f"{index:02d}"
        publication = json.loads((evidence / "publication.json").read_text())
        mov = Path(publication["output"]["path"])
        result = Path(publication["result_json"])
        assert mov.is_relative_to(tmp_path / "batch/tracks" / f"{index:02d}" / "output")
        assert result.is_relative_to(mov.parent)
        payload = json.loads(result.read_text())
        assert result_payload_errors(payload) == []
        assert payload["job"]["status"] == "SUCCEEDED"
        assert [(Path(item["path"]), item["sha256"]) for item in payload["inputs"]] == [
            (sources[index - 1], original_sources[sources[index - 1]][0]["sha256"])
        ]
        assert publication["lut_qualified"] and publication["source_unchanged"]
        assert publication["encode_workers"] == 1
        assert_prores_contract(mov, width=1400, height=280, fps=60, frame_count=6)
    assert len(list((tmp_path / "batch").glob("tracks/*/output/*/*.mov"))) == 2
    assert original_sources == {
        source: (identity(source), source.stat().st_mtime_ns) for source in sources
    }
    held = frozen_tree(tmp_path / "batch", tmp_path / "evidence")
    assert production.main(argv) == 2
    assert attempted == sources  # Collision must not even re-enter one runtime.
    assert "already exists" in capsys.readouterr().err
    assert held == frozen_tree(tmp_path / "batch", tmp_path / "evidence")


def test_real_all_bad_inputs_returns_two_and_attempts_each_local_failure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sources = [tmp_path / "first.txt", tmp_path / "second.txt"]
    for source in sources:
        source.write_text("synthetic unsupported fixture", encoding="utf-8")
    before = {source: identity(source) for source in sources}
    assert production.main(queue_argv(tmp_path, sources)) == 2
    assert "0 succeeded, 2 failed, 0 not attempted" in capsys.readouterr().out
    for index in (1, 2):
        evidence = tmp_path / "evidence" / f"{index:02d}"
        command = json.loads((evidence / "ordinary-cli/result.json").read_text())
        assert command["returncode"] == 3 and command["shutdown_verified"] is True
        assert (
            "MVP inputs are WAV and MP3"
            in json.loads((evidence / "failure.json").read_text())["error"]
        )
        assert not (evidence / "publication.json").exists()
    assert before == {source: identity(source) for source in sources}
    assert not list((tmp_path / "batch").rglob("*.mov"))


@pytest.mark.skipif(sys.platform != "linux", reason="Linux subreaper receipt regression")
@pytest.mark.parametrize("error_number", [errno.ENOSPC, errno.EIO, errno.EDQUOT])
@pytest.mark.parametrize("hide_receipt", [False, True])
def test_real_reaped_command_result_write_fault_stops_before_second_runtime(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    error_number: int,
    hide_receipt: bool,
) -> None:
    # The supervisor and child lifetime are real. Only runtime argv, receipt
    # visibility and result persistence are controlled; no media is decoded.
    sources = [tmp_path / "first.wav", tmp_path / "second.wav"]
    for source in sources:
        source.write_bytes(b"not decoded; only a tiny supervised Python child runs")
    real_read = os.read
    real_write = Path.write_text
    real_run = process.run_command
    receipts: list[bytes] = []
    records: list[tuple[Path, dict[str, Any]]] = []
    runtimes: list[Path] = []

    def read(fd: int, size: int) -> bytes:
        value = real_read(fd, size)
        if value == b"REAPED":
            receipts.append(value)
            if hide_receipt:
                return b""
        return value

    def write(path: Path, text: str, *args: Any, **kwargs: Any) -> int:
        if path.name == "result.json" and path.parent.name == "runtime":
            value = json.loads(text)
            records.append((path, value))
            assert value["shutdown_verified"] is not hide_receipt
            if hide_receipt:
                assert value["failure_scope"] == "GLOBAL_PROCESS_OWNERSHIP"
            raise OSError(error_number, "injected result persistence failure after real reaping")
        return real_write(path, text, *args, **kwargs)

    def command(argv: list[str], folder: Path, **kwargs: Any) -> dict[str, Any]:
        assert folder.name == "runtime", "must stop before tools or media rendering"
        runtimes.append(folder)
        return real_run([sys.executable, "-c", "pass"], folder, **kwargs)

    monkeypatch.setattr(os, "read", read)
    monkeypatch.setattr(Path, "write_text", write)
    monkeypatch.setattr(production, "run_command", command)
    assert production.main(queue_argv(tmp_path, sources)) == 2
    assert runtimes == [tmp_path / "evidence/01/runtime"]
    assert receipts == [b"REAPED"]  # The real private subreaper authenticated reaping.
    assert len(records) == 1 and records[0][1]["returncode"] == 0
    assert not (tmp_path / "batch/tracks/02").exists()
    assert not list((tmp_path / "batch").rglob("*.mov"))
    assert "0 succeeded, 1 failed, 1 not attempted" in capsys.readouterr().out


@pytest.mark.parametrize(
    "site", ["admission.json", "request.json", "publication.json", "final-storage.json"]
)
def test_real_prior_success_survives_later_evidence_fault_and_queue_stops(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    site: str,
) -> None:
    sources = [tmp_path / f"speaker {index}" / "same name.wav" for index in range(3)]
    for source in sources:
        source.parent.mkdir()
        write_mono(source, frequency=440)
    # Source writeability must not be required; use only this new test fixture.
    if os.name == "posix":
        sources[0].chmod(0o444)
    source_before = [(identity(source), source.stat().st_mtime_ns) for source in sources]
    mode_before = sources[0].stat().st_mode
    original_save = state.save
    held: dict[Path, tuple[dict[str, Any], int]] = {}
    injected: list[Path] = []

    def save(path: Path, value: Any) -> None:
        if path.parent == tmp_path / "evidence/02" and path.name == site:
            held.update(frozen_tree(tmp_path / "batch/tracks/01", tmp_path / "evidence/01"))
            injected.append(path)
            raise OSError(errno.EDQUOT, "controlled later evidence quota failure")
        original_save(path, value)

    monkeypatch.setattr(production, "save", save)
    assert production.main(queue_argv(tmp_path, sources)) == 6
    assert len(injected) == 1 and held
    assert held == frozen_tree(tmp_path / "batch/tracks/01", tmp_path / "evidence/01")
    assert not (tmp_path / "batch/tracks/03").exists()
    assert not (tmp_path / "evidence/03").exists()
    first = json.loads((tmp_path / "evidence/01/publication.json").read_text())
    assert first["source_unchanged"] and first["lut_qualified"]
    assert_prores_contract(
        Path(first["output"]["path"]), width=1400, height=280, fps=60, frame_count=6
    )
    assert source_before == [(identity(source), source.stat().st_mtime_ns) for source in sources]
    assert sources[0].stat().st_mode == mode_before
    assert "1 succeeded, 1 failed, 1 not attempted" in capsys.readouterr().out
