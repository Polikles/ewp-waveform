"""Portable readable suggestions, never repairs of explicit user paths.

These helpers do not change preset contents, selectors or render identity. The
conservative comparison is deliberately stronger than a Linux filesystem's and
is not an assertion that Unicode casefold exactly models NTFS.
"""

from __future__ import annotations

import hashlib
import os
import unicodedata
from pathlib import Path, PureWindowsPath
from uuid import uuid4

_FORBIDDEN = '<>:"/\\|?*%'
_DEVICES = {"con", "prn", "aux", "nul", "conin$", "conout$"} | {
    f"{prefix}{digit}" for prefix in ("com", "lpt") for digit in "123456789¹²³"
}


def utf16_length(value: str) -> int:
    """Count Windows UTF-16 code units, rejecting unpaired surrogates."""
    return len(value.encode("utf-16-le")) // 2


def _device(value: str) -> bool:
    return value.split(".", 1)[0].rstrip(" ").casefold() in _DEVICES


def collision_key(value: str) -> str:
    """Compare even unmanaged names using NFC/casefold and Windows dot rules."""
    return unicodedata.normalize("NFC", value).rstrip(" .").casefold()


def validate_windows_component(value: str) -> None:
    """Refuse unsafe exact components instead of stripping/encoding them."""
    if (
        not value or value in {".", ".."} or value[-1] in " ." or _device(value)
        or any(c in '<>:"/\\|?*' or unicodedata.category(c) in {"Cc", "Cs"} for c in value)
        or utf16_length(value) > 255
    ):
        raise ValueError(f"unsupported Windows filename component: {value!r}")


def validate_windows_path(value: str) -> None:
    """Admit literal local drive-absolute paths; no UNC/device/ADS/traversal."""
    path = PureWindowsPath(value)
    if not path.is_absolute() or len(path.drive) != 2 or path.drive[1] != ":":
        raise ValueError("select a local drive-absolute Windows path")
    # Inspect literal segments: PurePath would otherwise hide dots/empty segments.
    raw = value[3:].replace("/", "\\").split("\\")
    if raw == [""] and len(value) == 3:
        return  # A drive root is useful for browsing, not a fresh queue root.
    if not raw or any(not part for part in raw):
        raise ValueError("select an exact Windows path without empty components")
    for component in raw:
        validate_windows_component(component)
    if utf16_length(value) > 240:
        raise ValueError("Windows path exceeds the supported 240 UTF-16-unit budget")


def readable_component(label: str) -> str:
    """Suggest NFC Unicode text with visible escapes and device-name protection."""
    text = unicodedata.normalize("NFC", label)
    if not text or text in {".", ".."}:
        raise ValueError("empty/dot labels require an explicit nonempty display name")
    trailing = len(text.rstrip(" ."))
    escaped = "".join(
        f"%u{ord(c):04X}"
        if c in _FORBIDDEN or unicodedata.category(c) in {"Cc", "Cs"}
        or (i >= trailing and c in " .") else c
        for i, c in enumerate(text)
    )
    return "_" + escaped if _device(escaped) else escaped


def suggested_name(
    parent: Path, label: str, *, suffix: str = "", max_units: int = 180, number: int = 1,
) -> str:
    """Bound generated names at the actual parent; explicit paths never use this."""
    if not parent.is_absolute() or ".." in parent.parts:
        raise ValueError("suggestions require an absolute parent without traversal")
    if suffix and (not suffix.startswith(".") or any(c in _FORBIDDEN for c in suffix)):
        raise ValueError("unsupported filename suffix")
    if number < 1:
        raise ValueError("collision number must be positive")
    ending = (f" -- {number}" if number > 1 else "") + suffix
    component = readable_component(label)
    available = min(max_units, 240 - utf16_length(str(parent)) - 1) - utf16_length(ending)
    if available < 24:
        raise ValueError("destination is too deep for a readable Windows-safe suggestion")
    if utf16_length(component) > available:
        label_key = unicodedata.normalize("NFC", label).casefold()
        tail = " -- " + hashlib.sha256(label_key.encode("utf-8")).hexdigest()[:10]
        while utf16_length(component + tail) > available:
            component = component[:-1]
        component = component.rstrip(" .") + tail
    result = component + ending
    validate_windows_component(result)
    return result


def no_link_components(path: Path) -> None:
    """Reject symlinks, Windows junctions and other reparse ancestry."""
    for component in (path, *path.parents):
        if component.is_symlink() or component.is_junction():
            raise ValueError("symlink/junction paths are not supported")
        try:
            info = component.lstat()
        except FileNotFoundError:
            continue
        if getattr(info, "st_file_attributes", 0) & 0x400:
            raise ValueError("Windows reparse paths are not supported")


def copy_preset_exclusive(source: Path, parent: Path, label: str) -> Path:
    """Copy validated TOML bytes to a readable new filename, never overwrite.

    This is a filesystem utility, not a catalog/editor. Caller obtains consent
    for source/destination and the returned collision suffix. Cooperating writers
    serialize on an exclusive lock; a busy/stale lock is an explicit refusal.
    Same-directory hard-link publication is atomic and no-clobber; unsupported
    filesystems fail rather than falling back to replacement.
    """
    import tomllib

    from ewp_waveform.config.models import VisualPreset

    no_link_components(source)
    no_link_components(parent)
    if not parent.is_dir():
        raise ValueError("preset destination must be an existing directory")
    payload = source.read_bytes()
    VisualPreset.model_validate(tomllib.loads(payload.decode("utf-8")))
    before = parent.stat()
    lock = parent / ".waveform-filenames.lock"
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    temporary = parent / f".waveform-{uuid4().hex}.tmp"
    try:
        os.close(fd)
        number = 1
        while True:
            name = suggested_name(parent, label, suffix=".toml", number=number)
            existing = {collision_key(p.name) for p in parent.iterdir()}
            if collision_key(name) not in existing:
                break
            number += 1
        with temporary.open("xb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        no_link_components(parent)
        after = parent.stat()
        if (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino):
            raise ValueError("preset destination changed during copy")
        destination = parent / name
        os.link(temporary, destination)
        return destination
    finally:
        temporary.unlink(missing_ok=True)
        lock.unlink()
