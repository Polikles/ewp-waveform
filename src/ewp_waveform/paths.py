"""Resolve repository / install data directories and operator paths."""

from __future__ import annotations

import os
import re
from pathlib import Path

from ewp_waveform.runtime import resource_root

_WINDOWS_DRIVE = re.compile(r"^([A-Za-z]):[\\/](.*)$")


def project_root() -> Path:
    """Return built-in data root (repository root in a src checkout)."""
    return resource_root()


def builtin_presets_dir() -> Path:
    return project_root() / "presets"


def builtin_performance_dir() -> Path:
    return project_root() / "performance"


def normalize_user_path(value: str | Path) -> Path:
    """Keep native Windows paths; on Linux/WSL map ``D:\\foo`` to ``/mnt/d/foo``."""
    text = str(value).strip().strip('"').strip("'")
    if not text or os.name == "nt":
        return Path(text)
    match = _WINDOWS_DRIVE.match(text)
    if match is not None:
        drive = match.group(1).lower()
        rest = match.group(2).replace("\\", "/")
        return Path(f"/mnt/{drive}/{rest}")
    return Path(text.replace("\\", "/"))
