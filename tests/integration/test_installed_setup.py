"""Exercise the setup verifier's real CPU HTTP/render/probe/alpha path on this OS."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

from ewp_waveform.installed_setup import smoke


def test_installer_setup_real_cpu_smoke(tmp_path: Path) -> None:
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("real CPU verifier requires explicit fixture tools")
    result = smoke(
        {"python": sys.executable, "ffmpeg": ffmpeg, "ffprobe": ffprobe},
        tmp_path / "setup smoke - żółć",
    )
    assert result["ok"] and result["loopback_ready"] and result["sequential_workers"]
    assert result["input_immutable"]
    assert result["native_windows_qualification"] == "not-run"
    assert len(result["publications"]) == 2
    for publication in result["publications"]:
        assert publication["probe"]["codec_name"] == "prores"
        assert publication["alpha_min"] == 0 and publication["alpha_max"] > 0
        assert Path(publication["mov"]).is_file()
