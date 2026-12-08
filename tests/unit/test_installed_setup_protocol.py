"""Verifier CLI stdout is one strict JSON document, never a progress stream."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
# Mock admission/smoke in a fresh interpreter to cover protocol success/failure
# independently of installed-wheel qualification. Integration uses real smoke.
PROTOCOL_FIXTURE = """
import sys
import threading
sys.path.insert(0, sys.argv.pop(1))
mode = sys.argv.pop(1)
from ewp_waveform import installed_setup as setup

def verify(selection):
    print('verify diagnostic: {not a report}')
    if mode == 'verify-failure':
        raise ValueError('controlled verification failure')
    return {'ok': True, 'native_windows_qualification': 'not-run',
            'scope': 'mocked protocol fixture only'}

def smoke(selection, work):
    print('smoke diagnostic: not JSON')
    worker = threading.Thread(target=lambda: print('joined worker final diagnostic'))
    worker.start()
    worker.join()
    if mode == 'smoke-failure':
        raise ValueError('controlled smoke failure')
    return {'ok': True, 'scope': 'mocked protocol fixture only'}

setup.verify = verify
setup.smoke = smoke
raise SystemExit(setup.main())
"""


@pytest.mark.parametrize("mode", ["success", "verify-failure", "smoke-failure"])
@pytest.mark.parametrize("with_smoke", [False, True])
def test_verifier_subprocess_single_json_success_and_failure(
    tmp_path: Path,
    mode: str,
    with_smoke: bool,
) -> None:
    selection = tmp_path / "selection.json"
    selection.write_text("{}", encoding="utf-8")
    command = [
        sys.executable,
        "-I",
        "-B",
        "-c",
        PROTOCOL_FIXTURE,
        str(ROOT / "src"),
        mode,
        "--selection",
        str(selection),
    ]
    if with_smoke:
        command.extend(("--smoke-root", str(tmp_path / "new smoke root")))
    observed = subprocess.run(command, cwd=tmp_path, capture_output=True, timeout=30, check=False)
    # Strictly parse every stdout byte; do not strip/scan for a trailing object.
    payload = json.loads(observed.stdout)
    failed = mode == "verify-failure" or (mode == "smoke-failure" and with_smoke)
    assert observed.returncode == (2 if failed else 0), observed.stderr.decode()
    assert payload["ok"] is not failed
    assert b"verify diagnostic: {not a report}" in observed.stderr
    assert b"diagnostic" not in observed.stdout
    if failed:
        assert "controlled" in payload["error"]
    else:
        assert payload["native_windows_qualification"] == "not-run"
        assert ("smoke" in payload) is with_smoke
    if with_smoke and mode != "verify-failure":
        assert b"smoke diagnostic" in observed.stderr
        assert b"joined worker final diagnostic" in observed.stderr
    else:
        assert b"joined worker" not in observed.stderr


def test_invalid_selection_also_emits_one_failure_document(tmp_path: Path) -> None:
    selection = tmp_path / "bad.json"
    selection.write_text("not JSON", encoding="utf-8")
    command = [
        sys.executable,
        "-I",
        "-B",
        "-c",
        PROTOCOL_FIXTURE,
        str(ROOT / "src"),
        "success",
        "--selection",
        str(selection),
    ]
    observed = subprocess.run(command, cwd=tmp_path, capture_output=True, timeout=30, check=False)
    assert observed.returncode == 2
    assert json.loads(observed.stdout)["ok"] is False
    assert observed.stderr == b""
