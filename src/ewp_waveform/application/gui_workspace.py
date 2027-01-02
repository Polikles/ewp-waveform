"""One local, revisioned queue checkpoint. Never schedules work on load."""

from __future__ import annotations

import errno
import os
import stat
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Annotated, BinaryIO, Literal

from pydantic import BaseModel, ConfigDict, Field

from ewp_waveform.application.portable_experiments_state import outside_git
from ewp_waveform.config.filenames import no_link_components

Color = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]


def acquire_queue_lock(checkpoint: Path) -> BinaryIO:
    """Keep the handle open across atomic replacements of the queue JSON.

    Never unlink the sidecar. A second opener could otherwise own a different
    inode while the original owner is still finishing its last write.
    """
    path = checkpoint.with_suffix(".lock")
    no_link_components(checkpoint)
    no_link_components(path)
    outside_git([checkpoint, path])
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    no_link_components(path)
    if path.exists() and not path.is_file():
        raise ValueError(f"Unexpected queue lock file type: {path}")
    flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    stream = os.fdopen(os.open(path, flags, 0o600), "r+b", buffering=0)
    try:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size:
            raise ValueError(f"Unexpected queue lock file: {path}")
        try:
            if sys.platform == "win32":
                import msvcrt

                # Windows supports a non-blocking byte range beyond EOF.
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise
            raise ValueError(
                "Queue already open. Use the running Waveform server or a separate data folder. "
                "Kolejka jest już otwarta. Użyj działającego serwera lub innego folderu danych."
            ) from exc
        no_link_components(path)
        if not os.path.samestat(info, path.stat()):
            raise ValueError("Queue lock file changed during startup")
        return stream
    except BaseException:
        stream.close()
        raise


class Choice(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    preset: str
    color: Color | None = None


class Selection(Choice):
    audio: str


Name = Annotated[str, Field(min_length=1, max_length=80, pattern=r"\S")]


class Profile(Choice):
    # Missing values in older color/style profiles leave session settings intact.
    reserve: float | None = Field(default=None, ge=10, le=1000000)
    preview: bool | None = None
    idle_percent: int | None = Field(default=None, ge=0, le=15)


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    defaults: Choice | None = None
    output: str = ""
    reserve: float = Field(default=10.0, ge=10, le=1000000)
    preview: bool = False
    idle_percent: int = Field(default=0, ge=0, le=15)
    draft: list[Selection] = []
    queued: list[Selection] = []


class Editor(Plan):
    lang: Literal["pl", "en"] = "pl"
    profiles: dict[Name, Profile] = {}
    plans: dict[Name, Plan] = {}


class GUIJob(Selection):
    state: Literal[
        "QUEUED", "RUNNING", "SUCCEEDED", "FAILED", "NOT_ATTEMPTED", "INTERRUPTED"
    ] = "QUEUED"
    error: str = ""
    mov: str = ""
    preview: str = ""
    result_json: str = ""
    log_path: str = ""


class PastBatch(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    output_root: str
    jobs: list[GUIJob]
    duplicates: list[int]
    error: str


class Workspace(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: Literal[1] = 1
    revision: int = Field(default=0, ge=0)
    editor: Editor = Field(default_factory=Editor)
    history: list[PastBatch] = []
    output_root: str = ""
    jobs: list[GUIJob] = []
    duplicates: list[int] = []
    error: str = ""

    @classmethod
    def load(cls, path: Path | None) -> Workspace:
        if path is None:
            return cls()
        no_link_components(path)
        outside_git([path])
        if not path.exists():
            return cls()
        try:
            if not path.is_file() or path.stat().st_size > 32 * 1024**2:
                raise ValueError("unexpected checkpoint size or type")
            state = cls.model_validate_json(path.read_bytes())
        except ValueError as exc:
            raise ValueError(f"Invalid saved queue. Preserved at {path}") from exc
        for job in state.jobs:
            if job.state in {"RUNNING", "QUEUED"}:
                state.error = "Queue interrupted. Check previous outputs before retrying."
                job.state = "INTERRUPTED" if job.state == "RUNNING" else "NOT_ATTEMPTED"
                job.mov = job.result_json = job.preview = ""
                job.error = state.error
        return state

    def write(self, path: Path | None) -> None:
        if path is None:
            return
        no_link_components(path)
        outside_git([path])
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        data = self.model_dump_json(indent=2).encode("utf-8")
        if len(data) > 32 * 1024**2:
            raise ValueError("queue checkpoint exceeds 32 MiB")
        with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            try:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
                stream.close()
                os.replace(temporary, path)
            finally:
                stream.close()
                temporary.unlink(missing_ok=True)
