"""Exercise a non-editable wheel with this stdlib-only driver copied outside the checkout.

Run with the fresh environment's Python, an unrelated cwd, an empty PATH, and
explicit media tools. The caller can hide the checkout and disable networking
with an OS sandbox. This is a build-time acceptance probe, not setup or runtime.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import math
import os
import subprocess
import sys
import threading
import time
import wave
from array import array
from pathlib import Path
from typing import Any
from urllib.request import ProxyHandler, Request, build_opener


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(argv: list[str], log: Path) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(argv, capture_output=True, text=True, timeout=180, check=False)
    log.write_text(json.dumps({
        "argv": argv, "returncode": result.returncode,
        "stdout": result.stdout, "stderr": result.stderr,
    }, indent=2), encoding="utf-8")
    assert result.returncode == 0, result.stdout + result.stderr
    return result


def write_audio(path: Path, frequency: int) -> None:
    samples = array("h", (
        round(15000 * math.sin(i * math.tau * frequency / 48000)) for i in range(4800)
    ))
    if sys.byteorder != "little":
        samples.byteswap()
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
        stream.writeframes(samples.tobytes())


def verify_mov(path: Path, ffmpeg: str, ffprobe: str) -> dict[str, Any]:
    probe = subprocess.run([
        ffprobe, "-v", "error", "-show_streams", "-of", "json", str(path),
    ], capture_output=True, text=True, timeout=30, check=True)
    streams = json.loads(probe.stdout)["streams"]
    assert len(streams) == 1
    stream = streams[0]
    assert stream["codec_name"] == "prores" and stream["profile"] == "4444"
    assert stream["pix_fmt"].startswith("yuva")
    assert (stream["width"], stream["height"]) == (1400, 280)
    assert stream["avg_frame_rate"] == "60/1" and int(stream["nb_frames"]) == 6
    decoded = subprocess.run([
        ffmpeg, "-v", "error", "-threads", "1", "-i", str(path),
        "-map", "0:v:0", "-f", "rawvideo", "-pix_fmt", "rgba", "-",
    ], capture_output=True, timeout=30, check=True).stdout
    assert len(decoded) == 6 * 1400 * 280 * 4
    alpha = decoded[3::4]
    assert min(alpha) == 0 and max(alpha) > 0 and any(0 < a < 255 for a in alpha)
    return {"path": str(path), "sha256": digest(path), "frames": 6,
            "transparent_and_partial_alpha": True, "stream": stream}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-root", required=True, type=Path)
    parser.add_argument("--media-root", required=True, type=Path)
    parser.add_argument("--ffmpeg", required=True)
    parser.add_argument("--ffprobe", required=True)
    parser.add_argument("--forbidden-checkout", required=True, type=Path)
    args = parser.parse_args()
    evidence, media = args.evidence_root, args.media_root
    evidence.mkdir(parents=True, exist_ok=False)
    media.mkdir(parents=True, exist_ok=False)
    import ewp_waveform
    from ewp_waveform.application import production_render as production
    from ewp_waveform.application.local_gui import ExecutionOptions, LocalGUIController
    from ewp_waveform.application.results import result_payload_errors
    from ewp_waveform.config.load import list_presets, load_performance, load_preset
    from ewp_waveform.gui import create_server
    from ewp_waveform.paths import builtin_performance_dir

    package = Path(ewp_waveform.__file__).resolve().parent
    assert not package.is_relative_to(args.forbidden_checkout)
    assert not any(args.forbidden_checkout.as_posix() in p for p in sys.path)
    assert "site-packages" in str(package)
    installed = {d.metadata["Name"].lower(): d.version for d in importlib.metadata.distributions()}
    assert not {"pytest", "ruff", "mypy", "hatchling", "uv", "pip"}.intersection(installed)
    for _name, path in list_presets():
        assert path.is_relative_to(package), path
        load_preset(str(path))
    profiles = list(builtin_performance_dir().glob("*.toml"))
    assert profiles
    for profile in profiles:
        assert profile.is_relative_to(package)
        load_performance(str(profile))
    assert production.CONFIG.is_relative_to(package)
    assert production.CONFIG.is_file()
    schemas = list(package.rglob("*.schema.json"))
    assert schemas
    for schema in schemas:
        assert isinstance(json.loads(schema.read_text(encoding="utf-8")), dict)
    startup = [sys.executable, "-m", "ewp_waveform"]
    run([*startup, "--help"], evidence / "cli-help.json")
    console = Path(sys.executable).with_name("waveform.exe" if os.name == "nt" else "waveform")
    run([str(console), "--help"], evidence / "console-help.json")
    run([*startup, "version"], evidence / "cli-version.json")
    run([sys.executable, "-m", "ewp_waveform.gui", "--help"], evidence / "gui-help.json")
    first, second = media / " first synthetic żółć.wav", media / "second synthetic.wav"
    write_audio(first, 330)
    write_audio(second, 550)
    inputs = {str(p): (digest(p), p.stat().st_mtime_ns) for p in (first, second)}
    run([
        sys.executable, "-m", "ewp_waveform.application.production_render",
        "--audio", str(first), "--python", sys.executable,
        "--ffmpeg", args.ffmpeg, "--ffprobe", args.ffprobe,
        "--output-root", str(media / "saved-cpu-lut"),
        "--evidence-root", str(evidence / "saved-cpu-lut"),
        "--max-growth-gib", "0.125", "--timeout-seconds", "90",
    ], evidence / "saved-launch.json")
    saved = json.loads((evidence / "saved-cpu-lut/publication.json").read_text())
    saved_result = json.loads(Path(saved["result_json"]).read_text())
    assert not result_payload_errors(saved_result)
    assert saved["lut_qualified"] and saved["encode_workers"] == 1
    assert saved_result["resolved_performance_config"]["ribbon_finish_lut"]
    movs = [verify_mov(Path(saved["output"]["path"]), args.ffmpeg, args.ffprobe)]
    data_root = media / "WaveformData żółć"
    for folder in ("output", "presets", "profiles", "settings", "work", "logs"):
        (data_root / folder).mkdir(parents=True, exist_ok=False)
    controller = LocalGUIController(execution_options=ExecutionOptions(
        python=Path(sys.executable), ffmpeg=Path(args.ffmpeg), ffprobe=Path(args.ffprobe),
        timeout_seconds=90, max_growth_gib=0.125,
    ), data_root=data_root)
    server = create_server(controller, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    loopback = build_opener(ProxyHandler({}))

    def request(path: str, payload: dict[str, Any] | None = None) -> Any:
        req = Request(base + path, headers={
            "X-Waveform-Token": server.token, "Content-Type": "application/json",
        }, data=None if payload is None else json.dumps(payload).encode())
        with loopback.open(req, timeout=5) as response:
            data = response.read()
            return json.loads(data) if path.startswith("/api/") else data

    snapshots = []
    try:
        assets = {path: hashlib.sha256(request(path)).hexdigest()
                  for path in ("/", "/app.js", "/style.css")}
        assert request("/api/state")["busy"] is False
        catalog = request("/api/presets")["presets"]
        assert {"iuris-ribbon-refined", "iuris-moving-mouth"} <= set(catalog)
        suggestion = request("/api/output-suggestion")
        default = Path(suggestion["output_root"])
        assert default.parent == data_root / "output" and not default.exists()
        custom = media / "Custom destination Łódź"
        earlier_files: dict[str, str] = {}
        for label, destination in (("default", default), ("custom", custom)):
            request("/api/start", {
                "jobs": [{"audio": str(first), "preset": "iuris-ribbon-refined"},
                         {"audio": str(second), "preset": "iuris-moving-mouth"}],
                "output_root": str(destination),
            })
            deadline = time.monotonic() + 180
            while time.monotonic() < deadline:
                state = request("/api/state")
                snapshots.append(state)
                if not state["busy"]:
                    break
                time.sleep(0.05)
            else:
                raise AssertionError("GUI queue timeout")
            assert state["output_root"] == str(destination)
            assert [j["state"] for j in state["jobs"]] == ["SUCCEEDED", "SUCCEEDED"], state
            previous_end = 0
            for index, job in enumerate(state["jobs"], 1):
                logs = destination / "logs" / f"{index:02d}"
                child = json.loads((logs / "ordinary-cli/result.json").read_text())
                assert child["shutdown_verified"]
                assert (logs / "ordinary-cli/command.json").stat().st_mtime_ns >= previous_end
                previous_end = (logs / "ordinary-cli/result.json").stat().st_mtime_ns
                result = json.loads(Path(job["result_json"]).read_text())
                assert not result_payload_errors(result)
                assert not result["resolved_performance_config"]["ribbon_finish_lut"]
                assert result["resolved_performance_config"]["jobs"] == 1
                movs.append(verify_mov(Path(job["mov"]), args.ffmpeg, args.ffprobe))
            assert earlier_files == {p: digest(Path(p)) for p in earlier_files}
            earlier_files.update({
                str(p): digest(p) for p in destination.rglob("*") if p.is_file()
            })
            (evidence / f"gui-state-{label}.json").write_text(json.dumps(state, indent=2))
        next_suggestion = Path(request("/api/output-suggestion")["output_root"])
        assert next_suggestion != default and not next_suggestion.exists()
    finally:
        controller.wait(180)
        server.shutdown()
        server.server_close()
        thread.join(5)
    assert inputs == {str(p): (digest(p), p.stat().st_mtime_ns) for p in (first, second)}
    report = {
        "status": "PASSED", "python": sys.executable, "package": str(package),
        "cwd": str(Path.cwd()), "path": os.environ.get("PATH"), "sys_path": sys.path,
        "distributions": installed, "presets": len(list_presets()), "profiles": len(profiles),
        "schemas": len(schemas), "assets": assets, "publications": movs,
        "inputs_unchanged": True, "sequential_gui_children": True,
        "default_gui_output": str(default), "custom_gui_output": str(custom),
        "previous_outputs_unchanged": True, "next_suggestion_is_fresh": True,
        "state_snapshots": len(snapshots), "production_reserve_gib": 10,
    }
    (evidence / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
