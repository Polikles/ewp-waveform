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
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

from ewp_waveform.application import production_render as production
from ewp_waveform.application.frame_progress import read_percent
from ewp_waveform.application.gui_storage import StoragePlan, plan_batch
from ewp_waveform.application.gui_workspace import (
    Editor,
    GUIJob,
    PastBatch,
    Selection,
    Workspace,
    acquire_queue_lock,
)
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


def match_drop(payload: object) -> list[str]:
    """Resolve only exact file metadata under one explicitly selected directory."""
    if not isinstance(payload, dict) or set(payload) != {"directory", "files"}:
        raise ValueError("expected directory and file metadata")
    root = _absolute(payload["directory"], "directory")
    _no_symlink_components(root)
    if not root.is_dir() or not isinstance(payload["files"], list) or not payload["files"]:
        raise ValueError("expected one directory and audio files")
    paths = []
    for item in payload["files"]:
        if not isinstance(item, dict) or set(item) != {"name", "size", "modified"}:
            raise ValueError("expected name, size and modified")
        name = item["name"]
        if (not isinstance(name, str) or Path(name).name != name or "/" in name
                or "\\" in name or not name.lower().endswith((".wav", ".mp3"))):
            raise ValueError("expected a local WAV or MP3 filename")
        path = _absolute(str(root / name), "audio")
        _no_symlink_components(path)
        info = path.stat()
        if (not stat.S_ISREG(info.st_mode) or info.st_size != item["size"]
                or info.st_mtime_ns // 1_000_000 != item["modified"]):
            raise ValueError("file metadata mismatch")
        paths.append(str(path))
    return paths


class LocalGUIController:
    """Own exactly one sequential queue and immutable, lock-protected snapshots."""

    def __init__(
        self, *, options: list[str] | None = None,
        execution_options: ExecutionOptions | None = None,
        data_root: Path | str | None = None,
        state_dir: Path | None = None,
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
            state_dir = data_root / "state"
        self._styles = {name: load_preset(str(path)) for name, path in self._presets.items()}
        self._colors = {name: preset.waveform.color for name, preset in self._styles.items()}
        # A host changing its working directory must not redirect later writes
        # away from the locked directory. Keep symlinks visible for validation.
        self._checkpoint = state_dir.absolute() / "Waveform queue.json" if state_dir else None
        self._ownership = acquire_queue_lock(self._checkpoint) if self._checkpoint else None
        try:
            self._saved = Workspace.load(self._checkpoint)
        except BaseException:
            self.close_admission()
            raise
        self._jobs = self._saved.jobs
        self._error = self._saved.error
        self._output_root = self._saved.output_root
        self._plan: StoragePlan | None = None

    def _plan_editor(self) -> StoragePlan:
        editor = self._saved.editor
        root = _absolute(editor.output, "output_root")
        if root.exists():
            raise FileExistsError("output_root already exists; select a NEW path")
        rows: dict[tuple[Path, str, str], Selection] = {}
        for row in editor.queued:
            color = (row.color or self._colors[row.preset]).upper()
            rows[(Path(row.audio), row.preset, color)] = row
        return plan_batch(root, list(rows.values()), self._styles, editor.reserve,
                          preview=editor.preview)

    def storage(self, revision: object) -> dict[str, Any]:
        with self._lock:
            self._check_revision(revision)
            plan = self._plan_editor()
            return {
                "free": plan.free, "output": plan.output, "scratch": plan.scratch,
                "required": plan.required, "unknown": plan.unknown, "reserve": plan.reserve,
            }

    def _record(self) -> None:
        self._saved.jobs = self._jobs
        self._saved.output_root = self._output_root
        self._saved.error = self._error
        self._saved.write(self._checkpoint)

    def workspace(self) -> dict[str, Any]:
        with self._lock:
            return {
                "revision": self._saved.revision,
                "editor": self._saved.editor.model_dump(exclude_none=True),
                "persistent": self._checkpoint is not None,
            }

    def history(self) -> list[dict[str, Any]]:
        with self._lock:
            return [batch.model_dump() for batch in self._saved.history]

    def _check_revision(self, revision: object) -> None:
        if type(revision) is not int or revision != self._saved.revision:
            raise BusyError("Queue changed in another tab. Reload before editing.")

    def save_editor(self, payload: object) -> dict[str, Any]:
        with self._lock:
            if self._busy or self._closing:
                raise BusyError("Cannot edit during a render or shutdown")
            if not isinstance(payload, dict) or set(payload) != {"revision", "editor"}:
                raise ValueError("expected revision and editor")
            self._check_revision(payload["revision"])
            editor = Editor.model_validate(payload["editor"])
            choices = [editor.defaults, *editor.profiles.values()]
            for plan in [editor, *editor.plans.values()]:
                choices.append(plan.defaults)
                for entry in [*plan.draft, *plan.queued]:
                    _absolute(entry.audio, "audio")
                    choices.append(entry)
            for choice in choices:
                if choice is not None and choice.preset not in self._presets:
                    raise ValueError("select a built-in preset name")
            updated = self._saved.model_copy(update={
                "revision": self._saved.revision + 1, "editor": editor,
            })
            updated.write(self._checkpoint)
            self._saved = updated
            return self.workspace()

    def clear_results(self, payload: object) -> dict[str, Any]:
        """Forget a batch by display index, or the whole list. Never touch media."""
        with self._lock:
            if self._busy or self._closing or self._fenced:
                raise BusyError("Cannot clear results during rendering, shutdown or recovery")
            if not isinstance(payload, dict) or set(payload) != {"revision", "index"}:
                raise ValueError("expected revision and index")
            self._check_revision(payload["revision"])
            index = payload["index"]
            batches = list(self._saved.history)
            if self._jobs:
                batches.insert(0, PastBatch(
                    output_root=self._output_root, jobs=self._jobs,
                    duplicates=self._saved.duplicates, error=self._error,
                ))
            if index is None:
                batches.clear()
            elif type(index) is int and 0 <= index < len(batches):
                batches.pop(index)
            else:
                raise ValueError("unknown batch")
            updated = Workspace(revision=self._saved.revision + 1, editor=self._saved.editor)
            if batches:
                current, *updated.history = batches
                updated.jobs, updated.duplicates = current.jobs, current.duplicates
                updated.output_root, updated.error = current.output_root, current.error
            updated.write(self._checkpoint)
            self._saved = updated
            self._jobs = updated.jobs
            self._output_root, self._error = updated.output_root, updated.error
            return {
                "revision": updated.revision, "state": self.snapshot(), "history": self.history(),
            }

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
            "colors": dict(self._colors),
            "native_picker": os.name == "nt",
        }

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            jobs = [job.model_dump() for job in self._jobs]
            for index, row in enumerate(jobs, 1):
                if row["state"] == "RUNNING":
                    media = Path(self._output_root)
                    if len(jobs) > 1 or self._plan is not None:
                        media = media / "tracks" / f"{index:02d}"
                    row["percent"] = read_percent(media)
            return {
                "busy": self._busy,
                "jobs": jobs,
                **({"duplicates": self._saved.duplicates.copy()} if self._saved.duplicates else {}),
                "error": self._error,
                "output_root": self._output_root,
            }

    def published_mov(self, index: object, output_root: object) -> Path:
        """Only reveal a verified job in the selected queue, never a supplied path."""
        with self._lock:
            batches: list[Workspace | PastBatch] = [self._saved, *self._saved.history]
            batch = next((b for b in batches if b.output_root == output_root), None)
            if batch is None or type(index) is not int or not 0 <= index < len(batch.jobs):
                raise ValueError("invalid result index")
            job = batch.jobs[index]
            if job.state != "SUCCEEDED":
                raise ValueError("result unavailable")
            owned = _absolute(output_root, "output_root")
            legacy = owned / "tracks" / f"{index + 1:02d}" if len(batch.jobs) > 1 else owned
            mov = _absolute(job.mov, "mov")
            if mov.suffix.lower() != ".mov" or not (
                mov.parent == owned / "output" or mov.is_relative_to(legacy / "output")
            ):
                raise ValueError("unexpected publication path")
            _no_symlink_components(mov)
            if not mov.is_file():
                raise ValueError("MOV no longer available")
            return mov

    def start(self, payload: object) -> dict[str, Any]:
        with self._lock:
            if self._closing:
                raise BusyError("server is closing; no new queues accepted")
            if self._busy or self._fenced:
                raise BusyError(self._error or "a queue is already running")
            if not isinstance(payload, dict):
                raise ValueError("expected jobs or audio, and output_root")
            fields = set(payload)
            if "revision" in fields:
                self._check_revision(payload["revision"])
                fields.remove("revision")
                if (payload.get("jobs") != [
                    row.model_dump(exclude_none=True) for row in self._saved.editor.queued
                ] or payload.get("output_root") != self._saved.editor.output):
                    raise BusyError("Save the current queue before starting")
            same_style = fields == {"audio", "output_root"}
            # Missing/unreadable/invalid audio is entry-local in production.
            if same_style:
                sources = payload["audio"]
                if not isinstance(sources, list) or not sources:
                    raise ValueError("select at least one audio path")
                jobs = [
                    GUIJob(audio=str(_absolute(source, "audio")), preset=production.PRESET.stem)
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
                    jobs.append(GUIJob(audio=str(source), preset=preset, color=color))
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
            unique: dict[tuple[Path, str, str], GUIJob] = {}
            duplicates: list[int] = []
            for index, job in enumerate(jobs, 1):
                effective = (job.color or self._colors[job.preset]).upper()
                key = (Path(job.audio), job.preset, effective)
                if key in unique:
                    duplicates.append(index)
                else:
                    unique[key] = job
            editor = self._saved.editor
            plan = None
            if "revision" in payload:
                plan = self._plan_editor()
                if plan.free < plan.required:
                    raise ValueError(
                        f"Insufficient space: {plan.required * 1024**3 / 1e9:.1f} GB needed "
                        f"including reserve, {plan.free * 1024**3 / 1e9:.1f} GB free"
                    )
                editor = editor.model_copy(update={"queued": [], "output": ""})
            history = self._saved.history.copy()
            if self._jobs:
                history.insert(0, PastBatch(
                    output_root=self._output_root, jobs=self._jobs,
                    duplicates=self._saved.duplicates, error=self._error,
                ))
            checkpoint = Workspace(
                revision=self._saved.revision + 1, editor=editor, jobs=list(unique.values()),
                output_root=str(root), duplicates=duplicates, history=history,
            )
            checkpoint.write(self._checkpoint)
            self._saved = checkpoint
            self._plan = plan
            self._jobs = checkpoint.jobs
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
                self._record()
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
        """Permanently stop writes, retaining ownership until active work drains."""
        with self._lock:
            self._closing = True
            if not self._busy and self._ownership is not None:
                self._ownership.close()
                self._ownership = None

    def _failure_details(self, event: production.JobEvent, evidence: Path) -> tuple[str, str]:
        """Present a short remedy, not child stderr or a traceback, in snapshots."""
        if event.state == "NOT_ATTEMPTED":
            message = "Not attempted; resolve the queue failure before starting another queue."
        elif event.error.startswith(("unverified preview", "preview ", "MP4 ")):
            message = "MP4 preview failed. Inspect diagnostics before restarting the server."
        elif event.error.startswith("batch publication failed"):
            message = "Could not publish batch files. Check the output folder and diagnostics."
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
            if len(self._jobs) > 1 or self._plan is not None:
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
                base = Path(self._output_root) if self._plan is not None else event.media
                output = (base / "output").resolve()
                mov = Path(summary["output"]["path"])
                result = Path(summary["result_json"])
                for artifact in (mov, result):
                    if not artifact.is_absolute() or not artifact.resolve().is_relative_to(output):
                        raise ValueError("publication path outside owned output")
                    if not artifact.is_file() or artifact.is_symlink():
                        raise ValueError("published artifact unavailable")
                job.mov, job.result_json = str(mov), str(result)
                if "preview" in summary:
                    preview = Path(summary["preview"]["path"])
                    expected = mov.with_suffix(".mp4")
                    _no_symlink_components(preview)
                    if preview != expected or not preview.is_file():
                        raise ValueError("unexpected viewing copy")
                    job.preview = str(preview)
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
            self._record()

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
            args.gui_frames = True
            if self._plan is not None:
                args.gui_flat = True
                args.gui_preview = self._saved.editor.preview
                args.gui_idle_percent = self._saved.editor.idle_percent
                args.reserve_gib = self._plan.reserve
                if "--max-growth-gib" not in self._extra_options and args.max_growth_gib == 8:
                    args.gui_growth = self._plan.limits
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
                        job.mov = job.result_json = job.preview = ""
                self._busy = False
                try:
                    self._record()
                except (OSError, ValueError, RuntimeError) as exc:
                    self._fenced = True
                    self._error = f"Could not save final queue state. Check storage: {exc}"
                finally:
                    try:
                        if self._closing:
                            self.close_admission()
                    finally:
                        self._finished.set()


# Short alias for embedders; the descriptive name is preferred in documentation.
Controller = LocalGUIController
GuiController = LocalGUIController
