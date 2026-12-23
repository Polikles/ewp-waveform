"""Thread-safe local UI application API; rendering remains the production queue.

The worker is deliberately non-daemon: closing a browser does not cancel a render.
There is no cancellation or force-shutdown API.
"""

from __future__ import annotations

import json
import os
import re
import stat
import sys
import threading
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

from ewp_waveform.application import production_render as production
from ewp_waveform.application.portable_experiments_state import outside_git
from ewp_waveform.config.filenames import (
    collision_key,
    no_link_components,
    suggested_name,
    validate_windows_path,
)
from ewp_waveform.config.load import list_presets, load_preset


class BusyError(RuntimeError):
    """The active queue or a supervision fence refuses a new request."""


@dataclass(frozen=True)
class ExecutionOptions:
    """Trusted embedding/test options, never accepted from an HTTP request."""

    python: Path = Path(sys.executable)
    timeout_seconds: float = 86400.0
    max_growth_gib: float = 8.0
    ffmpeg: Path | None = None
    ffprobe: Path | None = None

    def argv(self) -> list[str]:
        result = [
            "--python", str(self.python),
            "--timeout-seconds", str(self.timeout_seconds),
            "--max-growth-gib", str(self.max_growth_gib),
        ]
        for name in ("ffmpeg", "ffprobe"):
            value = getattr(self, name)
            if value is not None:
                result.extend((f"--{name}", str(value)))
        # Do not override production's 10 GiB reserve or ordinary --job policy.
        return result


@dataclass
class GUIJob:
    audio: str
    preset: str
    color: str | None = None
    state: str = "QUEUED"
    error: str = ""
    mov: str = ""
    result_json: str = ""
    log_path: str = ""


def _absolute(value: object, label: str) -> Path:
    if not isinstance(value, str) or not value or "\x00" in value:
        raise ValueError(f"{label} must be an absolute path")
    path = Path(value)
    if not path.is_absolute():
        raise ValueError(f"{label} must be an absolute path")
    if ".." in path.parts or str(path) != value:
        raise ValueError(f"{label} must be an exact path without traversal or normalization")
    if os.name == "nt":
        validate_windows_path(value)
    return path


def _no_symlink_components(path: Path) -> None:
    no_link_components(path)


def browse(path: str | None = None) -> dict[str, Any]:
    """List directories and supported source files, without following symlinks."""
    selected = _absolute(path if path else str(Path.home()), "path")
    _no_symlink_components(selected)
    selected = selected.resolve(strict=True)
    if not selected.is_dir():
        raise ValueError("path must be a directory")
    entries: list[dict[str, Any]] = []
    for child in selected.iterdir():
        if child.is_symlink():
            continue
        directory = child.is_dir()
        if directory or (child.suffix.lower() in {".wav", ".mp3"} and child.is_file()):
            entries.append({"name": child.name, "path": str(child), "directory": directory})
    entries.sort(key=lambda item: (not item["directory"], item["name"].casefold(), item["name"]))
    return {"path": str(selected), "parent": str(selected.parent), "entries": entries}


class LocalGUIController:
    """Own exactly one sequential queue and immutable, lock-protected snapshots."""

    def __init__(
        self, *, options: list[str] | None = None,
        execution_options: ExecutionOptions | None = None,
        data_root: Path | str | None = None,
    ) -> None:
        if options is not None and execution_options is not None:
            raise ValueError("supply options or execution_options, not both")
        allowed = {"--python", "--timeout-seconds", "--max-growth-gib", "--ffmpeg", "--ffprobe"}
        if options is not None:
            if len(options) % 2 or any(flag not in allowed for flag in options[::2]):
                raise ValueError("unsupported trusted execution option")
            if len(set(options[::2])) != len(options[::2]):
                raise ValueError("duplicate trusted execution option")
        self._options = execution_options or ExecutionOptions()
        self._extra_options = list(options or [])
        self._lock = threading.RLock()
        self._busy = False
        self._closing = False
        self._fenced = False
        self._error = ""
        self._jobs: list[GUIJob] = []
        self._output_root = ""
        self._worker: threading.Thread | None = None
        self._finished = threading.Event()
        self._finished.set()
        self._presets = {
            name: path.resolve()
            for name, path in list_presets()
            if not path.is_symlink() and path.is_file()
        }
        self._default_output_parent: Path | None = None
        if data_root is not None:
            data_root = _absolute(str(data_root), "data_root")
            parent = data_root / "output"
            _no_symlink_components(parent)
            if not parent.is_dir():
                raise ValueError("--data-root requires an existing data_root/output directory")
            outside_git([parent])
            self._default_output_parent = parent

    def output_suggestion(self, first: str = "iuris-ribbon-refined",
                          second: str = "iuris-moving-mouth", *,
                          same_style: bool = False, queue: bool = False) -> dict[str, str]:
        """Offer a fresh uncreated child, with no writes or fallback destination."""
        if not same_style and (first not in self._presets or second not in self._presets):
            raise ValueError("select built-in presets for the output suggestion")
        parent = self._default_output_parent
        if parent is None:
            return {"output_parent": "", "output_root": ""}
        _no_symlink_components(parent)
        if not parent.is_dir():
            raise ValueError("configured data output parent is unavailable; no fallback selected")
        existing = {collision_key(p.name) for p in parent.iterdir()}
        style = production.PRESET.stem if same_style else f"{first} + {second}"
        if queue:
            style = "Waveform"
        for _ in range(32):
            # The random queue ID is storage metadata, never a render signature.
            label = f"{style} -- {uuid4().hex[:12]}"
            name = suggested_name(parent, label, max_units=112)
            root = parent / name
            if collision_key(name) not in existing and not root.exists():
                return {"output_parent": str(parent), "output_root": str(root)}
        raise FileExistsError("could not suggest a fresh output child; try again")

    def presets(self) -> list[str]:
        return sorted(self._presets)

    def catalog(self) -> dict[str, Any]:
        return {
            "presets": self.presets(),
            "baseline": production.PRESET.stem,
            "colors": {
                name: load_preset(str(path)).waveform.color for name, path in self._presets.items()
            },
            "native_picker": os.name == "nt",
        }

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "busy": self._busy,
                "jobs": [asdict(job) for job in self._jobs],
                "error": self._error,
                "output_root": self._output_root,
            }

    def start(self, payload: object) -> dict[str, Any]:
        with self._lock:
            if self._closing:
                raise BusyError("server is closing; no new queues accepted")
            if self._busy or self._fenced:
                raise BusyError(self._error or "a queue is already running")
            if not isinstance(payload, dict):
                raise ValueError("expected jobs or audio, and output_root")
            fields = set(payload)
            same_style = fields == {"audio", "output_root"}
            # Missing/unreadable/invalid audio is entry-local in production.
            if same_style:
                sources = payload["audio"]
                if not isinstance(sources, list) or not sources:
                    raise ValueError("select at least one audio path")
                jobs = [
                    GUIJob(str(_absolute(source, "audio")), production.PRESET.stem)
                    for source in sources
                ]
            elif fields == {"jobs", "output_root"}:
                entries = payload["jobs"]
                if not isinstance(entries, list) or not entries:
                    raise ValueError("select at least one job")
                jobs = []
                for entry in entries:
                    if not isinstance(entry, dict) or set(entry) - {"color"} != {"audio", "preset"}:
                        raise ValueError("each job requires audio, preset and optional color")
                    source = _absolute(entry["audio"], "audio")
                    preset = entry["preset"]
                    if not isinstance(preset, str) or preset not in self._presets:
                        raise ValueError("select a built-in preset name")
                    color = None
                    if "color" in entry:
                        value = entry["color"]
                        if not isinstance(value, str) or not re.fullmatch(
                            r"#[a-fA-F0-9]{6}", value
                        ):
                            raise ValueError("color must be #RRGGBB")
                        color = value.upper()
                    jobs.append(GUIJob(str(source), preset, color))
            else:
                raise ValueError("expected jobs or audio, and output_root only")
            root = _absolute(payload["output_root"], "output_root")
            if root.exists() or root.is_symlink():
                raise FileExistsError("output_root already exists; select a NEW path")
            _no_symlink_components(root)
            if str(root.resolve()) != str(root):
                raise ValueError("output_root must not require filesystem path normalization")
            outside_git([root])
            for job in jobs:
                outside_git([root], Path(job.audio))
            self._jobs = jobs
            self._output_root = str(root)
            self._error = ""
            self._busy = True
            self._finished = threading.Event()
            accepted = self.snapshot()
            worker = threading.Thread(target=self._run, name="waveform-local-queue", daemon=False)
            self._worker = worker
            try:
                worker.start()
            except BaseException:
                self._busy = False
                self._finished.set()
                self._error = "could not start queue worker"
                for job in self._jobs:
                    job.state = "NOT_ATTEMPTED"
                    job.error = self._error
                raise
            return accepted

    def wait(self, timeout: float | None = None) -> None:
        """Join without cancelling; primarily for embedding/tests."""
        with self._lock:
            worker = self._worker
            finished = self._finished
        # Waiting on an Event is safe to interrupt. Interrupting Thread.join
        # during an active render can corrupt Python's thread-liveness bookkeeping.
        if finished.wait(timeout) and worker is not None:
            worker.join()

    def close_admission(self) -> None:
        """Refuse new work without interrupting an already admitted queue."""
        with self._lock:
            self._closing = True

    def _failure_details(self, event: production.JobEvent, evidence: Path) -> tuple[str, str]:
        """Present a short remedy, not child stderr or a traceback, in snapshots."""
        if event.state == "NOT_ATTEMPTED":
            message = "Not attempted; resolve the queue failure before starting another queue."
        elif event.queue_blocked:
            message = "Render stopped; inspect diagnostics before restarting the server."
        elif event.error.startswith("input unavailable:"):
            message = "input unavailable; check that the selected audio exists and is readable."
        else:
            message = (
                "Render failed; check the selected audio and preset, then inspect diagnostics."
            )

        # Production retains failure.json (including the child diagnostic tail)
        # and complete command stdout.txt/stderr.txt. Never parse an arbitrary
        # 'see PATH' in exception prose or rewrite/truncate those retained files.
        _no_symlink_components(evidence)
        try:
            mode = evidence.stat().st_mode
        except FileNotFoundError:
            # Missing input and admission refusals can precede log creation.
            return f"{message} No local diagnostics were created.", ""
        if not stat.S_ISDIR(mode):
            raise ValueError("production diagnostics path is not a directory")
        diagnostic = evidence / "failure.json"
        _no_symlink_components(diagnostic)
        try:
            mode = diagnostic.stat().st_mode
        except FileNotFoundError:
            # A global failure may retain child logs without a failure receipt.
            # Its queue_blocked flag remains authoritative; this is no recovery.
            diagnostic = evidence
        else:
            if not stat.S_ISREG(mode):
                raise ValueError("production failure diagnostic is not a regular file")
            # Do not advertise an unreadable file or swallow evidence I/O errors:
            # observer failures must retain production's global dispatch fence.
            with diagnostic.open("rb") as stream:
                stream.read(1)
        return f"{message} Diagnostics: {diagnostic}", str(diagnostic)

    def _observe(self, event: production.JobEvent) -> None:
        with self._lock:
            job = self._jobs[event.index - 1]
            evidence = Path(self._output_root) / "logs"
            if len(self._jobs) > 1:
                evidence /= f"{event.index:02d}"
            if event.evidence != evidence:
                raise ValueError("production diagnostics outside owned log directory")
            error, log_path = self._failure_details(event, evidence) if event.error else ("", "")
            if event.state == "SUCCEEDED":
                # _render_one has returned, including immutable-source checks,
                # publication readback and final storage checks. Never expose a
                # provisional publication.json left behind by a later failure.
                publication = evidence / "publication.json"
                _no_symlink_components(publication)
                summary = json.loads(publication.read_text("utf-8"))
                if (
                    summary.get("status") != "SUCCEEDED"
                    or summary.get("source_unchanged") is not True
                ):
                    raise ValueError("production publication did not pass final checks")
                output = (event.media / "output").resolve()
                mov = Path(summary["output"]["path"])
                result = Path(summary["result_json"])
                for artifact in (mov, result):
                    if not artifact.is_absolute() or not artifact.resolve().is_relative_to(output):
                        raise ValueError("publication path outside owned output")
                    if not artifact.is_file() or artifact.is_symlink():
                        raise ValueError("published artifact unavailable")
                job.mov, job.result_json = str(mov), str(result)
                log_path = str(evidence)
            job.state = event.state
            job.error = error
            job.log_path = log_path
            if event.queue_blocked:
                self._fenced = True
                if not self._error:
                    self._error = (
                        error or "queue supervision failed; restart server after inspection"
                    )

    def _run(self) -> None:
        try:
            with self._lock:
                entries = [
                    production.RenderEntry(
                        Path(job.audio),
                        None if job.preset == production.PRESET.stem
                        else str(self._presets[job.preset]),
                        job.color,
                    )
                    for job in self._jobs
                ]
                argv = ["--output-root", self._output_root]
                argv.extend(self._options.argv())
                argv.extend(self._extra_options)
            args = production.parser(embedded=True).parse_args(argv)
            code = production.run_queue(args, entries, observer=self._observe)
            with self._lock:
                if code not in (0, 2, 6):
                    raise RuntimeError(f"unexpected production exit code: {code}")
                if any(job.state in {"QUEUED", "RUNNING"} for job in self._jobs):
                    # No trustworthy terminal observation: do not infer safety.
                    raise RuntimeError(
                        f"production returned {code} without complete queue observations"
                    )
                if code and not self._error:
                    self._error = "one or more jobs failed; inspect each job's error and logs"
        except BaseException as exc:
            with self._lock:
                self._fenced = True
                self._error = self._error or (
                    f"queue supervision failed; inspect logs before restarting: {exc}"
                )
        finally:
            with self._lock:
                for job in self._jobs:
                    if job.state in {"QUEUED", "RUNNING"}:
                        job.state = "FAILED" if job.state == "RUNNING" else "NOT_ATTEMPTED"
                        job.error = self._error or "queue ended without terminal observation"
                        job.mov = job.result_json = ""
                self._busy = False
                self._finished.set()


# Short alias for embedders; the descriptive name is preferred in documentation.
Controller = LocalGUIController
GuiController = LocalGUIController
