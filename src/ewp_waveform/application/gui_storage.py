"""Project the disk cost of a sequential WAV batch, before any dispatch."""

from __future__ import annotations

import math
import shutil
import stat
import wave
from dataclasses import dataclass
from pathlib import Path

from ewp_waveform.application.estimate import estimate_output_mb
from ewp_waveform.application.gui_workspace import Selection
from ewp_waveform.config.filenames import no_link_components
from ewp_waveform.config.models import VisualPreset


@dataclass(frozen=True)
class StoragePlan:
    free: float
    output: float
    scratch: float
    reserve: float
    unknown: int
    limits: list[float]

    @property
    def required(self) -> float:
        return self.output + self.scratch + self.reserve


def _seconds(path: Path) -> float:
    if path.suffix.casefold() == ".wav":
        try:
            no_link_components(path)
            if path.is_file():
                with wave.open(str(path), "rb") as source:
                    return source.getnframes() / source.getframerate()
        except (wave.Error, EOFError, OSError, ValueError, ZeroDivisionError):
            pass  # Unknown or unreadable inputs still get ordinary job-local validation.
    return 0.0


def plan_batch(
    root: Path, jobs: list[Selection], presets: dict[str, VisualPreset], reserve: float,
    *, preview: bool = False,
) -> StoragePlan:
    no_link_components(root)
    probe = root
    while True:
        try:
            mode = probe.stat().st_mode
        except FileNotFoundError:
            if probe.parent == probe:
                raise
            probe = probe.parent
            continue
        if not stat.S_ISDIR(mode):
            raise NotADirectoryError(str(probe))
        break
    free = shutil.disk_usage(probe).free / 1024**3
    output = scratch = 0.0
    unknown = 0
    limits = []
    for job in jobs:
        preset = presets[job.preset]
        mb = estimate_output_mb(_seconds(Path(job.audio)), preset, ["prores4444"])
        if mb is None:
            unknown += 1
            output += 8.0
            limits.append(8.0)
            continue
        # The spike is an estimate. Allow one concurrent working copy and
        # headroom for evidence, analysis and variable-rate output.
        size = mb / 1024 * (1.25 if preview else 1)
        output += size
        scratch = max(scratch, size + 1)
        limits.append(float(max(8, math.ceil(2 * size + 1))))
    return StoragePlan(free, output, scratch, reserve, unknown, limits)
