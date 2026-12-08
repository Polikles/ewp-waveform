"""Readably renamed preset paths do not change publication identity or SKIP."""

from pathlib import Path
from typing import Any

from ewp_waveform.application.service import plan_jobs, render
from ewp_waveform.config.filenames import copy_preset_exclusive
from ewp_waveform.identity import sha256_file
from tests.integration.test_render import (
    TINY_PRESET,
    _first_output,
    _job_status,
    _tone_wav,
    _write,
)


def test_readable_preset_copy_keeps_canonical_output_and_skip(tmp_path: Path) -> None:
    source = tmp_path / "s0e00-Łódź.wav"
    _tone_wav(source, seconds=0.3)
    original = _write(tmp_path / "original.toml", TINY_PRESET)
    before = sha256_file(source), original.read_bytes()
    copied = copy_preset_exclusive(original, tmp_path, "Wstęga żółć - Łódź")
    common: dict[str, Any] = {"formats": ["png"], "output_dir": tmp_path / "out"}
    _, _, _, original_plan, _ = plan_jobs(source, preset_name=str(original), **common)
    _, _, _, copied_plan, _ = plan_jobs(source, preset_name=str(copied), **common)
    assert original_plan[0].render_signature == copied_plan[0].render_signature
    first = render(source, preset_name=str(original), **common)[0]
    published = _first_output(first)
    frozen = {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in published.iterdir()}
    again = render(source, preset_name=str(copied), **common)[0]
    assert _job_status(first) == "SUCCEEDED"
    assert _job_status(again) == "SKIPPED"
    assert _first_output(again) == published
    assert {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in published.iterdir()} == frozen
    assert (sha256_file(source), original.read_bytes()) == before
    assert copied.read_bytes() == original.read_bytes()
    assert first["resolved_visual_config"] == again["resolved_visual_config"]
