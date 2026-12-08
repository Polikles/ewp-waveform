"""Immutable runtime resources and child import policy for checkout and wheel use.

A normal wheel install is unpacked on disk (not zipimport/frozen). Resource paths
come only from this module's location, never the caller's working directory or
an environment override. Acquisition/installer lifecycle is deliberately absent.
"""

from __future__ import annotations

import os
from pathlib import Path


def checkout_root() -> Path | None:
    """Recognize the src layout, without requiring Git or invoking a tool."""
    package = Path(__file__).resolve().parent
    root = package.parent.parent
    if package.parent.name == "src" and (root / "pyproject.toml").is_file():
        return root
    return None


def resource_root() -> Path:
    """Use live checkout data or the wheel's build-time immutable snapshot."""
    return checkout_root() or Path(__file__).resolve().with_name("resources")


def python_module(python: Path, module: str, *arguments: str) -> list[str]:
    """Installed workers ignore CWD, user site and injected Python environment."""
    isolation = [] if checkout_root() is not None else ["-I", "-B"]
    return [str(python), *isolation, "-m", module, *arguments]


def child_environment(media: Path) -> dict[str, str]:
    """Select checkout imports explicitly; installed imports need no path help."""
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("PYTHON")}
    root = checkout_root()
    if root is not None:
        env["PYTHONPATH"] = str(root / "src")
    env.update(
        PYTHONNOUSERSITE="1",
        PYTHONSAFEPATH="1",
        PYTHONDONTWRITEBYTECODE="1",
        TMPDIR=str(media / "tmp"),
        TMP=str(media / "tmp"),
        TEMP=str(media / "tmp"),
    )
    return env
