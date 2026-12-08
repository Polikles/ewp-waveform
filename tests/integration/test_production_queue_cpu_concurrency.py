"""Independent ordinary CPU launchers, not a production parallel scheduler.

Only tiny redistributable synthetic sources are used. CLI command/result mtimes
bound invocation envelopes: their overlap is NOT proof of simultaneous CPU work
or a speedup. Native Windows supervision is supported, not qualified by Linux CI.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from ewp_waveform.application import production_render as production
from ewp_waveform.application.portable_experiments_process import (
    ResourceAdmissionError,
    run_command,
)
from ewp_waveform.application.portable_experiments_state import check_budget, identity
from ewp_waveform.application.results import result_payload_errors
from tests.integration.test_production_render_cli import write_mono


@dataclass(frozen=True)
class _Job:
    source: Path
    root: Path
    frames: int

    @property
    def media(self) -> Path:
        return self.root / "media"

    @property
    def evidence(self) -> Path:
        return self.root / "evidence"

    @property
    def cache(self) -> Path:
        return self.media / "analysis-cache"


def _json(path: Path) -> dict[str, Any]:
    value: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return value


def _frozen(*roots: Path) -> dict[str, tuple[dict[str, Any], int]]:
    return {
        str(path): (identity(path), path.stat().st_mtime_ns)
        for root in roots
        for path in root.rglob("*")
        if path.is_file()
    }


def _safe(record: dict[str, Any]) -> None:
    assert record["shutdown_verified"] is True, record
    assert record["error"] is None, record
    assert record["failure_scope"] is None, record


def _remaining(deadline: float, maximum: float) -> float:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise ResourceAdmissionError("whole CPU smoke deadline expired; no further work")
    return min(maximum, remaining)


def _aggregate_budget(root: Path) -> dict[str, Any]:
    return check_budget(
        root,
        root,
        {
            "growth_bytes": 200 * 1024**2,
            "reserve_bytes": 10 * 1024**3,
            "memory_floor_bytes": 128 * 1024**2,
            "accounting_roots": [str(root)],
            "baseline_bytes": 0,
        },
    )


def _launch_phase(
    jobs: list[_Job],
    *,
    concurrent: bool,
    tools: tuple[str, str],
    aggregate_root: Path,
    summary: dict[str, Any],
    name: str,
    deadline: float,
) -> None:
    phase: dict[str, Any] = {"mode": name, "jobs": []}
    summary["phases"].append(phase)
    started = time.perf_counter()
    barrier = threading.Barrier(len(jobs) + 1, timeout=10) if concurrent else None
    stop = threading.Event()

    def monitor() -> dict[str, Any]:
        if stop.is_set():
            raise ResourceAdmissionError("peer global monitor/ownership failure; stop owned work")
        try:
            _remaining(deadline, 60)
            return _aggregate_budget(aggregate_root)
        except Exception:
            stop.set()
            raise

    def launch(job: _Job) -> dict[str, Any]:
        # Never mutate os.environ: each outer launcher and its children own scratch.
        if stop.is_set():
            raise ResourceAdmissionError("dispatch fenced after peer global failure")
        job.root.mkdir()
        scratch = job.root / "scratch"
        scratch.mkdir()
        env = {
            **os.environ,
            "PYTHONPATH": os.pathsep.join((str(production.ROOT / "src"), str(production.ROOT))),
            "PYTHONDONTWRITEBYTECODE": "1",
            "TMPDIR": str(scratch),
            "TMP": str(scratch),
            "TEMP": str(scratch),
            # Override the caller's selector. Cold analysis state is independent
            # per launcher and counted by BOTH local and aggregate monitors.
            "EWP_ANALYSIS_CACHE": str(job.cache),
        }
        argv = [
            sys.executable,
            "-S",
            str(production.DRIVER),
            "--audio",
            str(job.source),
            "--python",
            sys.executable,
            "--ffmpeg",
            tools[0],
            "--ffprobe",
            tools[1],
            "--output-root",
            str(job.media),
            "--evidence-root",
            str(job.evidence),
            "--max-growth-gib",
            "0.0625",
            "--reserve-gib",
            "10",
            "--timeout-seconds",
            "45",
        ]
        if barrier is not None:
            barrier.wait()
        before = time.perf_counter_ns()
        try:
            record = run_command(
                argv,
                job.root / "launcher",
                timeout=_remaining(deadline, 60),
                env=env,
                cwd=production.ROOT,
                monitor=monitor,
                final_monitor=monitor,
            )
        except BaseException:
            stop.set()
            raise
        try:
            nested = {path.parent.name: _json(path) for path in job.evidence.glob("*/result.json")}
            globally_safe = all(
                entry.get("shutdown_verified") is True
                and entry.get("error") is None
                and entry.get("failure_scope") is None
                for entry in [record, *nested.values()]
            )
            required = {"runtime", "ffmpeg-version", "ffprobe-version", "ordinary-cli"}
            if record["returncode"] == 0:
                required.add("publication-readback")
                globally_safe &= all(entry["returncode"] == 0 for entry in nested.values())
                globally_safe &= (job.evidence / "publication.json").is_file()
                globally_safe &= (job.evidence / "final-storage.json").is_file()
            else:
                # Only this authenticated input-local refusal may leave a sibling
                # running. Missing/unreadable evidence or other refusals fence it.
                cli = _json(job.evidence / "ordinary-cli/result.json")
                failure = _json(job.evidence / "failure.json")
                globally_safe &= (
                    job.frames == 0
                    and record["returncode"] == 2
                    and cli["returncode"] == 3
                    and "MVP inputs are WAV and MP3" in failure["error"]
                )
                globally_safe &= all(
                    entry["returncode"] == (3 if stage == "ordinary-cli" else 0)
                    for stage, entry in nested.items()
                )
            globally_safe &= set(nested) == required
            if not globally_safe:
                stop.set()
        except Exception:
            stop.set()
            raise
        return {
            "source": str(job.source),
            "media": str(job.media),
            "evidence": str(job.evidence),
            "analysis_cache_root": str(job.cache),
            "launcher": record,
            "global_failure": not globally_safe,
            "observed_start_perf_ns": before,
            "observed_end_perf_ns": time.perf_counter_ns(),
        }

    try:
        if concurrent:
            # The context waits for ALL owned supervised commands even if one fails.
            # No assertion/cancellation can abandon the valid sibling's future.
            with ThreadPoolExecutor(max_workers=len(jobs)) as executor:
                futures = [executor.submit(launch, job) for job in jobs]
                assert barrier is not None
                barrier.wait()
                errors: list[Exception] = []
                for future in futures:
                    try:
                        phase["jobs"].append(future.result())
                    except Exception as exc:
                        errors.append(exc)
                if errors:
                    phase["errors"] = [repr(exc) for exc in errors]
                    raise ExceptionGroup(
                        "independent launcher failures (all workers joined)", errors
                    )
        else:
            phase["jobs"] = [launch(job) for job in jobs]
    finally:
        phase["wall_seconds"] = time.perf_counter() - started

    for job, observed in zip(jobs, phase["jobs"], strict=True):
        assert observed["global_failure"] is False, observed
        _safe(observed["launcher"])
        assert observed["launcher"]["returncode"] == (0 if job.frames else 2), observed
        commands = sorted(job.evidence.glob("*/result.json"))
        assert commands
        for path in commands:
            _safe(_json(path))
        cli = job.evidence / "ordinary-cli"
        record = _json(cli / "result.json")
        assert record["returncode"] == (0 if job.frames else 3), record
        request = _json(job.evidence / "request.json")
        assert request["argv"][1:4] == ["-m", "ewp_waveform", "render"]
        assert request["argv"] == record["argv"]
        assert Path(request["argv"][4]) == job.source
        assert not {"--cuda", "--full", "--duration", "--start", "--force"}.intersection(
            request["argv"]
        )
        observed["ordinary_cli_envelope"] = {
            "start_mtime_ns": (cli / "command.json").stat().st_mtime_ns,
            "end_mtime_ns": (cli / "result.json").stat().st_mtime_ns,
            "wall_seconds": record["wall_seconds"],
            "evidence": str(cli),
        }
        observed["ownership_shutdown_verified"] = True
    envelopes = [entry["ordinary_cli_envelope"] for entry in phase["jobs"]]
    overlap = min(e["end_mtime_ns"] for e in envelopes) - max(
        e["start_mtime_ns"] for e in envelopes
    )
    phase["ordinary_cli_envelope_overlap_seconds"] = max(0, overlap) / 1e9
    phase["overlap_scope"] = "command.json to result.json invocation envelopes, not CPU-cycle proof"
    if concurrent:
        assert overlap > 0, phase
    else:
        assert envelopes[0]["end_mtime_ns"] <= envelopes[1]["start_mtime_ns"], phase


def _publication(job: _Job, source_before: dict[str, Any]) -> Path:
    publication = _json(job.evidence / "publication.json")
    assert publication["source_unchanged"] and publication["lut_qualified"]
    assert publication["encode_workers"] == 1
    mov = Path(publication["output"]["path"])
    result = Path(publication["result_json"])
    assert mov.is_relative_to(job.media / "output")
    assert result.parent == mov.parent
    assert list((job.media / "output").rglob("*.mov")) == [mov]
    # A separate top-level run aggregate is legitimate; the per-job sidecar is
    # exactly one directory below output, as required by the launcher contract.
    assert list((job.media / "output").glob("*/*_results.json")) == [result]
    assert identity(mov) == publication["output"]
    payload = _json(result)
    assert result_payload_errors(payload) == []
    assert payload["job"]["status"] == "SUCCEEDED"
    assert [(Path(item["path"]), item["sha256"]) for item in payload["inputs"]] == [
        (job.source, source_before["sha256"])
    ]
    assert len(payload["outputs"]) == 1
    assert Path(payload["outputs"][0]["path"]) == mov
    assert payload["validation"]["passed"] is True
    assert payload["validation"]["frames"] == job.frames
    assert payload["inputs"][0]["sample_rate"] == 48000
    assert payload["inputs"][0]["channels"] == 1
    assert Fraction(str(payload["inputs"][0]["duration_seconds"])) == Fraction(job.frames, 60)
    assert payload["analysis"]["encode_workers"] == 1
    assert payload["resolved_performance_config"]["ffmpeg_threads"] == 0
    assert payload["performance"]["extras"]["analysis_cache"] == "miss"
    assert job.cache.is_relative_to(job.media)
    assert len(list(job.cache.glob("*.npz"))) == 1
    assert not (job.evidence / "failure.json").exists()
    return mov


def _inspect(
    job: _Job, mov: Path, tools: tuple[str, str], summary: dict[str, Any], deadline: float
) -> tuple[bytes, dict[str, Any]]:
    probe = run_command(
        [tools[1], "-v", "error", "-show_streams", "-show_frames", "-of", "json", str(mov)],
        job.root / "independent-probe",
        timeout=_remaining(deadline, 10),
    )
    _safe(probe)
    assert probe["returncode"] == 0, probe
    # Read full stdout, never the supervisor's bounded log tail.
    info = _json(job.root / "independent-probe/stdout.txt")
    assert len(info["streams"]) == 1
    stream = info["streams"][0]
    assert stream["codec_type"] == "video" and stream["codec_name"] == "prores"
    assert stream["profile"] in ("4444", "4444 XQ")
    assert stream["pix_fmt"].startswith("yuva444p")
    assert (stream["width"], stream["height"]) == (1400, 280)
    assert Fraction(stream["avg_frame_rate"]) == Fraction(60)
    assert Fraction(stream["r_frame_rate"]) == Fraction(60)
    assert int(stream["nb_frames"]) == job.frames
    assert Fraction(stream["duration"]) == Fraction(job.frames, 60)
    frames = info["frames"]
    assert len(frames) == job.frames
    time_base = Fraction(stream["time_base"])
    pts = [int(frame["pts"]) for frame in frames]
    assert [value * time_base for value in pts] == [Fraction(i, 60) for i in range(job.frames)]
    # FFprobe renamed the frame field from pkt_duration to duration. Both are
    # integer stream ticks; absence of both is an error, never a skipped check.
    durations = [
        int(frame["duration"] if "duration" in frame else frame["pkt_duration"]) for frame in frames
    ]
    assert all(duration * time_base == Fraction(1, 60) for duration in durations)
    argv = [
        tools[0],
        "-v",
        "error",
        "-nostdin",
        "-threads",
        "1",
        "-i",
        str(mov),
        "-map",
        "0:v:0",
        "-threads",
        "1",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgba",
        "-",
    ]
    started = time.perf_counter()
    # FFmpeg is the sole, non-spawning decode process. run() kills AND waits on
    # timeout; decoded pixels stay in bounded memory, not retained disk scratch.
    decoded = subprocess.run(
        argv, capture_output=True, timeout=_remaining(deadline, 10), check=True
    )
    assert not decoded.stderr, decoded.stderr
    rgba = decoded.stdout
    assert len(rgba) == job.frames * 1400 * 280 * 4
    alpha = rgba[3::4]
    assert min(alpha) == 0 and max(alpha) > 0 and any(0 < value < 255 for value in alpha)
    timing = {
        "time_base": stream["time_base"],
        "pts": pts,
        "frame_duration_ticks": durations,
        "duration": stream["duration"],
        "frame_count": job.frames,
    }
    summary["outputs"].append(
        {
            "source": str(job.source),
            "mov": identity(mov),
            "result_json": str(_json(job.evidence / "publication.json")["result_json"]),
            "result_identity": identity(
                Path(_json(job.evidence / "publication.json")["result_json"])
            ),
            "timing": timing,
            "decoded_rgba_sha256": hashlib.sha256(rgba).hexdigest(),
            "decoded_alpha_sha256": hashlib.sha256(alpha).hexdigest(),
            "decoded_bytes": len(rgba),
            "analysis_cache_root": str(job.cache),
            "analysis_cache_observed": "miss",  # Asserted in _publication.
            "decode_argv": argv,
            "decode_wall_seconds": time.perf_counter() - started,
            "ownership_shutdown_verified": True,
        }
    )
    return rgba, timing


def test_independent_cpu_launchers_match_sequential_and_isolate_local_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    deadline = time.monotonic() + 300
    inherited_cache = tmp_path / "inherited-cache-must-not-be-used"
    monkeypatch.setenv("EWP_ANALYSIS_CACHE", str(inherited_cache))
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    assert ffmpeg and ffprobe, "existing FFmpeg/ffprobe required; no install or arbitrary skip"
    tools = ffmpeg, ffprobe
    sources = [tmp_path / "speaker one/same name.wav", tmp_path / "speaker two/same name.wav"]
    for source, frequency, samples in zip(sources, (330, 550), (14400, 19200), strict=True):
        source.parent.mkdir()
        write_mono(source, frequency=frequency, sample_count=samples)
    invalid = tmp_path / "unsupported.txt"
    invalid.write_text("redistributable synthetic unsupported input", encoding="utf-8")
    before = {
        source: (identity(source), source.stat().st_mtime_ns) for source in [*sources, invalid]
    }
    assert sources[0].name == sources[1].name
    assert before[sources[0]][0]["sha256"] != before[sources[1]][0]["sha256"]
    summary: dict[str, Any] = {
        "scope": "tiny independent CPU ordinary launcher correctness; no scheduler/speedup claim",
        "phases": [],
        "outputs": [],
        "status": "RUNNING",
        "analysis_cache_policy": "fresh cold job-owned media/analysis-cache per launcher",
        "sources_before": {str(path): value for path, value in before.items()},
        "limits": {"aggregate_growth_bytes": 200 * 1024**2, "reserve_bytes": 10 * 1024**3},
    }
    started = time.perf_counter()
    sequential = [
        _Job(source, tmp_path / f"sequential-{i}", frames)
        for i, (source, frames) in enumerate(zip(sources, (18, 24), strict=True))
    ]
    concurrent = [
        _Job(source, tmp_path / f"concurrent-{i}", frames)
        for i, (source, frames) in enumerate(zip(sources, (18, 24), strict=True))
    ]
    mixed = [
        _Job(invalid, tmp_path / "mixed-invalid", 0),
        _Job(sources[1], tmp_path / "mixed-valid", 24),
    ]
    assert len({job.cache for job in [*sequential, *concurrent, *mixed]}) == 6
    try:
        _launch_phase(
            sequential,
            concurrent=False,
            tools=tools,
            aggregate_root=tmp_path,
            summary=summary,
            name="sequential",
            deadline=deadline,
        )
        held_sequential = _frozen(*(job.root for job in sequential))
        _launch_phase(
            concurrent,
            concurrent=True,
            tools=tools,
            aggregate_root=tmp_path,
            summary=summary,
            name="externally-concurrent",
            deadline=deadline,
        )
        assert _frozen(*(job.root for job in sequential)) == held_sequential
        held_success = _frozen(*(job.root for job in [*sequential, *concurrent]))
        _launch_phase(
            mixed,
            concurrent=True,
            tools=tools,
            aggregate_root=tmp_path,
            summary=summary,
            name="concurrent-input-local-failure-and-valid",
            deadline=deadline,
        )
        assert _frozen(*(job.root for job in [*sequential, *concurrent])) == held_success
        failure = _json(mixed[0].evidence / "failure.json")
        assert "MVP inputs are WAV and MP3" in failure["error"]
        assert not (mixed[0].evidence / "publication.json").exists()
        assert not (mixed[0].media / "output").exists()
        assert not list(mixed[0].media.rglob("*.mov"))
        for baseline, parallel in zip(sequential, concurrent, strict=True):
            source_id = before[baseline.source][0]
            expected_rgba, expected_timing = _inspect(
                baseline, _publication(baseline, source_id), tools, summary, deadline
            )
            actual_rgba, actual_timing = _inspect(
                parallel, _publication(parallel, source_id), tools, summary, deadline
            )
            assert actual_rgba == expected_rgba  # Every RGBA byte, including hidden RGB.
            assert actual_rgba[3::4] == expected_rgba[3::4]  # Explicit alpha equality.
            assert actual_timing == expected_timing
            if baseline.source == mixed[1].source:
                sibling_rgba, sibling_timing = _inspect(
                    mixed[1], _publication(mixed[1], source_id), tools, summary, deadline
                )
                assert sibling_rgba == expected_rgba
                assert sibling_rgba[3::4] == expected_rgba[3::4]
                assert sibling_timing == expected_timing
        assert before == {
            source: (identity(source), source.stat().st_mtime_ns) for source in before
        }
        assert not inherited_cache.exists(), "a launcher escaped its job-owned cache selector"
        summary["ownership_shutdown_verified"] = True
        summary["exact_rgba_alpha_and_frame_pts_equal"] = True
        summary["input_local_failure_did_not_stop_or_remove_valid_sibling"] = True
        _remaining(deadline, 10)
        summary["final_aggregate_budget"] = _aggregate_budget(tmp_path)
        summary["status"] = "PASSED"
    except BaseException as exc:
        summary["status"] = "FAILED"
        summary["error"] = repr(exc)
        raise
    finally:
        summary["wall_seconds"] = time.perf_counter() - started
        (tmp_path / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        # Both launchers are reaped. Include independent probes and the retained
        # summary in a strict, globally quiescent final reconciliation.
        try:
            _remaining(deadline, 10)
            _aggregate_budget(tmp_path)
        except Exception as exc:
            summary["status"] = "FAILED"
            summary["final_reconciliation_error"] = repr(exc)
            (tmp_path / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
            raise
