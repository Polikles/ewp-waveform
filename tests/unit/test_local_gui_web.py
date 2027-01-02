"""Run the actual browser adapter with controlled DOM/HTTP, not browser acceptance."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    "scenario", ["reconnect-idle", "reconnect-running", "reconnect-validation", "paths",
                 "installed-output", "backlog", "fallback", "picker-busy", "staged", "drop-first",
                 "aurora"]
)
def test_browser_adapter_regressions(scenario: str) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js unavailable; browser adapter regression harness requires Node.js")
    completed = subprocess.run(
        [
            node,
            str(ROOT / "tests/fixtures/local_gui_web.cjs"),
            str(ROOT / "src/ewp_waveform/web/app.js"),
            scenario,
        ],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert f"PASSED {scenario}" in completed.stdout
