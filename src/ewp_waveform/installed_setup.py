"""Offline installed-runtime admission; optional explicit setup-only real GUI smoke.

Usage: python -I -B -m ewp_waveform.installed_setup --selection ABS.json
Add --smoke-root ABS_NEW_DIRECTORY only for explicit setup verification. Check
without that option performs no acquisition, repair, output or directory writes.
This module is platform-neutral for a real Linux wheel smoke; its report records
actual OS and does not confer native Windows qualification.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import importlib
import importlib.metadata
import json
import math
import platform
import re
import struct
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path
from typing import Any
from urllib.request import ProxyHandler, Request, build_opener


def _hash(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _command(command: list[str], cwd: Path, *, binary: bool = False) -> Any:
    result = subprocess.run(command, cwd=cwd, capture_output=True, timeout=60, check=False)
    if result.returncode:
        raise ValueError(
            f"Command failed {result.returncode}: {command!r}\n"
            f"{result.stderr.decode(errors='replace')}"
        )
    return result.stdout if binary else result.stdout.decode(errors="replace")


def verify(selection: dict[str, Any]) -> dict[str, Any]:
    from ewp_waveform import runtime
    from ewp_waveform.config.load import list_performance_profiles, list_presets, load_preset

    candidate = Path(selection["candidate"])
    python = Path(selection["python"])
    if (
        runtime.checkout_root() is not None
        or not candidate.is_absolute()
        or not Path(sys.executable).resolve().samefile(python)
    ):
        raise ValueError("Requires the selected non-editable installed private interpreter")
    if not python.resolve().is_relative_to(candidate.resolve()):
        raise ValueError("Interpreter is outside candidate")
    if platform.python_version() != selection["python_version"] or struct.calcsize("P") != 8:
        raise ValueError("Exact private CPython version/x64 identity mismatch")
    if platform.python_implementation() != "CPython" or sys.flags.isolated != 1:
        raise ValueError("Isolated CPython execution required")
    resources = runtime.resource_root()
    if not resources.is_relative_to(candidate.resolve()):
        raise ValueError("Resource origin outside installed candidate")
    required = (
        "presets",
        "performance",
        "schemas",
        "examples/production",
        "examples/config.example.toml",
        "uv.lock",
        "pyproject.toml",
    )
    if any(not (resources / name).exists() for name in required):
        raise ValueError("Missing immutable wheel resource")
    if _hash(resources / "uv.lock") != selection["lock_sha256"]:
        raise ValueError("Installed runtime lock differs from approved manifest")
    package = Path(__file__).resolve().parent
    if any(
        not (package / name).is_file()
        for name in (
            "web/index.html",
            "web/app.js",
            "web/style.css",
            "ffmpeg/portable_ffmpeg_lock.json",
        )
    ):
        raise ValueError("Missing installed web/tool lock resources")
    imports = {}
    for module_name in (
        "numpy",
        "pydantic",
        "pydantic_core",
        "typer",
        "ewp_waveform.gui",
        "ewp_waveform.application.production_render",
    ):
        module = importlib.import_module(module_name)
        if module.__file__ is None:
            raise ValueError(f"Missing module file origin: {module_name}")
        origin = Path(module.__file__).resolve()
        if not origin.is_relative_to(candidate.resolve()):
            raise ValueError(f"Import outside selected runtime: {module_name}: {origin}")
        imports[module_name] = str(origin)

    def normalize(s: str) -> str:
        return re.sub(r"[-_.]+", "-", s).lower()

    expected = {normalize(k): v for k, v in selection["distributions"].items()}
    expected["pip"] = selection["pip_version"]
    installed: dict[str, str] = {}
    for distribution in importlib.metadata.distributions():
        name = normalize(distribution.metadata["Name"])
        if name in installed:
            raise ValueError(f"Duplicate installed distribution: {name}")
        if (
            not Path(str(distribution.locate_file("")))
            .resolve()
            .is_relative_to(candidate.resolve())
        ):
            raise ValueError(f"Distribution outside selected runtime: {name}")
        installed[name] = distribution.version
    if installed != expected:
        raise ValueError(f"Exact installed distribution inventory mismatch: {installed!r}")
    presets = list_presets()
    if not presets or not list_performance_profiles():
        raise ValueError("Empty installed preset/profile inventory")
    for _, path in presets:
        load_preset(str(path))
    tools = {}
    for label in ("ffmpeg", "ffprobe"):
        path = Path(selection[label])
        if not path.is_absolute() or not path.resolve().is_relative_to(candidate.resolve()):
            raise ValueError(f"Tool outside selected candidate: {label}")
        version = _command([str(path), "-version"], candidate)
        if selection["media_build"] not in version.splitlines()[0]:
            raise ValueError(f"Media tool build mismatch: {label}")
        tools[label] = {
            "path": str(path),
            "sha256": _hash(path),
            "version": version,
            "license": _command([str(path), "-L"], candidate),
            "buildconf": _command([str(path), "-buildconf"], candidate),
        }
    encoders = _command([selection["ffmpeg"], "-hide_banner", "-encoders"], candidate)
    if not all(name in encoders for name in ("prores_ks", "ffv1")):
        raise ValueError("Missing required CPU encoders")
    return {
        "ok": True,
        "os": platform.platform(),
        "python": sys.version,
        "interpreter": str(python),
        "imports": imports,
        "distributions": installed,
        "resources": str(resources),
        "tools": tools,
        "native_windows_qualification": "not-run",
        "scope": "offline dependency admission; qualification remains separate",
    }


def smoke(selection: dict[str, Any], work: Path) -> dict[str, Any]:
    """Two real six-frame CPU/LUT jobs through authenticated loopback HTTP, no browser."""
    from ewp_waveform.application import production_render
    from ewp_waveform.application.local_gui import ExecutionOptions, LocalGUIController
    from ewp_waveform.application.results import result_payload_errors
    from ewp_waveform.gui import create_server

    if not work.is_absolute():
        raise ValueError("Smoke root must be absolute and new")
    work.mkdir()  # exclusive: never reuse an old evidence/output directory
    sources = []
    for index, frequency in enumerate((330, 550), 1):
        audio = work / f"synthetic-{index}.wav"
        samples = b"".join(
            struct.pack("<h", round(15000 * math.sin(i * math.tau * frequency / 48000)))
            for i in range(4800)
        )
        with wave.open(str(audio), "wb") as stream:
            stream.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
            stream.writeframes(samples)
        sources.append((audio, _hash(audio), audio.stat().st_mtime_ns))
    controller = LocalGUIController(
        execution_options=ExecutionOptions(
            python=Path(selection["python"]),
            ffmpeg=Path(selection["ffmpeg"]),
            ffprobe=Path(selection["ffprobe"]),
            timeout_seconds=120,
            max_growth_gib=0.25,
        )
    )
    # Never disclose the local token to an environment/system-configured proxy.
    # A dedicated opener also avoids urllib's mutable process-global opener.
    opener = build_opener(ProxyHandler({}))
    server = create_server(controller, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    root = work / "queue"
    base = f"http://127.0.0.1:{server.server_port}"

    def request(path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        req = Request(
            base + path,
            data=json.dumps(payload).encode() if payload else None,
            headers={"X-Waveform-Token": server.token, "Content-Type": "application/json"},
        )
        with opener.open(req, timeout=5) as response:
            value: dict[str, Any] = json.loads(response.read())
            return value

    try:
        catalog = request("/api/presets")
        preset = production_render.PRESET.stem
        if preset not in catalog["presets"]:
            raise ValueError("Installed loopback catalog missing the production preset")
        accepted = request(
            "/api/start",
            {
                "audio": [str(source[0]) for source in sources],
                "output_root": str(root),
            },
        )
        if not accepted["busy"]:
            raise ValueError("Loopback queue not accepted")
        deadline = time.monotonic() + 300
        state = request("/api/state")
        while state["busy"] and time.monotonic() < deadline:
            time.sleep(0.1)
            state = request("/api/state")
        controller.wait(10)
        if state["busy"] or [job["state"] for job in state["jobs"]] != ["SUCCEEDED"] * 2:
            raise ValueError(f"Installed real CPU GUI smoke failed: {state!r}")
        if [job["audio"] for job in state["jobs"]] != [str(source[0]) for source in sources]:
            raise ValueError("Installed CPU smoke lost source order")
        publications = []
        previous_end = 0
        for index, job in enumerate(state["jobs"], 1):
            logs = root / "logs" / f"{index:02d}" / "ordinary-cli"
            command_path, result_path = logs / "command.json", logs / "result.json"
            result = json.loads(result_path.read_text())
            if not result["shutdown_verified"] or command_path.stat().st_mtime_ns < previous_end:
                raise ValueError("Worker sequencing/shutdown verification failed")
            previous_end = result_path.stat().st_mtime_ns
            payload = json.loads(Path(job["result_json"]).read_text())
            lut = payload["performance"]["extras"].get("ribbon_finish_lut", {})
            if (
                result_payload_errors(payload)
                or payload["job"]["status"] != "SUCCEEDED"
                or payload["preset"]["name"] != preset
                or payload["resolved_performance_config"]["jobs"] != 1
                or payload["resolved_performance_config"]["ribbon_finish_lut"] is not True
                or lut.get("qualification", {}).get("passed") is not True
            ):
                raise ValueError("Invalid real installed render result")
            mov = Path(job["mov"])
            streams = json.loads(
                _command(
                    [
                        selection["ffprobe"],
                        "-v",
                        "error",
                        "-show_streams",
                        "-of",
                        "json",
                        str(mov),
                    ],
                    work,
                )
            )["streams"]
            if len(streams) != 1:
                raise ValueError("Unexpected rendered stream count")
            stream = streams[0]
            if (
                stream["codec_name"] != "prores"
                or stream["profile"] != "4444"
                or not stream["pix_fmt"].startswith("yuva")
                or (stream["width"], stream["height"]) != (1400, 280)
                or stream["avg_frame_rate"] != "60/1"
                or int(stream["nb_frames"]) != 6
            ):
                raise ValueError("Real CPU ProRes stream/frame contract failed")
            rgba = _command(
                [
                    selection["ffmpeg"],
                    "-v",
                    "error",
                    "-threads",
                    "1",
                    "-i",
                    str(mov),
                    "-map",
                    "0:v:0",
                    "-f",
                    "rawvideo",
                    "-pix_fmt",
                    "rgba",
                    "-",
                ],
                work,
                binary=True,
            )
            alpha = rgba[3::4]
            if (
                len(rgba) != 6 * 1400 * 280 * 4
                or min(alpha) != 0
                or max(alpha) <= 0
                or not any(0 < a < 255 for a in alpha)
            ):
                raise ValueError("Decoded alpha/frame validation failed")
            publications.append(
                {
                    "mov": str(mov),
                    "sha256": _hash(mov),
                    "result_json": job["result_json"],
                    "probe": stream,
                    "alpha_min": min(alpha),
                    "alpha_max": max(alpha),
                    "decoded_rgba_sha256": hashlib.sha256(rgba).hexdigest(),
                }
            )
        if any(_hash(p) != sha or p.stat().st_mtime_ns != mtime for p, sha, mtime in sources):
            raise ValueError("Synthetic source input changed")
        return {
            "ok": True,
            "actual_os": platform.platform(),
            "loopback_ready": True,
            "sequential_workers": True,
            "input_immutable": True,
            "production_policy": "sequential CPU / ProRes 4444 / ribbon-lut",
            "publications": publications,
            "evidence": str(work),
            "native_windows_qualification": "not-run",
        }
    finally:
        # Never kill a live application worker to disguise a verification failure.
        controller.wait()
        server.shutdown()
        server.server_close()
        thread.join()


def report(selection_path: Path, smoke_root: Path | None = None) -> dict[str, Any]:
    """Keep verifier stdout exclusively machine-readable, including worker output.

    The redirect encloses smoke's complete worker/server shutdown and joins, so
    no progress-printing worker can outlive it and contaminate the JSON report.
    Errors propagate after restoring stdout; main emits one failure document.
    """
    with contextlib.redirect_stdout(sys.stderr):
        selection = json.loads(selection_path.read_text(encoding="utf-8-sig"))
        payload = verify(selection)
        if smoke_root is not None:
            payload["smoke"] = smoke(selection, smoke_root)
        return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selection", required=True, type=Path)
    parser.add_argument("--smoke-root", type=Path)
    args = parser.parse_args(argv)
    try:
        payload = report(args.selection, args.smoke_root)
        print(json.dumps(payload, indent=2))
        return 0
    except (OSError, ValueError, KeyError, ImportError, subprocess.SubprocessError) as exc:
        print(json.dumps({"ok": False, "error": str(exc), "actual_os": platform.platform()}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
