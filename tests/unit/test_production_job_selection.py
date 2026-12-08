"""Explicit queue selection and controlled readback predicates; no media rendering."""

from __future__ import annotations

import argparse
import errno
import json
import shutil
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest

from ewp_waveform.application import production_render as production
from ewp_waveform.application.portable_experiments_process import ResourceAdmissionError
from ewp_waveform.config.load import load_performance, load_preset


@pytest.mark.parametrize(
    "argv",
    [[], ["--job", "audio.wav"], ["--audio", "a.wav", "--job", "b.wav", "iuris-moving-mouth"]],
)
def test_missing_or_mixed_input_syntax_is_rejected(argv: list[str]) -> None:
    with pytest.raises(SystemExit) as caught:
        production.parser().parse_args(argv)
    assert caught.value.code == 2


def test_performance_cannot_change_legacy_audio_policy(tmp_path: Path) -> None:
    root = tmp_path / "never-created"
    assert (
        production.main(
            ["--audio", "a.wav", "--performance", "balanced", "--output-root", str(root)]
        )
        == 2
    )
    assert not root.exists()


@pytest.mark.parametrize("global_fault", [False, True])
def test_ordered_pairs_isolate_preset_selection_and_preserve_failure_policy(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    global_fault: bool,
) -> None:
    observed: list[tuple[Path, str, Path, Path]] = []
    namespaces: list[argparse.Namespace] = []
    root = tmp_path / "queue"

    def render(args: argparse.Namespace, source: Path, media: Path, evidence: Path) -> None:
        namespaces.append(args)
        observed.append((source, args.job_preset, media, evidence))
        if source == Path("bad.wav"):
            if global_fault:
                raise ResourceAdmissionError("controlled admission refusal")
            raise ValueError("controlled invalid preset")

    monkeypatch.setattr(production, "_render_one", render)
    argv = [
        "--job",
        "first speaker.wav",
        "iuris-ribbon-refined",
        "--job",
        "bad.wav",
        "unknown-preset",
        "--job",
        "first speaker.wav",
        "iuris-moving-mouth",
        "--output-root",
        str(root),
    ]
    assert production.main(argv) == 6
    pairs = [
        (Path("first speaker.wav"), "iuris-ribbon-refined"),
        (Path("bad.wav"), "unknown-preset"),
        (Path("first speaker.wav"), "iuris-moving-mouth"),
    ]
    attempted = pairs[:2] if global_fault else pairs
    assert observed == [
        (source, preset, root / "tracks" / f"{index:02d}", root / "logs" / f"{index:02d}")
        for index, (source, preset) in enumerate(attempted, 1)
    ]
    assert len({id(args) for args in namespaces}) == len(namespaces)
    assert namespaces[0].job_preset == "iuris-ribbon-refined"
    output = capsys.readouterr().out
    assert (
        "1 succeeded, 1 failed, 1 not attempted"
        if global_fault
        else "2 succeeded, 1 failed, 0 not attempted"
    ) in output


@pytest.mark.parametrize("preset", ["iuris-ribbon-refined", "iuris-moving-mouth"])
def test_explicit_settings_use_actual_named_preset_and_serial_cpu_default(
    tmp_path: Path,
    preset: str,
) -> None:
    before = production.PERFORMANCE.read_bytes()
    settings = production.job_settings(preset, "", tmp_path)
    assert settings["effective_preset"] == load_preset(preset).model_dump(mode="json")
    assert Path(settings["preset"]["path"]).stem == preset
    profile_path = tmp_path / "resolved.toml"
    profile_path.write_text(settings["performance_text"], encoding="utf-8")
    profile = load_performance(str(profile_path))
    assert profile.name == "production-cpu-serial"
    assert profile.processing == {
        "jobs": 1,
        "chunk_seconds": 60,
        "ffmpeg_threads": 0,
        "ribbon_finish_lut": False,
    }
    assert profile.workdirs["root"] == (tmp_path / "work").as_posix()
    assert production.PERFORMANCE.read_bytes() == before


def test_saved_variant_and_custom_profile_keep_all_settings_except_scratch(tmp_path: Path) -> None:
    preset_path = tmp_path / "saved variant.toml"
    preset_path.write_bytes(production.PRESET.read_bytes())
    performance_path = tmp_path / "serial execution.toml"
    performance_path.write_text(
        'schema_version=1\nname="custom serial"\n'
        "[processing]\njobs=1\nchunk_seconds=12\nffmpeg_threads=3\n"
        '[workdirs]\nroot="do-not-use"\npersistent=false\n'
        "keep_on_success=false\nkeep_on_failure=true\n",
        encoding="utf-8",
    )
    held = (preset_path.read_bytes(), performance_path.read_bytes())
    settings = production.job_settings(str(preset_path), str(performance_path), tmp_path / "owned")
    assert settings["effective_preset"] == load_preset(str(preset_path)).model_dump(mode="json")
    resolved = tomllib.loads(settings["performance_text"])
    original = tomllib.loads(performance_path.read_text())
    original["workdirs"]["root"] = (tmp_path / "owned/work").as_posix()
    assert resolved == original
    assert held == (preset_path.read_bytes(), performance_path.read_bytes())


def test_nonserial_profile_rejected_instead_of_silently_overridden(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match=r"requires processing\.jobs = 1"):
        production.job_settings("iuris-moving-mouth", "balanced", tmp_path)


def test_unknown_preset_has_no_default_fallback(tmp_path: Path) -> None:
    with pytest.raises(production.SelectionError, match="Unknown config"):
        production.job_settings("missing-style", "", tmp_path)
    assert not list(tmp_path.iterdir())


def test_unknown_performance_has_no_default_fallback(tmp_path: Path) -> None:
    with pytest.raises(production.SelectionError, match="Unknown config"):
        production.job_settings("iuris-moving-mouth", "missing-profile", tmp_path)
    assert not list(tmp_path.iterdir())


def test_relative_toml_paths_resolve_from_caller_not_child_checkout(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    assert production._config_reference("saved style.toml") == str(tmp_path / "saved style.toml")
    assert production._config_reference("iuris-moving-mouth") == "iuris-moving-mouth"


@pytest.mark.parametrize("preset", ["iuris-ribbon-refined", "iuris-moving-mouth"])
def test_explicit_argv_reaches_shared_service_with_unmodified_visuals(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    preset: str,
) -> None:
    from typer.testing import CliRunner

    from ewp_waveform import cli
    from ewp_waveform.application import service
    from ewp_waveform.config.models import PerformanceProfile, VisualPreset
    from ewp_waveform.domain.models import PlannedJob, SourceMedia

    source = tmp_path / "speaker with spaces.wav"
    performance_path = tmp_path / "performance.toml"
    performance_path.write_text(production.performance_text(tmp_path, None), encoding="utf-8")
    observed: list[str] = []

    class ReachedRenderer(RuntimeError):
        pass

    monkeypatch.setattr(service, "discover_paths", lambda *args, **kwargs: [source])
    monkeypatch.setattr(
        service,
        "probe_media",
        lambda path: SourceMedia(
            path=path,
            duration_seconds=0.1,
            sample_rate=48000,
            channels=1,
            codec="pcm_s16le",
            format_name="wav",
            size_bytes=9644,
        ),
    )

    def render_job(
        job: PlannedJob,
        media: SourceMedia,
        visual: VisualPreset,
        performance: PerformanceProfile,
        **kwargs: Any,
    ) -> Any:
        assert job.path == source and media.channels == 1
        assert visual.model_dump() == load_preset(preset).model_dump()
        assert performance.processing["jobs"] == 1
        assert performance.processing["ribbon_finish_lut"] is False
        assert kwargs["formats"] == ["prores4444"]
        assert kwargs["start"] is None and kwargs["duration"] is None
        observed.append(visual.name)
        raise ReachedRenderer  # Stop before encoding; no successful render is fabricated.

    monkeypatch.setattr(service, "render_job", render_job)
    argv = production.cli_command(Path(sys.executable), source, tmp_path, performance_path, preset)
    result = CliRunner().invoke(cli.app, argv[3:])
    assert isinstance(result.exception, ReachedRenderer), result.output or repr(result.exception)
    assert observed == [preset]


@pytest.mark.parametrize("lut", [False, True])
def test_publication_predicates_require_lut_only_when_selected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    lut: bool,
) -> None:
    from ewp_waveform.application import results

    # Controlled predicate fixture, explicitly NOT a rendered or schema-qualified asset.
    project = tmp_path / "project"
    project.mkdir()
    mov = project / "asset.mov"
    mov.write_bytes(b"not media; readback predicate fixture")
    payload: dict[str, Any] = {
        "job": {"status": "SUCCEEDED"},
        "outputs": [{"format": "prores4444", "path": str(mov)}],
        "preset": {"name": "fixture"},
        "resolved_visual_config": {},
        "resolved_performance_config": {"ribbon_finish_lut": lut},
        "performance": {"extras": {}},
        "analysis": {"encode_workers": 1},
    }
    if lut:
        payload["performance"]["extras"]["ribbon_finish_lut"] = {
            "status": "succeeded",
            "qualification": {"passed": True},
        }
    result = project / "fixture_results.json"
    result.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setattr(results, "result_payload_errors", lambda value: [])
    assert production.publication_summary(tmp_path, require_lut=lut)["lut_qualified"] is lut
    with pytest.raises(ValueError, match="LUT policy differs"):
        production.publication_summary(tmp_path, require_lut=not lut)
    if lut:
        payload["performance"]["extras"] = {}
        result.write_text(json.dumps(payload), encoding="utf-8")
        with pytest.raises(ValueError, match="qualification did not pass"):
            production.publication_summary(tmp_path)
    payload["analysis"]["encode_workers"] = 2
    result.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match=r"not serial|qualification did not pass"):
        production.publication_summary(tmp_path, require_lut=lut)


@pytest.mark.parametrize("selection", ["unknown", "toml", "model", "profile"])
def test_settings_entrypoint_certifies_only_known_selection_errors(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    selection: str,
) -> None:
    preset, profile = "unknown-preset", ""
    if selection in {"toml", "model"}:
        path = tmp_path / "invalid.toml"
        path.write_text("[broken" if selection == "toml" else "schema_version=1", encoding="utf-8")
        preset = str(path)
    elif selection == "profile":
        preset, profile = "iuris-moving-mouth", "balanced"
    assert production.main(["--_settings", preset, profile, str(tmp_path)]) == 2
    output = capsys.readouterr().out
    assert production._settings_selection_failure(
        {"returncode": 2, "error": None, "stdout": output}
    )
    assert json.loads(output)["error"]


@pytest.mark.parametrize(
    "error",
    [
        OSError(errno.EIO, "controlled read I/O"),
        OSError(errno.ENOSPC, "controlled device full"),
        PermissionError(errno.EACCES, "controlled config permission refusal"),
        ValueError("unclassified helper defect"),
    ],
)
def test_selection_load_does_not_certify_storage_or_unclassified_failures(error: Exception) -> None:
    def fail() -> Any:
        raise error

    with pytest.raises(type(error)) as caught:
        production._selection_load(fail)
    assert caught.value is error
    assert not isinstance(caught.value, production.SelectionError)


@pytest.mark.parametrize(
    "error",
    [
        FileNotFoundError("controlled hashing target disappeared"),
        OSError(errno.EIO, "controlled hashing I/O"),
    ],
)
def test_hashing_failures_never_become_local_selection_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
) -> None:
    def fail(path: Path) -> Any:
        raise error

    monkeypatch.setattr(production, "identity", fail)
    with pytest.raises(type(error)) as caught:
        production.main(["--_settings", "iuris-moving-mouth", "", str(tmp_path)])
    assert caught.value is error


@pytest.mark.parametrize(
    "record",
    [
        {"returncode": 1, "error": None, "stdout": ""},
        {"returncode": 2, "error": None, "stdout": "Traceback: unknown failure"},
        {"returncode": 2, "error": None, "stdout": "{}"},
        {"returncode": -9, "error": None, "stdout": ""},
        {
            "returncode": 2,
            "error": "timeout",
            "stdout": json.dumps(
                {
                    "helper": "settings",
                    "status": "selection_error",
                    "error": "missing preset",
                }
            ),
        },
    ],
)
def test_uncertified_exit_or_supervision_failure_is_not_local(record: dict[str, Any]) -> None:
    assert not production._settings_selection_failure(record)


@pytest.mark.parametrize("helper", ["settings", "publication-readback"])
@pytest.mark.parametrize("mode", ["uncertified", "certified", "malformed-success"])
def test_helper_scope_survives_parent_command_boundary(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    helper: str,
    mode: str,
) -> None:
    # Controlled supervisor records, not subprocess execution or rendered media.
    source = tmp_path / "fixture.wav"
    source.write_bytes(b"not media; command-classification fixture")
    tools = tmp_path / "bin"
    tools.mkdir()
    ffmpeg, ffprobe = tools / "ffmpeg", tools / "ffprobe"
    for path in (ffmpeg, ffprobe):
        path.write_bytes(b"not executable; selected-tool identity fixture")
    attempted: list[Path] = []
    settings = production.job_settings("iuris-moving-mouth", "", tmp_path)
    rejection = json.dumps(
        {
            "helper": "settings",
            "status": "selection_error",
            "error": "controlled missing preset",
        }
    )

    def command(argv: list[str], folder: Path, **kwargs: Any) -> dict[str, Any]:
        attempted.append(folder)
        folder.mkdir(parents=True)
        output = json.dumps(settings) if folder.name == "settings" else "{}"
        code = 0
        if folder.name == helper:
            code = 0 if mode == "malformed-success" else 2 if mode == "certified" else 1
            output = (
                "{}" if mode == "malformed-success" else rejection if mode == "certified" else ""
            )
        (folder / "stdout.txt").write_text(output, encoding="utf-8")
        return {"returncode": code, "error": None, "stdout": output, "shutdown_verified": True}

    monkeypatch.setattr(production, "check_budget", lambda *args: {})
    monkeypatch.setattr(production, "select_tools", lambda *args: (ffmpeg, ffprobe))
    monkeypatch.setattr(shutil, "which", lambda name, **kwargs: str(tools / name))
    monkeypatch.setattr(production, "run_command", command)
    output = tmp_path / "queue"
    argv = [
        "--job",
        str(source),
        "iuris-moving-mouth",
        "--job",
        str(source),
        "iuris-moving-mouth",
        "--python",
        sys.executable,
        "--output-root",
        str(output),
    ]
    assert production.main(argv) == 2
    local = helper == "settings" and mode == "certified"
    slots = [folder.parent.name for folder in attempted if folder.name == helper]
    assert slots == (["01", "02"] if local else ["01"])
    expected = (
        "0 succeeded, 2 failed, 0 not attempted"
        if local
        else ("0 succeeded, 1 failed, 1 not attempted")
    )
    assert expected in capsys.readouterr().out
    failure = json.loads((output / "logs/01/failure.json").read_text())["error"]
    if not local:
        assert "helper" in failure or "publication readback failed" in failure
