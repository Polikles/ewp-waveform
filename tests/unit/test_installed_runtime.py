"""Resource/import/launcher contracts; installed render acceptance is separate."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest

from ewp_waveform import gui, runtime
from ewp_waveform.application import production_render as production
from ewp_waveform.application.local_gui import ExecutionOptions, LocalGUIController
from ewp_waveform.application.portable_experiments_state import outside_git
from ewp_waveform.config.load import list_performance_profiles, list_presets
from ewp_waveform.paths import project_root


def test_checkout_resources_are_live_and_independent_of_cwd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = runtime.checkout_root()
    assert root is not None
    monkeypatch.chdir(tmp_path)
    assert project_root() == root
    assert root == production.ROOT
    assert list_presets() and list_performance_profiles()
    assert production.CONFIG.is_file()


def test_installed_resources_are_relative_to_package_not_caller(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    package = tmp_path / "private runtime/site-packages/ewp_waveform"
    monkeypatch.setattr(runtime, "__file__", str(package / "runtime.py"))
    monkeypatch.chdir(tmp_path)
    assert runtime.checkout_root() is None
    assert project_root() == package / "resources"
    python = tmp_path / "private runtime" / "python"
    assert runtime.python_module(python, "worker", "--flag") == [
        str(python), "-I", "-B", "-m", "worker", "--flag",
    ]


def test_wheel_inventory_uses_canonical_sources_not_duplicated_snapshots() -> None:
    root = runtime.checkout_root()
    assert root is not None
    config = tomllib.loads((root / "pyproject.toml").read_text())
    mapping = config["tool"]["hatch"]["build"]["targets"]["wheel"]["force-include"]
    required = {
        "presets", "performance", "examples/production", "examples/config.example.toml",
        "schemas", "uv.lock", "pyproject.toml",
    }
    assert required <= set(mapping)
    for source in required:
        assert (root / source).exists()
        assert mapping[source] == f"ewp_waveform/resources/{source}"
    # Web and media lock are already inside the wheel's package tree.
    assert gui.WEB_ROOT.joinpath("app.js").is_file()
    assert (root / "src/ewp_waveform/ffmpeg/portable_ffmpeg_lock.json").is_file()


@pytest.mark.parametrize("installed", [False, True])
def test_child_environment_removes_injected_python_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, installed: bool,
) -> None:
    root = runtime.checkout_root()
    if installed:
        monkeypatch.setattr(runtime, "checkout_root", lambda: None)
    for name in ("PYTHONHOME", "PYTHONPATH", "PYTHONSTARTUP", "PYTHONUSERBASE", "PYTHONINSPECT"):
        monkeypatch.setenv(name, "/untrusted")
    env = production.child_environment(tmp_path)
    assert env["PYTHONNOUSERSITE"] == "1" and env["PYTHONSAFEPATH"] == "1"
    assert not {"PYTHONHOME", "PYTHONSTARTUP", "PYTHONUSERBASE", "PYTHONINSPECT"} & env.keys()
    if installed:
        assert "PYTHONPATH" not in env
    else:
        assert root is not None
        assert env["PYTHONPATH"] == str(root / "src")
    assert env["TMPDIR"] == env["TMP"] == env["TEMP"] == str(tmp_path / "tmp")


def test_module_helper_runs_from_unrelated_cwd_without_script(
    tmp_path: Path,
) -> None:
    observed = subprocess.run(
        runtime.python_module(
            Path(sys.executable), production.HELPER_MODULE, "--_settings",
            "iuris-moving-mouth", "", str(tmp_path),
        ),
        env=production.child_environment(tmp_path), cwd=tmp_path,
        capture_output=True, text=True, timeout=30, check=False,
    )
    assert observed.returncode == 0, observed.stdout + observed.stderr
    settings = json.loads(observed.stdout)
    assert settings["effective_preset"]["name"] == "iuris-moving-mouth"
    assert tomllib.loads(settings["performance_text"])["processing"]["ribbon_finish_lut"] is False
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("installed", [False, True])
@pytest.mark.parametrize("marker", ["directory", "worktree-file"])
def test_git_destination_refusal_needs_no_git_executable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, installed: bool, marker: str,
) -> None:
    root = tmp_path / "repository"
    root.mkdir()
    if marker == "directory":
        (root / ".git").mkdir()
    else:
        (root / ".git").write_text("gitdir: /some/other/worktree")
    monkeypatch.setenv("PATH", "")
    if installed:
        monkeypatch.setattr(runtime, "checkout_root", lambda: None)

    def forbidden(*args: Any, **kwargs: Any) -> Any:
        pytest.fail("Git destination refusal must not execute a child")

    monkeypatch.setattr(subprocess, "run", forbidden)
    with pytest.raises(ValueError, match="outside Git"):
        outside_git([root / "new output"])
    outside_git([tmp_path / "safe new output"])
    assert not (root / "new output").exists()


def test_installed_cli_argv_keeps_render_policy_and_isolates_imports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(runtime, "checkout_root", lambda: None)
    argv = production.cli_command(
        Path(sys.executable), tmp_path / "source.wav", tmp_path, tmp_path / "performance.toml",
    )
    assert argv[:6] == [sys.executable, "-I", "-B", "-m", "ewp_waveform", "render"]
    assert argv[argv.index("--format") + 1] == "prores4444"
    assert not {"--full", "--force", "--start", "--duration", "--cuda"}.intersection(argv)


def test_gui_trusted_cli_passes_exact_python_and_tool_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    tools = [tmp_path / name for name in ("python.exe", "ffmpeg.exe", "ffprobe.exe")]
    for tool in tools:
        tool.write_bytes(b"not executable; launcher argument fixture only")
    captured: list[ExecutionOptions] = []

    def create(controller: LocalGUIController, port: int) -> Any:
        captured.append(controller._options)
        raise OSError("stop before socket bind; validation fixture")

    monkeypatch.setattr(gui, "create_server", create)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    with pytest.raises(SystemExit) as caught:
        gui.main([
            "--no-browser", "--python", str(tools[0]), "--ffmpeg", str(tools[1]),
            "--ffprobe", str(tools[2]),
        ])
    assert caught.value.code == 2
    assert len(captured) == 1
    LocalGUIController(state_dir=tmp_path / ".ewp-waveform/state").close_admission()
    assert captured[0].python == tools[0]
    assert captured[0].ffmpeg == tools[1] and captured[0].ffprobe == tools[2]
    assert "--reserve-gib" not in captured[0].argv()


@pytest.mark.parametrize("arguments", [
    ["--python", "relative-python"], ["--ffmpeg", "/missing/ffmpeg"],
    ["--ffmpeg", "/missing/ffmpeg", "--ffprobe", "/missing/ffprobe"],
])
def test_gui_invalid_trusted_selection_refused_before_server(
    monkeypatch: pytest.MonkeyPatch, arguments: list[str],
) -> None:
    def forbidden(*args: Any, **kwargs: Any) -> Any:
        pytest.fail("invalid launcher options must not start a server")

    monkeypatch.setattr(gui, "create_server", forbidden)
    with pytest.raises(SystemExit) as caught:
        gui.main(["--no-browser", *arguments])
    assert caught.value.code == 2


@pytest.mark.parametrize("key", ["python", "ffmpeg", "ffprobe", "runtime_manifest"])
@pytest.mark.parametrize("mode_field", ["jobs", "audio"])
def test_gui_http_cannot_select_runtime(tmp_path: Path, key: str, mode_field: str) -> None:
    controller = LocalGUIController()
    with pytest.raises(ValueError, match="expected jobs or audio, and output_root only"):
        controller.start({
            mode_field: [], "output_root": str(tmp_path / "unused"), key: os.devnull,
        })
    assert not (tmp_path / "unused").exists()
