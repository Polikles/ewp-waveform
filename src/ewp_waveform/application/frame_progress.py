"""Small, optional, process-local frame counter for supervised serial jobs."""

from __future__ import annotations

import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from ewp_waveform.config.filenames import no_link_components


def write_frames(current: int, total: int) -> None:
    scratch = Path.cwd() / "tmp"
    if os.environ.get("TMPDIR") != str(scratch):
        return
    no_link_components(scratch)
    with NamedTemporaryFile(dir=scratch, delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(f"{current}/{total}\n".encode("ascii"))
    try:
        temporary.replace(scratch / "frame-count")
    except PermissionError:
        # Windows can refuse replace during a poll. The next tick will retry.
        temporary.unlink(missing_ok=True)


def read_percent(media: Path) -> int | None:
    counter = media / "tmp" / "frame-count"
    try:
        no_link_components(counter)
        with counter.open("rb") as stream:
            current, total = map(int, stream.read(60).split(b"/"))
        if 0 < current <= total:
            return min(99, current * 100 // total)
    except (OSError, ValueError):
        pass  # Telemetry cannot confer successful publication.
    return None
