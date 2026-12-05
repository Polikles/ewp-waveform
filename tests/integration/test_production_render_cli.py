"""Tiny real ordinary-CLI publication, not an original-input/full performance run."""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import sys
import wave
from array import array
from pathlib import Path

import pytest

from ewp_waveform.application import production_render as production
from ewp_waveform.application.portable_experiments_state import identity, verify
from ewp_waveform.application.results import result_payload_errors
from tests.render_oracles import assert_prores_contract, decoded_prores_frames


def write_mono(source: Path, *, frequency: int, sample_count: int = 4800) -> None:
    samples = array(
        "h",
        (round(15000 * math.sin(i * math.tau * frequency / 48000)) for i in range(sample_count)),
    )
    if sys.byteorder != "little":
        samples.byteswap()
    with wave.open(str(source), "wb") as stream:
        stream.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
        stream.writeframes(samples.tobytes())


def test_ordinary_production_launcher_publishes_six_frames(tmp_path: Path) -> None:
    source = tmp_path / "s9e17-Other mono with spaces.wav"
    write_mono(source, frequency=440)
    before = identity(source), source.stat().st_mtime_ns
    media = tmp_path / "media with spaces"
    evidence = Path(os.environ.get("EWP_PRODUCTION_TEST_EVIDENCE", str(tmp_path / "logs")))
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    assert ffmpeg and ffprobe
    command = [
        sys.executable,
        "-S",  # Stdlib-only bootstrap must reuse the selected populated environment.
        str(production.DRIVER),
        "--audio",
        str(source),
        "--python",
        sys.executable,
        "--ffmpeg",
        ffmpeg,
        "--ffprobe",
        ffprobe,
        "--output-root",
        str(media),
        "--evidence-root",
        str(evidence),
        "--max-growth-gib",
        "0.0625",
        "--timeout-seconds",
        "90",
    ]
    observed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=180,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        check=False,
    )
    assert observed.returncode == 0, observed.stdout + observed.stderr
    summary = json.loads((evidence / "publication.json").read_text())
    assert summary["source_unchanged"] and summary["lut_qualified"]
    assert summary["encode_workers"] == 1
    payload = json.loads(Path(summary["result_json"]).read_text())
    assert result_payload_errors(payload) == []
    assert payload["job"]["status"] == "SUCCEEDED"
    mov = Path(summary["output"]["path"])
    assert f"Output root: {media}" in observed.stdout
    assert f"Logs: {evidence}" in observed.stdout
    assert f"SUCCEEDED: {mov}" in observed.stdout
    assert f"Result: {summary['result_json']}" in observed.stdout
    assert_prores_contract(mov, width=1400, height=280, fps=60, frame_count=6)
    frames = decoded_prores_frames(mov, width=1400, height=280)
    assert len(frames) == 6
    # Decode actual content, not merely an alpha-capable pixel-format label.
    alpha = frames[0][3::4]
    assert min(alpha) == 0 and max(alpha) > 0 and any(0 < a < 255 for a in alpha)
    diagnostic = payload["performance"]["extras"]["ribbon_finish_lut"]
    recipe = payload["resolved_visual_config"]["fixed_axis_recipe"]
    assert recipe["mapping_revision"] == 7
    assert recipe["aa_mode"] == "physical_ss" and recipe["supersample"] == 2
    assert recipe["noise_seed"] == 1729 and recipe["visual_noise"] == 0.35
    assert recipe["reflection_opacity"] == 0.45 and recipe["center_line"] is True
    assert payload["resolved_performance_config"]["ffmpeg_threads"] == 0
    probe = subprocess.run(
        [ffprobe, "-v", "error", "-show_streams", "-of", "json", str(mov)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert [stream["codec_type"] for stream in json.loads(probe.stdout)["streams"]] == ["video"]
    assert diagnostic["qualification"]["passed"]
    argv = diagnostic["argv"]
    assert "lut2=" in argv[argv.index("-filter_complex") + 1]
    assert "3000x380" in argv
    assert payload["analysis"]["encode_workers"] == 1
    request = json.loads((evidence / "request.json").read_text())
    assert request["argv"][1:4] == ["-m", "ewp_waveform", "render"]
    assert not {"--full", "--force", "--start", "--duration", "--cuda"}.intersection(
        request["argv"]
    )
    assert (identity(source), source.stat().st_mtime_ns) == before
    assert not list((media / "work").rglob("*.pgm"))
    assert not list((media / "work").rglob("*.mov"))
    assert not (evidence / "failure.json").exists()
    # The exact same explicit roots must refuse and preserve every retained byte.
    held = {
        str(p): identity(p) for root in (media, evidence) for p in root.rglob("*") if p.is_file()
    }
    refused = subprocess.run(command, capture_output=True, text=True, timeout=20, check=False)
    assert refused.returncode == 2 and "already exists" in refused.stderr
    for item in held.values():
        verify(item)


def test_launcher_reports_real_cli_input_failure(tmp_path: Path) -> None:
    source = tmp_path / "unsupported input.txt"
    source.write_bytes(b"synthetic unsupported input; must never reach decoding")
    before = identity(source), source.stat().st_mtime_ns
    media = tmp_path / "fresh media"
    evidence_parent = Path(os.environ.get("EWP_PRODUCTION_TEST_EVIDENCE", str(tmp_path / "logs")))
    evidence = evidence_parent.parent / (evidence_parent.name + "-input-failure")
    observed = subprocess.run(
        [
            sys.executable,
            "-S",
            str(production.DRIVER),
            "--audio",
            str(source),
            "--python",
            sys.executable,
            "--output-root",
            str(media),
            "--evidence-root",
            str(evidence),
            "--max-growth-gib",
            "0.0625",
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert observed.returncode == 2, observed.stdout + observed.stderr
    child = json.loads((evidence / "ordinary-cli/result.json").read_text())
    assert child["returncode"] == 3 and child["error"] is None
    assert child["shutdown_verified"] is True
    failure = json.loads((evidence / "failure.json").read_text())["error"]
    assert "returncode=3" in failure and "MVP inputs are WAV and MP3" in failure
    assert str(evidence / "ordinary-cli") in failure
    assert failure in observed.stderr
    assert not (evidence / "publication.json").exists()
    assert not (media / "output").exists()
    assert (identity(source), source.stat().st_mtime_ns) == before


@pytest.mark.parametrize("first_supported", [True, False])
def test_launcher_renders_selected_inputs_independently(
    tmp_path: Path, first_supported: bool
) -> None:
    first_directory = tmp_path / "first speaker"
    second_directory = tmp_path / "second speaker"
    first_directory.mkdir()
    second_directory.mkdir()
    first = first_directory / ("same name.wav" if first_supported else "unsupported.txt")
    second = second_directory / "same name.wav"
    if first_supported:
        write_mono(first, frequency=330)
    else:
        first.write_text("unsupported fixture", encoding="utf-8")
    write_mono(second, frequency=550, sample_count=7200)
    write_mono(second_directory / "unselected.wav", frequency=660)
    before = {path: (identity(path), path.stat().st_mtime_ns) for path in (first, second)}
    media = tmp_path / "batch output"
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    assert ffmpeg and ffprobe
    observed = subprocess.run(
        [
            sys.executable,
            "-S",
            str(production.DRIVER),
            "--audio",
            str(first),
            "--audio",
            str(second),
            "--python",
            sys.executable,
            "--ffmpeg",
            ffmpeg,
            "--ffprobe",
            ffprobe,
            "--output-root",
            str(media),
        ],
        capture_output=True,
        text=True,
        timeout=120,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        check=False,
    )
    assert observed.returncode == (0 if first_supported else 6), observed.stdout + observed.stderr
    assert observed.stdout.index(str(first)) < observed.stdout.index(str(second))
    assert before == {path: (identity(path), path.stat().st_mtime_ns) for path in (first, second)}
    if not first_supported:
        assert str(first) in observed.stderr and "MVP inputs are WAV and MP3" in observed.stderr
        assert not (media / "tracks/01/output").exists()

    published = 2 if first_supported else 1
    assert len(list(media.glob("tracks/*/output/*/*.mov"))) == published
    assert len(list(media.glob("tracks/*/output/*/*_results.json"))) == published
    for index, (source, frames) in enumerate(((first, 6), (second, 9)), 1):
        if index == 1 and not first_supported:
            continue
        child = f"{index:02d}"
        record = json.loads((media / "logs" / child / "publication.json").read_text())
        mov = Path(record["output"]["path"])
        result = Path(record["result_json"])
        assert mov.is_relative_to(media / "tracks" / child / "output")
        assert result.is_relative_to(mov.parent)
        assert f"SUCCEEDED: {mov}" in observed.stdout and f"Result: {result}" in observed.stdout
        assert record["lut_qualified"] and record["encode_workers"] == 1
        payload = json.loads(result.read_text())
        assert result_payload_errors(payload) == []
        assert [(Path(item["path"]), item["sha256"]) for item in payload["inputs"]] == [
            (source, before[source][0]["sha256"])
        ]
        assert_prores_contract(mov, width=1400, height=280, fps=60, frame_count=frames)
        alpha = decoded_prores_frames(mov, width=1400, height=280)[0][3::4]
        assert min(alpha) == 0 and any(0 < value < 255 for value in alpha)
