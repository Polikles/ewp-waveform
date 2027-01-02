"""Reuse-only sequential launcher for ordinary full-file CPU waveform jobs.

Stdlib bootstrap only. Rendering stays behind the public CLI/application service;
there are no experimental adapters, dependency installers, or recovery changes.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import os
import shutil
import sys
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, TypeVar

from ewp_waveform.application.portable_experiments_dependencies import (
    prepared_environment,
    prepared_ffmpeg_root,
    require_process_safe,
)
from ewp_waveform.application.portable_experiments_process import (
    MonitorFailureError,
    ProcessOwnershipError,
    ResourceAdmissionError,
    StorageObservationError,
    run_command,
)
from ewp_waveform.application.portable_experiments_state import (
    check_budget,
    environment_details,
    identity,
    outside_git,
    save,
    verify,
)
from ewp_waveform.runtime import (
    checkout_root,
    python_module,
    resource_root,
)
from ewp_waveform.runtime import (
    child_environment as child_environment,
)

ROOT = resource_root()
# Retained checkout adapter location for developer tooling; workers use -m below.
DRIVER = ROOT / "scripts/render_refined_ribbon.py"
PRESET = ROOT / "presets/iuris-ribbon-refined-production.toml"
PERFORMANCE = ROOT / "performance/ribbon-lut.toml"
GUI_RIBBONS = {str((ROOT / "presets" / f"ribbon-{kind}.toml").resolve())
               for kind in ("scaled", "centered")}
GUI_MOTION_RIBBONS = GUI_RIBBONS | {str((ROOT / "presets/ribbon-aurora.toml").resolve())}
CONFIG = ROOT / "examples/production/refined-ribbon.toml"
PREPARATIONS = Path.home() / ".local/state/ewp-portable-experiments"
GIB = 1024**3
SETTINGS_SELECTION_EXIT = 2
HELPER_MODULE = "ewp_waveform.application.production_render"
T = TypeVar("T")


class SelectionError(ValueError):
    """Known invalid user selection, safe to continue after verified child shutdown."""


def _selection_load(action: Callable[[], T]) -> T:  # noqa: UP047 - keep bootstrap syntax portable
    # Only lookup/decoding/model validation of selected config is entry-local.
    # Hashing, publication reads and arbitrary helper defects must not use this wrapper.
    import tomllib

    from pydantic import ValidationError

    try:
        return action()
    except (FileNotFoundError, tomllib.TOMLDecodeError, UnicodeDecodeError, ValidationError) as exc:
        raise SelectionError(str(exc)) from exc


def cli_command(
    python: Path, audio: Path, media: Path, performance: Path, preset: str | Path = PRESET
) -> list[str]:
    """Exactly one ordinary full-file render; no --full campaign or clip bounds."""
    return [
        *python_module(python, "ewp_waveform"),
        "render",
        str(audio),
        "--config",
        str(CONFIG),
        "--preset",
        str(preset),
        "--performance",
        str(performance),
        "--format",
        "prores4444",
        "--output-dir",
        str(media / "output"),
    ]


def _toml_value(value: Any) -> str:
    if isinstance(value, dict):
        items = ", ".join(f"{json.dumps(key)} = {_toml_value(item)}" for key, item in value.items())
        return "{ " + items + " }"
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(item) for item in value) + "]"
    if isinstance(value, (str, bool, int, float)):
        return json.dumps(value, allow_nan=False)
    raise SelectionError(f"unsupported performance value: {value!r}")


def performance_text(media: Path, performance: Path | None = PERFORMANCE) -> str:
    """Relocate scratch only; None selects the explicit-job serial non-LUT policy."""
    if performance == PERFORMANCE:
        # Preserve the saved production helper's exact existing policy.
        return PERFORMANCE.read_text(encoding="utf-8").replace(
            "[workdirs]", "[workdirs]\nroot = " + json.dumps((media / "work").as_posix())
        )
    from ewp_waveform.config.load import load_performance

    loaded = (
        _selection_load(lambda: load_performance(str(performance)))
        if performance is not None
        else load_performance(str(PERFORMANCE))
    )
    profile = loaded.model_dump(exclude_none=True)
    if performance is None:
        profile["name"] = "production-cpu-serial"
        profile["description"] = "Ordinary serial CPU execution without ribbon-only LUT finishing."
        profile["processing"]["ribbon_finish_lut"] = False
    jobs = profile["processing"].get("jobs", 1)
    if type(jobs) is not int or jobs != 1:
        raise SelectionError("production queue requires processing.jobs = 1")
    profile["workdirs"]["root"] = (media / "work").as_posix()
    return "\n".join(f"{json.dumps(key)} = {_toml_value(value)}" for key, value in profile.items())


def job_settings(
    preset: str, performance: str, media: Path, color: str | None = None,
    idle_activity: float | None = None,
) -> dict[str, Any]:
    """Resolve explicit jobs in the prepared interpreter, not the stdlib bootstrap."""
    from ewp_waveform.config.load import load_preset, resolve_named_toml
    from ewp_waveform.config.ribbon import apply_public_appearance
    from ewp_waveform.paths import builtin_performance_dir, builtin_presets_dir

    preset_path = _selection_load(
        lambda: resolve_named_toml(preset, builtin_presets_dir())
    ).resolve()
    visual = _selection_load(lambda: apply_public_appearance(
        load_preset(str(preset_path)), waveform_color=color, idle_activity=idle_activity,
    ))
    performance_path = (
        _selection_load(
            lambda: resolve_named_toml(performance, builtin_performance_dir())
        ).resolve()
        if performance
        else None
    )
    return {
        "preset": identity(preset_path),
        "effective_preset": visual.model_dump(mode="json"),
        "base_performance": identity(performance_path or PERFORMANCE),
        "performance_text": performance_text(media, performance_path),
    }


def _config_reference(value: str) -> str:
    # Children use private scratch CWDs; explicit paths belong to the caller.
    if Path(value).suffix == ".toml" or "/" in value or "\\" in value:
        return str(Path(value).expanduser().absolute())
    return value


def publication_summary(output: Path, require_lut: bool = True) -> dict[str, Any]:
    """Read back the ordinary service's published schema-valid result and asset."""
    from ewp_waveform.application.results import result_payload_errors

    results = list(output.glob("*/*_results.json"))
    if len(results) != 1:
        raise ValueError(f"expected exactly one published result, observed {len(results)}")
    payload = json.loads(results[0].read_text(encoding="utf-8"))
    errors = result_payload_errors(payload)
    if errors or payload["job"]["status"] != "SUCCEEDED":
        raise ValueError(f"ordinary CLI publication did not succeed: {errors}: {payload['job']}")
    outputs = payload["outputs"]
    if len(outputs) != 1 or outputs[0]["format"] != "prores4444":
        raise ValueError("expected one published ProRes MOV")
    mov = Path(outputs[0]["path"])
    if not mov.resolve().is_relative_to(output.resolve()) or not mov.is_file():
        raise ValueError("published asset missing or outside owned output")
    resolved_performance = payload["resolved_performance_config"]
    if resolved_performance.get("ribbon_finish_lut", False) is not require_lut:
        raise ValueError("published LUT policy differs from requested execution")
    if require_lut:
        diagnostic = payload["performance"]["extras"].get("ribbon_finish_lut", {})
        if diagnostic.get("status") != "succeeded" or not diagnostic.get("qualification", {}).get(
            "passed"
        ):
            raise ValueError("per-encode CPU LUT qualification did not pass")
    if payload["analysis"]["encode_workers"] != 1:
        raise ValueError("ordinary production render was not serial")
    return {
        "status": "SUCCEEDED",
        "result_json": str(results[0]),
        "output": identity(mov),
        "lut_qualified": require_lut,
        "encode_workers": 1,
        "preset": payload["preset"],
        "resolved_visual_config": payload["resolved_visual_config"],
        "resolved_performance_config": resolved_performance,
        "scope": "ordinary service validated/published; no new performance or NLE qualification",
    }


def select_tools(
    explicit_ffmpeg: Path | None,
    explicit_ffprobe: Path | None,
    preparations: Path,
    store: Path,
) -> tuple[Path, Path]:
    """Prefer retained pinned Windows tools; never acquire or repair anything."""
    if bool(explicit_ffmpeg) != bool(explicit_ffprobe):
        raise ValueError("supply both --ffmpeg and --ffprobe, or neither")
    if explicit_ffmpeg is not None and explicit_ffprobe is not None:
        pair = explicit_ffmpeg, explicit_ffprobe
    elif os.name == "nt":
        from ewp_waveform.ffmpeg.portable_tools import read_lock, verify_install

        tool_lock = Path(__file__).resolve().parents[1] / "ffmpeg/portable_ffmpeg_lock.json"
        base = prepared_ffmpeg_root(
            preparations, store / "ffmpeg" / identity(tool_lock)["sha256"], []
        )
        directory = base / read_lock()["archive_root"]
        if directory.exists():
            info = verify_install(directory)
            pair = Path(info["ffmpeg"]), Path(info["ffprobe"])
        else:
            pair = Path(shutil.which("ffmpeg") or ""), Path(shutil.which("ffprobe") or "")
    else:
        pair = Path(shutil.which("ffmpeg") or ""), Path(shutil.which("ffprobe") or "")
    ffmpeg, ffprobe = (p.expanduser().absolute() for p in pair)
    expected = ("ffmpeg.exe", "ffprobe.exe") if os.name == "nt" else ("ffmpeg", "ffprobe")
    if (
        not ffmpeg.is_file()
        or not ffprobe.is_file()
        or (ffmpeg.name.lower(), ffprobe.name.lower()) != expected
        or ffmpeg.parent.resolve() != ffprobe.parent.resolve()
    ):
        raise ValueError(
            "existing same-bin ffmpeg/ffprobe required; supply --ffmpeg PATH --ffprobe PATH; "
            "no install/download attempted"
        )
    return ffmpeg, ffprobe


def parser(*, embedded: bool = False) -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    inputs = result.add_mutually_exclusive_group(required=not embedded)
    inputs.add_argument(
        "--audio",
        type=Path,
        action="append",
        help="repeat for each saved production refined-ribbon render (unchanged CPU/LUT)",
    )
    inputs.add_argument(
        "--job",
        nargs=2,
        action="append",
        metavar=("AUDIO", "PRESET"),
        help="repeat ordered AUDIO and preset name/TOML path pairs; serial CPU, non-LUT by default",
    )
    result.add_argument(
        "--performance", help="name/TOML path for --job only; must request jobs=1; no fallback"
    )
    result.add_argument("--python", type=Path, help="existing locked Python 3.12 (never installed)")
    result.add_argument("--ffmpeg", type=Path)
    result.add_argument("--ffprobe", type=Path)
    result.add_argument("--preparations-root", type=Path, default=PREPARATIONS)
    result.add_argument("--managed-root", type=Path, help="existing preparation registry/tools")
    result.add_argument(
        "--output-root", type=Path, help="must be NEW; default ~/Videos/ewp-waveform/ID"
    )
    result.add_argument("--evidence-root", type=Path, help="must be NEW; default OUTPUT_ROOT/logs")
    result.add_argument("--max-growth-gib", type=float, default=8.0, help="per input")
    result.add_argument("--reserve-gib", type=float, default=10.0)
    result.add_argument("--timeout-seconds", type=float, default=86400.0)
    return result


def _blocks_queue(exc: Exception) -> bool:
    # An I/O error can escape run_command before its ownership/resource record
    # returns (for example while persisting result.json). Never infer safe
    # shutdown or writable evidence from a missing record or a free-space sample.
    return isinstance(
        exc,
        (
            OSError,
            ProcessOwnershipError,
            ResourceAdmissionError,
            StorageObservationError,
            MonitorFailureError,
        ),
    )


def _settings_selection_failure(record: dict[str, Any]) -> bool:
    """Only a certified selection rejection permits helper-failure continuation."""
    if record["returncode"] != SETTINGS_SELECTION_EXIT or record["error"]:
        return False
    try:
        failure = json.loads(record.get("stdout", ""))
    except (ValueError, TypeError):
        return False
    return (
        isinstance(failure, dict)
        and set(failure) == {"helper", "status", "error"}
        and failure["helper"] == "settings"
        and failure["status"] == "selection_error"
        and isinstance(failure["error"], str)
    )


def _render_one(args: argparse.Namespace, source: Path, media: Path, evidence: Path) -> None:
    """Run and verify one ordinary job inside its own output, scratch and log roots."""
    failure_root: Path | None = None
    try:
        try:
            audio = source.expanduser().resolve(strict=True)
            if not audio.is_file():
                raise ValueError("--audio must be one file, not a directory")
        except (FileNotFoundError, NotADirectoryError, PermissionError) as exc:
            # Only known source-local refusals are safe to continue. I/O/device
            # errors and errors on our output/evidence roots remain global.
            raise ValueError(f"input unavailable: {source}: {exc}") from exc
        outside_git([media, evidence], audio)
        media.mkdir(parents=True, exist_ok=False)
        evidence.mkdir(parents=True, exist_ok=False)
        failure_root = evidence
        for folder in (media / "tmp", media / "work"):
            folder.mkdir()
        limits = {
            "growth_bytes": args.max_growth_gib * GIB,
            "reserve_bytes": args.reserve_gib * GIB,
            "memory_floor_bytes": 128 * 1024**2,
            "accounting_roots": [str(media), str(evidence)],
            "baseline_bytes": 0,
            "budget_scope": "new ordinary-render output, work, scratch and logs; no setup",
        }
        env = child_environment(media)

        def monitor() -> dict[str, Any]:
            try:
                return check_budget(evidence, media, limits)
            except Exception as exc:
                if _blocks_queue(exc):
                    raise
                # Direct admission/final checks need the same fail-closed
                # behavior as monitor callbacks inside run_command.
                raise MonitorFailureError(f"resource monitor failed: {exc}") from exc

        def command(
            command_argv: list[str], folder: Path, timeout: float, *, helper: str | None = None
        ) -> dict[str, Any]:
            record = run_command(
                command_argv,
                folder,
                timeout=timeout,
                env=env,
                cwd=media,
                monitor=monitor,
                final_monitor=monitor,
            )
            require_process_safe(record)
            if record["returncode"] != 0 or record["error"]:
                details = (
                    "\n".join(
                        f"{name}: {record[name]}"
                        for name in ("error", "stderr", "stdout")
                        if record.get(name)
                    )
                    or "no command diagnostics"
                )
                details = details.replace("\r\n", "\n")
                message = (
                    f"command failed (returncode={record['returncode']}); see {folder}\n{details}"
                )
                if helper == "settings" and _settings_selection_failure(record):
                    raise SelectionError(message)
                if helper is not None:
                    raise StorageObservationError(f"unverified {helper} helper: {message}")
                raise ValueError(message)
            return record

        def probe(python: Path, folder: Path, *, optional: bool = False) -> dict[str, Any]:
            if optional:
                raise ValueError("ordinary CPU production never requests an optional runtime")
            command(
                python_module(python, HELPER_MODULE, "--_environment"),
                folder,
                120,
            )
            value: dict[str, Any] = json.loads((folder / "stdout.txt").read_text(encoding="utf-8"))
            return value

        save(evidence / "admission.json", monitor())
        try:
            before = identity(audio)
            source_mtime = audio.stat().st_mtime_ns
        except (FileNotFoundError, NotADirectoryError, IsADirectoryError, PermissionError) as exc:
            raise ValueError(f"input unavailable: {source}: {exc}") from exc
        store = (args.managed_root or args.preparations_root / "managed-dependencies").expanduser()
        candidates = (
            [args.python.expanduser().absolute()]
            if args.python
            else [
                ROOT / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")
                if checkout_root() is not None
                else Path(sys.executable)
            ]
        )
        python = candidates[0]
        if python.is_file():
            environment = probe(python, evidence / "runtime")
        elif args.python:
            raise ValueError(f"explicit --python missing: {python}; no install attempted")
        else:
            reused = prepared_environment(store, ROOT, "runtime", evidence, probe)
            if reused is None:
                raise ValueError(
                    "no verified prepared Python 3.12; use --python PATH; no install attempted"
                )
            python, environment, receipt = reused
            save(evidence / "runtime-reuse.json", receipt)
        save(evidence / "environment.json", environment)
        ffmpeg, ffprobe = select_tools(
            args.ffmpeg, args.ffprobe, args.preparations_root.expanduser(), store
        )
        tools = {"ffmpeg": identity(ffmpeg), "ffprobe": identity(ffprobe)}
        env["PATH"] = str(ffmpeg.parent) + os.pathsep + env.get("PATH", "")
        if any(
            not os.path.samefile(shutil.which(name, path=env["PATH"]) or "", path)
            for name, path in (("ffmpeg", ffmpeg), ("ffprobe", ffprobe))
        ):
            raise ValueError("selected PATH does not resolve the exact requested tools")
        for name, path in (("ffmpeg", ffmpeg), ("ffprobe", ffprobe)):
            command([str(path), "-version"], evidence / (name + "-version"), 30)
        requested_preset = getattr(args, "job_preset", None)
        idle = (getattr(args, "gui_idle_percent", 0)
                if requested_preset is None or requested_preset in GUI_MOTION_RIBBONS else 0)
        color = getattr(args, "waveform_color", None)
        settings: dict[str, Any] | None = None
        if requested_preset is not None:
            try:
                command(
                    [
                        *python_module(python, HELPER_MODULE),
                        "--_settings",
                        args.preset_reference,
                        args.performance_reference or "",
                        str(media),
                        *([color or ""] if color or idle else []),
                        *([str(idle / 100)] if idle else []),
                    ],
                    evidence / "settings",
                    120,
                    helper="settings",
                )
                settings = json.loads(
                    (evidence / "settings/stdout.txt").read_text(encoding="utf-8")
                )
                if not isinstance(settings, dict) or not (
                    isinstance(settings["preset"]["path"], str)
                    and isinstance(settings["effective_preset"], dict)
                    and isinstance(settings["base_performance"], dict)
                    and isinstance(settings["performance_text"], str)
                ):
                    raise ValueError("invalid settings helper response")
            except SelectionError:
                raise
            except Exception as exc:
                if _blocks_queue(exc):
                    raise
                raise StorageObservationError(f"settings helper readback failed: {exc}") from exc
        performance = media / "performance.toml"
        with performance.open("x", encoding="utf-8") as stream:
            stream.write(settings["performance_text"] if settings else performance_text(media))
        render_argv = cli_command(
            python, audio, media, performance, settings["preset"]["path"] if settings else PRESET
        )
        if color:
            render_argv.extend(("--waveform-color", color))
        if idle:
            render_argv.extend(("--idle-activity", str(idle / 100)))
        save(
            evidence / "request.json",
            {
                "audio": before,
                **({"waveform_color": color} if color else {}),
                "tools": tools,
                "requested_preset": requested_preset if settings else str(PRESET),
                "requested_performance": args.performance if settings else str(PERFORMANCE),
                "preset": settings["preset"] if settings else identity(PRESET),
                "base_performance": (
                    settings["base_performance"] if settings else identity(PERFORMANCE)
                ),
                **({"effective_preset": settings["effective_preset"]} if settings else {}),
                "performance": identity(performance),
                "config": identity(CONFIG),
                "argv": render_argv,
                "limits": limits,
                "mode": (
                    "ordinary full-file CPU serial; no experimental --full"
                    if settings
                    else "ordinary full-file CPU serial/LUT; no experimental --full"
                ),
            },
        )
        print(f"Output root: {media}\nLogs: {evidence}", flush=True)
        if getattr(args, "gui_frames", False):
            env["EWP_GUI_FRAME_COUNTS"] = "1"
        command(render_argv, evidence / "ordinary-cli", args.timeout_seconds)
        verify_argv = python_module(
            python, HELPER_MODULE, "--_verify", str(media / "output")
        )
        if settings:
            verify_argv.append(str(performance))
        try:
            command(
                verify_argv,
                evidence / "publication-readback",
                120,
                helper="publication-readback",
            )
            summary = json.loads(
                (evidence / "publication-readback/stdout.txt").read_text(encoding="utf-8")
            )
            if not isinstance(summary, dict) or not (
                summary["status"] == "SUCCEEDED"
                and isinstance(summary["output"]["path"], str)
                and isinstance(summary["result_json"], str)
            ):
                raise ValueError("invalid publication helper response")
            if color and summary["resolved_visual_config"]["color"] != color:
                raise ValueError("published color differs from requested job")
            if idle and summary["resolved_visual_config"]["fixed_axis_recipe"][
                "idle_activity"
            ] != idle / 100:
                raise ValueError("published idle activity differs from requested job")
            if settings:
                if summary["preset"]["name"] != settings["effective_preset"]["name"]:
                    raise ValueError("published preset differs from requested job")
                effective = summary["resolved_visual_config"].get("effective_preset")
                if effective is not None and effective != settings["effective_preset"]:
                    raise ValueError("published effective preset differs from requested job")
        except Exception as exc:
            if _blocks_queue(exc):
                raise
            raise StorageObservationError(f"publication readback failed: {exc}") from exc
        if getattr(args, "gui_preview", False):
            from fractions import Fraction

            from ewp_waveform.config.filenames import no_link_components
            from ewp_waveform.ffmpeg.viewing import ViewingCopy

            # Only the verified master feeds the viewing copy. Never replace
            # it or amend the canonical result with an unvalidated artifact.
            master = Path(summary["output"]["path"])
            metadata = json.loads(Path(summary["result_json"]).read_bytes())
            valid = metadata["validation"]
            viewing = ViewingCopy(
                valid["width"], valid["height"], valid["frames"],
                Fraction(str(metadata["resolved_visual_config"]["fps"])),
            )
            temporary = media / "tmp" / "preview.mp4"
            destination = media / "previews" / master.with_suffix(".mp4").name
            no_link_components(temporary)
            no_link_components(master)
            command(viewing.encode(ffmpeg, master, temporary),
                    evidence / "preview-encode", args.timeout_seconds, helper="preview")
            check = evidence / "preview-probe"
            command(viewing.probe(ffprobe, temporary), check,
                    args.timeout_seconds, helper="preview-probe")
            if (check / "stderr.txt").stat().st_size:
                raise StorageObservationError("preview decode diagnostics")
            try:
                viewing.validate((check / "stdout.txt").read_bytes())
            except (ValueError, KeyError, TypeError, ArithmeticError) as exc:
                raise StorageObservationError(f"MP4 validation failed: {exc}") from exc
            verify(summary["output"])
            destination.parent.mkdir(exist_ok=False)
            no_link_components(destination)
            os.link(temporary, destination)
            temporary.unlink()
            summary["preview"] = identity(destination)
        verify(before)
        if audio.stat().st_mtime_ns != source_mtime:
            raise ValueError("source modification time changed")
        for item in tools.values():
            verify(item)
        if getattr(args, "gui_flat", False):
            from ewp_waveform.application.gui_publication import deliver_job

            monitor()  # Count staged media before transferring it to the shared folder.
            try:
                deliver_job(media, args.output_root / "output", summary)
            except Exception as exc:
                raise StorageObservationError(f"batch publication failed: {exc}") from exc
        save(evidence / "publication.json", {**summary, "source_unchanged": True})
        save(evidence / "final-storage.json", monitor())
        monitor()  # Include final evidence serialization in admission.
        print(f"SUCCEEDED: {summary['output']['path']}\nResult: {summary['result_json']}")
        if "preview" in summary:
            print(f"MP4: {summary['preview']['path']}", flush=True)
    except (OSError, ValueError, RuntimeError) as exc:
        if failure_root is not None:
            try:
                save(failure_root / "failure.json", {"status": "FAILED", "error": str(exc)})
            except OSError as log_error:
                # Even a broken diagnostic stream must not replace the primary
                # ownership/resource exception with a secondary logging error.
                with contextlib.suppress(OSError):
                    print(
                        f"Could not write failure log in {failure_root}: {log_error}",
                        file=sys.stderr,
                    )
                if not _blocks_queue(exc):
                    raise StorageObservationError(
                        f"failure evidence unavailable in {failure_root}: {log_error}; "
                        f"original failure: {exc}"
                    ) from exc
                # Preserve a stronger original ownership/resource refusal even
                # when recording that refusal also fails.
        raise


@dataclass(frozen=True)
class JobEvent:
    """One-based queue transition; success follows all publication/final checks."""

    index: int
    state: Literal["RUNNING", "SUCCEEDED", "FAILED", "NOT_ATTEMPTED"]
    media: Path
    evidence: Path
    error: str = ""
    queue_blocked: bool = False


Observer = Callable[[JobEvent], None]


def _notify(observer: Observer | None, event: JobEvent) -> None:
    if observer is not None:
        try:
            observer(event)
        except Exception as exc:
            # A broken observer must never turn uncertain supervision/readback
            # into permission to dispatch another job.
            raise MonitorFailureError(f"queue observer failed: {exc}") from exc


@dataclass(frozen=True)
class RenderEntry:
    """One sequential dispatch. An omitted preset selects saved production CPU/LUT."""

    source: Path
    preset: str | None = None
    color: str | None = None


def main(argv: list[str] | None = None, *, observer: Observer | None = None) -> int:
    args_list = list(sys.argv[1:] if argv is None else argv)
    if args_list == ["--_environment"]:
        print(json.dumps(environment_details(ROOT)))
        return 0
    if len(args_list) == 2 and args_list[0] == "--_verify":
        print(json.dumps(publication_summary(Path(args_list[1]))))
        return 0
    if len(args_list) == 3 and args_list[0] == "--_verify":
        from ewp_waveform.config.load import load_performance

        profile = load_performance(args_list[2])
        print(
            json.dumps(
                publication_summary(
                    Path(args_list[1]),
                    require_lut=bool(profile.processing.get("ribbon_finish_lut", False)),
                )
            )
        )
        return 0
    if len(args_list) in (4, 5, 6) and args_list[0] == "--_settings":
        try:
            settings = job_settings(
                args_list[1], args_list[2], Path(args_list[3]),
                args_list[4] if len(args_list) >= 5 and args_list[4] else None,
                float(args_list[5]) if len(args_list) == 6 else None,
            )
        except SelectionError as exc:
            print(
                json.dumps({"helper": "settings", "status": "selection_error", "error": str(exc)})
            )
            return SETTINGS_SELECTION_EXIT
        print(json.dumps(settings))
        return 0
    args = parser().parse_args(args_list)
    jobs = (
        [RenderEntry(Path(audio), preset) for audio, preset in args.job]
        if args.job
        else [RenderEntry(audio) for audio in args.audio]
    )
    return run_queue(args, jobs, observer=observer)


def run_queue(
    args: argparse.Namespace, jobs: list[RenderEntry], *, observer: Observer | None = None,
) -> int:
    """Share admission, supervision and publication between the CLI and local GUI."""
    if not jobs:
        raise ValueError("select at least one audio file")
    count = len(jobs)
    identifier = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:12]
    output_root = args.output_root or Path.home() / "Videos/ewp-waveform" / identifier
    evidence_root = args.evidence_root or output_root / "logs"
    separate = count > 1 or getattr(args, "gui_flat", False)
    try:
        if args.performance and any(job.preset is None for job in jobs):
            raise ValueError("--performance requires --job; --audio keeps its saved CPU/LUT policy")
        for name in ("max_growth_gib", "reserve_gib", "timeout_seconds"):
            value = getattr(args, name)
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"--{name.replace('_', '-')} must be finite and positive")
        if bool(args.ffmpeg) != bool(args.ffprobe):
            raise ValueError("supply both --ffmpeg and --ffprobe, or neither")
        output_root = output_root.expanduser().resolve()
        evidence_root = evidence_root.expanduser().resolve()
        if output_root.exists() or evidence_root.exists():
            raise FileExistsError(
                "output/evidence root already exists; use NEW paths; never overwrite"
            )
        if output_root.is_relative_to(evidence_root):
            raise ValueError("output root must not be inside evidence root")
        tracks = output_root / "tracks"
        if separate:
            if evidence_root.is_relative_to(tracks):
                raise ValueError("evidence root must be outside the batch tracks directory")
            outside_git([output_root, evidence_root])
            output_root.mkdir(parents=True, exist_ok=False)
            evidence_root.mkdir(parents=True, exist_ok=False)
            if getattr(args, "gui_flat", False):
                (output_root / "output").mkdir()
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"REFUSED/FAILED: {exc}", file=sys.stderr)
        for index in range(1, count + 1):
            media, evidence = output_root, evidence_root
            if separate:
                media = output_root / "tracks" / f"{index:02d}"
                evidence = evidence_root / f"{index:02d}"
            # Admission has not spawned a child. Unlike a global run failure,
            # this refusal does not establish uncertain process supervision.
            _notify(observer, JobEvent(index, "NOT_ATTEMPTED", media, evidence, str(exc)))
        return 2

    succeeded = 0
    failed = 0
    attempted = 0
    stop_error = "queue stopped before dispatch"
    try:
        for index, entry in enumerate(jobs, 1):
            source, preset = entry.source, entry.preset
            # Keep _render_one's four-argument interface and isolate each selection.
            job_args = argparse.Namespace(**vars(args))
            if getattr(args, "gui_growth", None):
                job_args.max_growth_gib = args.gui_growth[index - 1]
            job_args.job_preset = preset
            job_args.waveform_color = entry.color
            job_args.preset_reference = _config_reference(preset) if preset is not None else None
            if getattr(args, "gui_frames", False) and preset in GUI_RIBBONS:
                job_args.performance = str(PERFORMANCE)
            job_args.performance_reference = (
                _config_reference(job_args.performance) if job_args.performance else None
            )
            media, evidence = output_root, evidence_root
            if separate:
                slot = f"{index:02d}"
                media, evidence = tracks / slot, evidence_root / slot
                print(
                    f"Input {index}/{count}: {source}" + (f" [preset: {preset}]" if preset else ""),
                    flush=True,
                )
            attempted = index
            try:
                _notify(observer, JobEvent(index, "RUNNING", media, evidence))
                _render_one(job_args, source, media, evidence)
                _notify(observer, JobEvent(index, "SUCCEEDED", media, evidence))
            except (OSError, ValueError, RuntimeError) as exc:
                failed += 1
                stop_error = str(exc)
                _notify(
                    observer,
                    JobEvent(index, "FAILED", media, evidence, str(exc), _blocks_queue(exc)),
                )
                context = f"{source}: " if count > 1 else ""
                print(f"REFUSED/FAILED: {context}{exc}", file=sys.stderr)
                if _blocks_queue(exc):
                    break
            except BaseException as exc:
                stop_error = f"unexpected queue failure: {exc}"
                _notify(observer, JobEvent(index, "FAILED", media, evidence, stop_error, True))
                raise
            else:
                succeeded += 1
    finally:
        for index in range(attempted + 1, count + 1):
            media, evidence = output_root, evidence_root
            if separate:
                media, evidence = tracks / f"{index:02d}", evidence_root / f"{index:02d}"
            _notify(
                observer,
                JobEvent(index, "NOT_ATTEMPTED", media, evidence, stop_error, True),
            )
    if count > 1:
        print(
            f"Batch: {succeeded} succeeded, {failed} failed, "
            f"{count - succeeded - failed} not attempted"
        )
    if succeeded == count:
        return 0
    return 6 if succeeded else 2


if __name__ == "__main__":
    raise SystemExit(main())
