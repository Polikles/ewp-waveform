"""Synthetic mixed presets through the ordinary sequential launcher entry point."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from ewp_waveform.application import production_render as production
from ewp_waveform.application.portable_experiments_dependencies import require_process_safe
from ewp_waveform.application.portable_experiments_process import run_command
from ewp_waveform.application.portable_experiments_state import check_budget, identity
from ewp_waveform.application.results import result_payload_errors
from tests.integration.test_production_queue import frozen_tree
from tests.integration.test_production_render_cli import write_mono


def _transparent_mov(mov: Path, ffmpeg: str, ffprobe: str, frames: int) -> None:
    info = subprocess.run(
        [ffprobe, "-v", "error", "-show_streams", "-of", "json", str(mov)],
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
    )
    streams = json.loads(info.stdout)["streams"]
    assert len(streams) == 1
    stream = streams[0]
    assert stream["codec_type"] == "video" and stream["codec_name"] == "prores"
    assert stream["profile"] == "4444" and stream["pix_fmt"].startswith("yuva")
    assert (stream["width"], stream["height"]) == (1400, 280)
    assert stream["avg_frame_rate"] == "60/1" and int(stream["nb_frames"]) == frames
    decoded = subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-threads",
            "1",
            "-i",
            str(mov),
            "-map",
            "0:v:0",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgba",
            "-",
        ],
        capture_output=True,
        timeout=10,
        check=True,
    ).stdout
    assert len(decoded) == frames * 1400 * 280 * 4
    alpha = decoded[3::4]
    assert min(alpha) == 0 and max(alpha) > 0 and any(0 < a < 255 for a in alpha)


@pytest.mark.parametrize("middle_bad", [False, True])
def test_normal_launcher_mixed_styles_sequential_and_preserved(
    tmp_path: Path,
    middle_bad: bool,
) -> None:
    first, second = tmp_path / "speaker one/same name.wav", tmp_path / "speaker two/same name.wav"
    for source, frequency in ((first, 330), (second, 550)):
        source.parent.mkdir()
        write_mono(source, frequency=frequency)
    jobs = [(first, "iuris-ribbon-refined"), (second, "iuris-moving-mouth")]
    if middle_bad:
        bad = tmp_path / "unsupported.txt"
        bad.write_text("synthetic unsupported input", encoding="utf-8")
        jobs.insert(1, (bad, "iuris-ribbon-refined"))
    sources_before = [(identity(p), p.stat().st_mtime_ns) for p, _ in jobs]
    output, evidence = tmp_path / "media", tmp_path / "evidence"
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    assert ffmpeg and ffprobe
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    env = {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
        "TMPDIR": str(scratch),
        "TMP": str(scratch),
        "TEMP": str(scratch),
        "EWP_ANALYSIS_CACHE": str(output / "analysis-cache"),
    }
    argv = [
        sys.executable,
        "-S",
        str(production.DRIVER),
        *(arg for source, preset in jobs for arg in ("--job", str(source), preset)),
        "--python",
        sys.executable,
        "--ffmpeg",
        ffmpeg,
        "--ffprobe",
        ffprobe,
        "--output-root",
        str(output),
        "--evidence-root",
        str(evidence),
        "--max-growth-gib",
        "0.125",
        "--reserve-gib",
        "10",
        "--timeout-seconds",
        "45",
    ]

    def monitor() -> dict[str, Any]:
        return check_budget(
            tmp_path,
            tmp_path,
            {
                "growth_bytes": 128 * 1024**2,
                "reserve_bytes": 10 * 1024**3,
                "memory_floor_bytes": 128 * 1024**2,
                "accounting_roots": [str(tmp_path)],
                "baseline_bytes": 0,
            },
        )

    record = run_command(
        argv,
        tmp_path / "launcher",
        timeout=90,
        env=env,
        cwd=production.ROOT,
        monitor=monitor,
        final_monitor=monitor,
    )
    require_process_safe(record)
    assert record["returncode"] == (6 if middle_bad else 0), record
    assert f"2 succeeded, {int(middle_bad)} failed, 0 not attempted" in record["stdout"]
    publications = []
    previous_end = 0
    for index, (source, preset) in enumerate(jobs, 1):
        logs = evidence / f"{index:02d}"
        cli_start = (logs / "ordinary-cli/command.json").stat().st_mtime_ns
        assert cli_start >= previous_end
        previous_end = (logs / "ordinary-cli/result.json").stat().st_mtime_ns
        child = json.loads((logs / "ordinary-cli/result.json").read_text())
        assert child["shutdown_verified"] is True
        request = json.loads((logs / "request.json").read_text())
        assert request["requested_preset"] == preset
        assert request["effective_preset"]["name"] == preset
        assert request["argv"][request["argv"].index("--preset") + 1] == request["preset"]["path"]
        if source.suffix == ".txt":
            assert child["returncode"] == 3
            assert not (logs / "publication.json").exists()
            assert not list((output / "tracks" / f"{index:02d}").rglob("*.mov"))
            continue
        publication = json.loads((logs / "publication.json").read_text())
        result = json.loads(Path(publication["result_json"]).read_text())
        assert result_payload_errors(result) == []
        assert result["job"]["status"] == "SUCCEEDED"
        assert result["preset"]["name"] == preset
        assert [(Path(p["path"]), p["sha256"]) for p in result["inputs"]] == [
            (source, sources_before[index - 1][0]["sha256"])
        ]
        assert result["analysis"]["encode_workers"] == 1
        assert result["resolved_performance_config"]["jobs"] == 1
        assert not result["performance"]["extras"].get("ribbon_finish_lut")
        mov = Path(publication["output"]["path"])
        assert mov.is_relative_to(output / "tracks" / f"{index:02d}" / "output")
        _transparent_mov(mov, ffmpeg, ffprobe, 6)
        publications.append(publication)
    assert len(publications) == 2
    assert len(list(output.rglob("*.mov"))) == 2
    assert sources_before == [(identity(p), p.stat().st_mtime_ns) for p, _ in jobs]
    held = frozen_tree(output, evidence)
    refused = run_command(
        argv,
        tmp_path / "collision-launcher",
        timeout=20,
        env=env,
        cwd=production.ROOT,
        monitor=monitor,
        final_monitor=monitor,
    )
    require_process_safe(refused)
    assert refused["returncode"] == 2 and "already exists" in refused["stderr"]
    assert frozen_tree(output, evidence) == held
    (tmp_path / "mixed-style-summary.json").write_text(
        json.dumps(
            {
                "status": "PASSED",
                "jobs": [(str(p), s) for p, s in jobs],
                "publications": publications,
                "sequential_cli_intervals": True,
                "source_and_collision_immutability": True,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    monitor()
