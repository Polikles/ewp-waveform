"""Per-user lifecycle engine. Executed by the verified private Python, never system Python.

The PowerShell adapter owns bootstrap/OS checks. This stdlib engine is also
portable enough for fault-injection tests; CLI operations require native Windows.
No network, repair, rollback, removal, registry or PATH modification.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import unicodedata
import uuid
import zipfile
from collections.abc import Callable, Iterator
from email.parser import BytesParser
from pathlib import Path
from typing import Any, cast

MAGIC = "ewp-waveform-first-install-v1"
LIFECYCLE = "stable-launch-v1"
CANDIDATE = re.compile(r"candidate-[0-9a-f]{32}")
VERSION = re.compile(r"(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}")
DATA_DIRS = ("output", "presets", "profiles", "settings", "work", "logs", "state")
RESERVE = 10 * 1024**3
MAX_MEMBERS = 20000
MAX_EXPANDED = 512 * 1024**2
MAX_PATH_UNITS = 240
DEVICE = re.compile(r"^(con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³]|conin\$|conout\$)(\.|$)", re.I)


class InstallError(ValueError):
    """An admission/verification failure; never an instruction to repair."""


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise InstallError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    value = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    if not isinstance(value, dict):
        raise InstallError(f"Expected JSON object: {path}")
    return value


def atomic_json(path: Path, value: dict[str, Any], *, replace_sha256: str | None = None) -> None:
    temporary = path.with_name(f".{path.name}-{uuid.uuid4().hex}.tmp")
    with temporary.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        if replace_sha256 is not None:
            # Only the consented state can be replaced, under the lifetime lock.
            reject_links(path)
            if digest(path) != replace_sha256:
                raise InstallError("Active selection changed; run Quick update preflight again")
            os.replace(temporary, path)  # The only update publication point, same directory.
        elif path.exists():
            raise InstallError(f"Refusing existing state: {path}")
        elif os.name == "nt":
            os.rename(temporary, path)  # Windows rename is no-clobber, same volume.
        else:
            os.link(temporary, path)  # Portable tests retain no-clobber semantics.
    finally:
        temporary.unlink(missing_ok=True)


def reject_links(path: Path) -> None:
    for component in (path, *path.parents):
        if component.is_symlink():
            raise InstallError(f"Link/reparse ancestry: {component}")
        if component.exists() and getattr(component.lstat(), "st_file_attributes", 0) & 0x400:
            raise InstallError(f"Reparse ancestry: {component}")


def member_path(name: str) -> tuple[str, ...]:
    """Reject unsafe literal Windows paths rather than normalizing/repairing them."""
    if not isinstance(name, str) or not name or "\\" in name or name.startswith("/"):
        raise InstallError(f"Unsafe archive/path name: {name!r}")
    parts = tuple((name[:-1] if name.endswith("/") else name).split("/"))
    for part in parts:
        if (
            not part
            or len(part.encode("utf-16-le")) // 2 > 255
            or part in (".", "..")
            or part[-1] in " ."
            or any(ord(c) < 32 or c in '<>:"|?*' for c in part)
            or DEVICE.match(part)
        ):
            raise InstallError(f"Unsafe Windows path component: {name!r}")
    return parts


def collision_key(name: str) -> str:
    return unicodedata.normalize("NFC", name).casefold()


def validate_members(entries: list[tuple[str, int, bool]], *, limit: int = MAX_EXPANDED) -> None:
    if not entries or len(entries) > MAX_MEMBERS or sum(e[1] for e in entries) > limit:
        raise InstallError("Archive member/expansion budget exceeded")
    seen: dict[str, tuple[str, bool]] = {}
    explicit: set[str] = set()
    for name, size, directory in entries:
        parts = member_path(name)
        if size < 0 or (directory and size):
            raise InstallError("Invalid archive member size")
        for index in range(1, len(parts) + 1):
            path = "/".join(parts[:index])
            key = collision_key(path)
            is_dir = index < len(parts) or directory
            if key in seen and seen[key] != (path, is_dir):
                raise InstallError(f"Archive case/path collision: {name}")
            seen[key] = (path, is_dir)
        key = collision_key("/".join(parts))
        if key in explicit:
            raise InstallError(f"Duplicate archive member: {name}")
        explicit.add(key)


def safe_root(path: Path) -> Path:
    if not path.is_absolute() or path != Path(os.path.abspath(path)):
        raise InstallError("Roots must be literal absolute paths without traversal")
    if path == Path(path.anchor) or path == Path.home() or str(path).startswith("\\\\"):
        raise InstallError("Choose a dedicated local root, not home/drive/network root")
    member_path("/".join(path.parts[1:]))
    reject_links(path)
    for parent in (path, *path.parents):
        if (parent / ".git").exists():
            raise InstallError("Root must be outside source checkouts")
    return path


def validate_roots(root: Path, data: Path) -> None:
    safe_root(root)
    safe_root(data)
    r, d = collision_key(str(root)), collision_key(str(data))
    separator = os.sep
    if r == d or r.startswith(d + separator) or d.startswith(r + separator):
        raise InstallError("Program and data roots must be separate, non-overlapping")


def verify_file(path: Path, artifact: dict[str, Any]) -> None:
    reject_links(path)
    sha = artifact.get("sha256")
    size = artifact.get("bytes")
    if not isinstance(sha, str) or not re.fullmatch("[0-9a-f]{64}", sha):
        raise InstallError("Missing/invalid exact artifact SHA-256")
    if type(size) is not int or size <= 0:
        raise InstallError("Missing/invalid exact artifact byte count")
    if not path.is_file() or path.stat().st_size != size or digest(path) != sha:
        raise InstallError(f"Artifact size/checksum mismatch: {path.name}")


def release_version(value: Any) -> tuple[int, ...]:
    if not isinstance(value, str) or not VERSION.fullmatch(value):
        raise InstallError("Quick update requires an exact numeric version: major.minor.patch")
    return tuple(int(part) for part in value.split("."))


def authorize(
    manifest_path: Path, authorization_path: Path, expected: str
) -> tuple[dict[str, Any], dict[str, Any]]:
    reject_links(authorization_path)
    reject_links(manifest_path)
    if not re.fullmatch("[0-9a-f]{64}", expected) or digest(authorization_path) != expected:
        raise InstallError("Authorization digest mismatch; trusted out-of-band receipt required")
    auth = read_json(authorization_path)
    manifest = read_json(manifest_path)
    if (
        auth.get("kind") != "waveform-internal-evaluation-v1"
        or auth.get("operator_approved") is not True
        or auth.get("purpose") != "internal-evaluation-only"
        or auth.get("acknowledge_unqualified_native_runtime") is not True
        or not isinstance(auth.get("reviewed_by"), str)
        or not auth["reviewed_by"].strip()
        or auth.get("manifest_sha256") != digest(manifest_path)
    ):
        raise InstallError("Explicit reviewed internal-evaluation authorization required")
    if (
        manifest.get("kind") != "windows-runtime-acquisition-draft"
        or manifest.get("redistribution_approved") is not False
        or manifest.get("native_windows_qualification") != "not-run"
        or manifest.get("normal_launch_network_allowed") is not False
    ):
        raise InstallError(
            "Unexpected acquisition/admission contract; no public distribution route"
        )
    if not re.fullmatch("[0-9a-f]{40}", str(auth.get("source_revision", ""))) or not re.fullmatch(
        "[A-Za-z0-9][A-Za-z0-9._-]{0,60}", str(auth.get("build_id", ""))
    ):
        raise InstallError("Exact source/build identity required")
    app = auth.get("application_wheel", {})
    filename = app.get("filename", "")
    if (
        len(member_path(filename)) != 1
        or not filename.endswith("-py3-none-any.whl")
        or app.get("name") != "ewp-waveform"
        or not app.get("version")
    ):
        raise InstallError("Exact non-editable application wheel receipt required")
    release_version(app["version"])
    return manifest, auth


def unzip(archive: Path, destination: Path, *, extract: bool = True) -> list[str]:
    """Preflight the entire archive before the first archive-derived write."""
    with zipfile.ZipFile(archive) as source:
        members = source.infolist()
        entries = []
        for member in members:
            if member.orig_filename != member.filename:
                raise InstallError("NUL-truncated ZIP filename refused")
            mode = member.external_attr >> 16
            if (
                (mode and stat.S_IFMT(mode) not in (0, stat.S_IFREG, stat.S_IFDIR))
                or member.flag_bits & 1
                or member.external_attr & 0x400
            ):
                raise InstallError("Archive links/reparse/encrypted members forbidden")
            entries.append((member.filename, member.file_size, member.is_dir()))
        validate_members(entries)
        # ZipFile also checks local-vs-central names and overlapping entries when
        # opening a member. Do that for every member before extraction starts.
        try:
            for member in members:
                with source.open(member):
                    pass
        except zipfile.BadZipFile as exc:
            raise InstallError("Invalid archive local header/name") from exc
        if extract and any(
            len(str(destination.joinpath(*member_path(e[0]))).encode("utf-16-le")) // 2
            > MAX_PATH_UNITS
            for e in entries
        ):
            raise InstallError("Archive final path exceeds 240 UTF-16 units")
        names = [e[0] for e in entries]
        if extract:
            for member in members:
                target = destination.joinpath(*member_path(member.filename))
                reject_links(target)
                if member.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with source.open(member) as incoming, target.open("xb") as outgoing:
                        shutil.copyfileobj(incoming, outgoing, 1024 * 1024)
        return names


def verify_bootstrapped_python(
    candidate: Path, archive: Path, pin: dict[str, Any]
) -> tuple[Path, str]:
    """Verify the extracted interpreter and return its archived ensurepip wheel and hash."""
    pip_version = pin["bundled_acquisition_tool"]["version"]
    pip_member = f"python/Lib/ensurepip/_bundled/pip-{pip_version}-py3-none-any.whl"
    bundled_pip = None
    with tarfile.open(archive, "r:gz") as source:
        members = source.getmembers()
        if any(not m.isfile() and not m.isdir() for m in members):
            raise InstallError("Python archive links/special members forbidden")
        validate_members(
            [(m.name, m.size, m.isdir()) for m in members],
            limit=pin["archive_expanded_regular_file_bytes"],
        )
        if len(members) != pin["archive_member_count"]:
            raise InstallError("Python archive member inventory mismatch")
        expected = set()
        for member in members:
            if not member.isfile():
                continue
            if member_path(member.name)[0] != "python":
                raise InstallError("Unexpected Python archive root")
            target = candidate / "runtime" / member.name
            reject_links(target)
            stream = source.extractfile(member)
            assert stream is not None
            with stream:
                checksum = hashlib.sha256()
                while block := stream.read(1024 * 1024):
                    checksum.update(block)
                actual = checksum.hexdigest()
            if not target.is_file() or digest(target) != actual:
                raise InstallError(f"Bootstrap member mismatch: {member.name}")
            if member.name == pip_member:
                bundled_pip = (target, actual)
            expected.add(member.name)
        actual_files = {
            p.relative_to(candidate / "runtime").as_posix()
            for p in (candidate / "runtime").rglob("*")
            if p.is_file()
        }
        if expected != actual_files:
            raise InstallError("Unexpected bootstrap runtime file inventory")
    if digest(candidate / "runtime" / pin["executable_relative_path"]) != pin["executable_sha256"]:
        raise InstallError("Private Python executable identity mismatch")
    if bundled_pip is None:
        raise InstallError("Private Python archive lacks the pinned ensurepip wheel")
    return bundled_pip


def wheel_identity(path: Path, pin: dict[str, Any]) -> None:
    names = unzip(path, Path(), extract=False)
    metadata = [n for n in names if n.endswith(".dist-info/METADATA")]
    if len(metadata) != 1:
        raise InstallError("Wheel must contain exactly one distribution")
    with zipfile.ZipFile(path) as source:
        value = BytesParser().parsebytes(source.read(metadata[0]))
        wheel_path = metadata[0].removesuffix("METADATA") + "WHEEL"
        if wheel_path not in names:
            raise InstallError("Missing wheel tag metadata")
        tags = BytesParser().parsebytes(source.read(wheel_path)).get_all("Tag", [])
        allowed = {"py3-none-any", "py2-none-any", "cp312-cp312-win_amd64"}
        if not tags or not set(tags) <= allowed:
            raise InstallError("Incompatible embedded wheel tags")

    def normalize(s: str) -> str:
        return re.sub(r"[-_.]+", "-", s).lower()

    if normalize(value["Name"]) != normalize(pin["name"]) or value["Version"] != pin["version"]:
        raise InstallError(f"Wheel metadata identity mismatch: {path.name}")
    for notice in pin.get("license_notices", []):
        if notice not in names:
            raise InstallError(f"Missing offline license notice: {notice}")


def clean_environment(temp: Path) -> dict[str, str]:
    env = {
        k: v for k, v in os.environ.items() if not k.upper().startswith(("PYTHON", "PIP", "UV_"))
    }
    env.update(TEMP=str(temp), TMP=str(temp), TMPDIR=str(temp), PIP_CONFIG_FILE=os.devnull)
    return env


def run(command: list[str], cwd: Path, *, timeout: int = 180) -> str:
    result = subprocess.run(
        command,
        cwd=cwd,
        env=clean_environment(cwd),
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if result.returncode:
        raise InstallError(
            f"Command failed ({result.returncode}): {command!r}\n{result.stdout}\n{result.stderr}"
        )
    return result.stdout


def tree_inventory(candidate: Path) -> dict[str, str]:
    result = {}
    for path in sorted(candidate.rglob("*")):
        reject_links(path)
        relative = path.relative_to(candidate).as_posix()
        if relative == "receipt.json":
            continue
        if path.is_file():
            result[relative] = digest(path)
    return result


def capacity(root: Path, data: Path | None, payload_bytes: int) -> None:
    required = RESERVE + payload_bytes + 3 * MAX_EXPANDED
    for path in (root,) if data is None else (root, data):
        existing = next(p for p in (path, *path.parents) if p.exists())
        if shutil.disk_usage(existing).free < required:
            raise InstallError(
                f"Insufficient capacity; require {required} bytes free on {existing}"
            )


def windows_ownership(path: Path, expected: str) -> None:
    """Match filesystem owner, current process SID and receipt association."""
    if os.name != "nt":
        return
    import ctypes
    from ctypes import wintypes

    native: Any = ctypes
    kernel = native.WinDLL("kernel32", use_last_error=True)
    security = native.WinDLL("advapi32", use_last_error=True)
    pointer = ctypes.c_void_p
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.LocalFree.argtypes = [pointer]
    security.OpenProcessToken.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.HANDLE),
    ]
    security.GetTokenInformation.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        pointer,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    security.ConvertSidToStringSidW.argtypes = [pointer, ctypes.POINTER(wintypes.LPWSTR)]
    security.GetNamedSecurityInfoW.argtypes = [
        wintypes.LPWSTR,
        ctypes.c_int,
        wintypes.DWORD,
        ctypes.POINTER(pointer),
        pointer,
        pointer,
        pointer,
        ctypes.POINTER(pointer),
    ]

    def sid_text(sid: Any) -> str:
        text = wintypes.LPWSTR()
        if not security.ConvertSidToStringSidW(sid, ctypes.byref(text)):
            raise native.WinError(native.get_last_error())
        try:
            if text.value is None:
                raise InstallError("Missing Windows SID")
            return text.value
        finally:
            kernel.LocalFree(ctypes.cast(text, pointer))

    token = wintypes.HANDLE()
    if not security.OpenProcessToken(kernel.GetCurrentProcess(), 8, ctypes.byref(token)):
        raise native.WinError(native.get_last_error())
    try:
        needed = wintypes.DWORD()
        security.GetTokenInformation(token, 1, None, 0, ctypes.byref(needed))
        buffer = ctypes.create_string_buffer(needed.value)
        if not security.GetTokenInformation(token, 1, buffer, needed, ctypes.byref(needed)):
            raise native.WinError(native.get_last_error())
        current = sid_text(ctypes.cast(buffer, ctypes.POINTER(pointer))[0])
    finally:
        kernel.CloseHandle(token)
    owner_sid, descriptor = pointer(), pointer()
    status = security.GetNamedSecurityInfoW(
        str(path), 1, 1, ctypes.byref(owner_sid), None, None, None, ctypes.byref(descriptor)
    )
    if status:
        raise native.WinError(status)
    try:
        if current != expected or sid_text(owner_sid) != expected:
            raise InstallError(f"Windows owner/current-account SID mismatch: {path}")
    finally:
        kernel.LocalFree(descriptor)


def owner(root: Path) -> dict[str, Any]:
    safe_root(root)
    reject_links(root / "owner.json")
    value = read_json(root / "owner.json")
    if (
        value.get("kind") != MAGIC
        or value.get("root") != str(root)
        or not re.fullmatch(r"[0-9a-f-]{36}", value.get("installation_id", ""))
        or not CANDIDATE.fullmatch(value.get("candidate", ""))
        or ("lifecycle" in value and value["lifecycle"] != LIFECYCLE)
    ):
        raise InstallError("Root ownership identity mismatch")
    if os.name == "nt" and not value.get("owner_sid"):
        raise InstallError("Missing Windows owner identity")
    windows_ownership(root, value.get("owner_sid", ""))
    return value


def launch_anchor(root: Path, identity: dict[str, Any]) -> str:
    path = root / "launch.ps1"
    reject_links(path)
    observed = digest(path)
    if identity.get("lifecycle") == LIFECYCLE and observed != identity.get("launcher_sha256"):
        raise InstallError("Stable launcher checksum mismatch; no repair attempted")
    return observed


def verify_data(root: Path, identity: dict[str, Any]) -> Path:
    data = Path(identity["data_root"])
    validate_roots(root, data)
    reject_links(data / "owner.json")
    windows_ownership(data, identity["owner_sid"])
    if read_json(data / "owner.json") != {**identity, "kind": MAGIC + "-data"}:
        raise InstallError("Data ownership mismatch")
    for name in DATA_DIRS:
        reject_links(data / name)
        if not (data / name).is_dir():
            raise InstallError(f"Missing data directory: {name}; no repair attempted")
    return data


def prepare(
    root: Path,
    candidate: Path,
    payload: Path,
    manifest_path: Path,
    authorization_path: Path,
    authorization_sha256: str,
    *,
    update_from_sha256: str | None = None,
    consent: bool = False,
    execute: Callable[[list[str], Path], str] = run,
    checkpoint: Callable[[str], None] = lambda _: None,
) -> dict[str, Any]:
    """Lock out check/launch/direct setup for preparation through activation."""
    owner(root)
    with lifetime(root):
        return _prepare(
            root, candidate, payload, manifest_path, authorization_path, authorization_sha256,
            update_from_sha256=update_from_sha256, consent=consent, execute=execute,
            checkpoint=checkpoint,
        )


def _prepare(
    root: Path,
    candidate: Path,
    payload: Path,
    manifest_path: Path,
    authorization_path: Path,
    authorization_sha256: str,
    *,
    update_from_sha256: str | None,
    consent: bool,
    execute: Callable[[list[str], Path], str],
    checkpoint: Callable[[str], None],
) -> dict[str, Any]:
    """Prepare at final paths; no failure handler removes a candidate or prior data."""
    manifest, auth = authorize(manifest_path, authorization_path, authorization_sha256)
    expected_names = {
        "annotated-doc",
        "annotated-types",
        "colorama",
        "markdown-it-py",
        "mdurl",
        "numpy",
        "pydantic",
        "pydantic-core",
        "pygments",
        "rich",
        "shellingham",
        "typer",
        "typing-extensions",
        "typing-inspection",
    }
    if (
        len(manifest["runtime_wheels"]) != 14
        or {pin["name"] for pin in manifest["runtime_wheels"]} != expected_names
    ):
        raise InstallError("Exact Windows runtime wheel closure required")
    identity = owner(root)
    data = Path(identity["data_root"])
    validate_roots(root, data)
    state_path = root / "installation.json"
    reject_links(state_path)
    updating = update_from_sha256 is not None
    if update_from_sha256 is not None:
        if not consent or not re.fullmatch("[0-9a-f]{64}", update_from_sha256):
            raise InstallError("Explicit Quick update consent for the preflight state required")
        if digest(state_path) != update_from_sha256:
            raise InstallError("Active selection changed; run Quick update preflight again")
        current = installed_selection(root, identity)
        installed_version = release_version(current["distributions"]["ewp-waveform"])
        incoming_version = release_version(auth["application_wheel"]["version"])
        if incoming_version == installed_version:
            raise InstallError("This version is already installed; no repair attempted")
        if incoming_version < installed_version:
            raise InstallError("Downgrade refused; use a newer evaluation kit")
        if identity.get("lifecycle") != LIFECYCLE:
            raise InstallError("Legacy launcher is bound to the initial candidate; update refused")
        if candidate in (Path(current["candidate"]), root / "versions" / identity["candidate"]):
            raise InstallError("Quick update needs a fresh inactive final-path candidate")
    else:
        if state_path.exists():
            raise InstallError("An active install already exists; use Quick update for a newer kit")
        if identity.get("lifecycle") != LIFECYCLE or candidate.name != identity["candidate"]:
            raise InstallError("First install requires an owned stable-launch candidate")
        if launch_anchor(root, identity) != auth.get("bootstrap_sha256"):
            raise InstallError("First-install launcher must match the reviewed bootstrap")
        if data.exists():
            raise InstallError("Data root already exists; adoption/reassociation is not supported")
    if candidate.parent != root / "versions" or not CANDIDATE.fullmatch(candidate.name):
        raise InstallError("Candidate must be a dedicated final versions directory")
    reject_links(candidate)
    if {p.name for p in candidate.iterdir()} != {"control", "runtime"}:
        raise InstallError("Candidate already contains preparation files; use a fresh candidate")
    for dirname in ("control", "runtime"):
        reject_links(candidate / dirname)
    controls = {p.name for p in (candidate / "control").iterdir()}
    if controls != {"manager.py", "Install-Waveform.ps1"}:
        raise InstallError("Unexpected bootstrap controls")
    pins = [
        manifest["private_python"],
        manifest["media_runtime"],
        *manifest["runtime_wheels"],
        auth["application_wheel"],
    ]
    capacity(root, None if updating else data, sum(pin["bytes"] for pin in pins))
    names: set[str] = set()
    for pin in pins:
        if len(member_path(pin["filename"])) != 1 or collision_key(pin["filename"]) in names:
            raise InstallError("Artifact filename collision")
        names.add(collision_key(pin["filename"]))
        verify_file(payload / pin["filename"], pin)
    for label, filename in (("manager", "manager.py"), ("bootstrap", "Install-Waveform.ps1")):
        expected = auth.get(f"{label}_sha256")
        installed = candidate / "control" / filename
        reject_links(installed)
        if not re.fullmatch("[0-9a-f]{64}", str(expected)) or digest(installed) != expected:
            raise InstallError(f"Trusted {label} control digest mismatch")
    checkpoint("artifacts-verified")
    pip_wheel, pip_hash = verify_bootstrapped_python(
        candidate, payload / manifest["private_python"]["filename"], manifest["private_python"]
    )
    checkpoint("python-verified")
    # The standalone build strips pip launchers but still lists them in RECORD.
    # Install its verified bundled wheel at the final path to regenerate both.
    pip_version = manifest["private_python"]["bundled_acquisition_tool"]["version"]
    wheel_identity(pip_wheel, {"name": "pip", "version": pip_version})
    wheels = [*manifest["runtime_wheels"], auth["application_wheel"]]
    for pin in wheels:
        wheel_identity(payload / pin["filename"], pin)
        wheel_names = unzip(payload / pin["filename"], Path(), extract=False)
        site_packages = candidate / "runtime/python/Lib/site-packages"
        if any(
            len(str(site_packages.joinpath(*member_path(name))).encode("utf-16-le")) // 2
            > MAX_PATH_UNITS
            for name in wheel_names
        ):
            raise InstallError("Installed wheel final path exceeds 240 UTF-16 units")
        if not (
            pin["filename"].endswith("-py3-none-any.whl")
            or pin["filename"].endswith("-py2.py3-none-any.whl")
            or pin["filename"].endswith("-cp312-cp312-win_amd64.whl")
        ):
            raise InstallError("Incompatible/non-wheel runtime artifact")
    with zipfile.ZipFile(payload / auth["application_wheel"]["filename"]) as app_wheel:
        meta_name = next(n for n in app_wheel.namelist() if n.endswith(".dist-info/METADATA"))
        app_metadata = BytesParser().parsebytes(app_wheel.read(meta_name))
        expected_requires = {
            f"{name}=={version}" for name, version in manifest["direct_pins"].items()
        }
        if set(app_metadata.get_all("Requires-Dist", [])) != expected_requires:
            raise InstallError("Application wheel direct dependency closure mismatch")
    media = manifest["media_runtime"]
    unzip(payload / media["filename"], candidate / "tools")
    bin_dir = candidate / "tools" / media["archive_root"] / "bin"
    if set(p.name for p in bin_dir.iterdir()) != set(media["bin_sha256"]):
        raise InstallError("FFmpeg bin inventory mismatch")
    for name, expected in media["bin_sha256"].items():
        if len(member_path(name)) != 1 or digest(bin_dir / name) != expected:
            raise InstallError(f"Media tool checksum mismatch: {name}")
    python = candidate / "runtime" / manifest["private_python"]["executable_relative_path"]
    scratch = candidate / "setup-work"
    scratch.mkdir()
    requirements = scratch / "requirements.txt"
    packages = [(payload / p["filename"], p["sha256"]) for p in wheels]
    packages.append((pip_wheel, pip_hash))
    requirements.write_text(
        "".join(f"{path.as_uri()} --hash=sha256:{sha}\n" for path, sha in packages),
        encoding="utf-8",
    )
    checkpoint("before-offline-install")
    execute(
        [
            str(python),
            "-I",
            "-B",
            "-m",
            "pip",
            "--isolated",
            "--disable-pip-version-check",
            "install",
            "--no-index",
            "--no-deps",
            "--force-reinstall",
            "--require-hashes",
            "--only-binary=:all:",
            "--no-compile",
            "--no-cache-dir",
            "--requirement",
            str(requirements),
        ],
        scratch,
    )
    selection = {
        "kind": MAGIC,
        "candidate": str(candidate),
        "data_root": str(data),
        "python": str(python),
        "python_version": manifest["private_python"]["version"],
        "pip_version": pip_version,
        "ffmpeg": str(bin_dir / "ffmpeg.exe"),
        "ffprobe": str(bin_dir / "ffprobe.exe"),
        "media_build": media["build_version"],
        "distributions": {p["name"]: p["version"] for p in wheels},
        "lock_sha256": manifest["lock"]["sha256"],
        "source_revision": auth["source_revision"],
        "build_id": auth["build_id"],
        "authorization_sha256": authorization_sha256,
        "native_windows_qualification": "not-run",
        "redistribution_approved": False,
        "authorization_scope": "internal-evaluation-only",
    }
    selection_path = candidate / "selection.json"
    atomic_json(selection_path, selection)
    checkpoint("before-data-create")
    if not updating:
        data.mkdir()  # exclusive; failure never adopts or rewrites surviving data
        windows_ownership(data, identity["owner_sid"])
        atomic_json(data / "owner.json", {**identity, "kind": MAGIC + "-data"})
        for name in DATA_DIRS:
            (data / name).mkdir()
    # The smoke constructs its own synthetic input and publication trees. Never
    # point it (or the manager's temporary/CWD) into user data, even on failure.
    smoke_root = candidate / "smoke"
    report = execute(
        [
            str(python),
            "-I",
            "-B",
            "-m",
            "ewp_waveform.installed_setup",
            "--selection",
            str(selection_path),
            "--smoke-root",
            str(smoke_root),
        ],
        scratch,
    )
    verification = json.loads(report)
    smoke_report = verification.get("smoke", {})
    if (
        verification.get("ok") is not True
        or smoke_report.get("ok") is not True
        or smoke_report.get("loopback_ready") is not True
        or smoke_report.get("sequential_workers") is not True
        or smoke_report.get("input_immutable") is not True
        or len(smoke_report.get("publications", [])) != 2
    ):
        raise InstallError(
            "Installed-runtime verifier did not report full real setup smoke success"
        )
    checkpoint("runtime-verified")
    # Only installer-owned scratch is removed. Smoke artifacts are inventoried.
    shutil.rmtree(scratch)
    for source, name in (
        (manifest_path, "acquisition-manifest.json"),
        (authorization_path, "authorization.json"),
    ):
        shutil.copyfile(source, candidate / name)
    inventory = tree_inventory(candidate)
    receipt = {
        "kind": MAGIC,
        "selection": selection,
        "files": inventory,
        "verification": verification,
        "installation_id": identity["installation_id"],
    }
    atomic_json(candidate / "receipt.json", receipt)
    checkpoint("before-activation")
    # Controls already exist inside the verified candidate. This is the only
    # publication/activation point; nothing prior can become a launch target.
    state = {
        "kind": MAGIC,
        "installation_id": identity["installation_id"],
        "active": f"versions/{candidate.name}",
        "receipt_sha256": digest(candidate / "receipt.json"),
    }
    if owner(root) != identity:
        raise InstallError("Ownership association changed during setup")
    verify_data(root, identity)
    launch_anchor(root, identity)
    atomic_json(state_path, state, replace_sha256=update_from_sha256)
    return state


def installed_selection(root: Path, identity: dict[str, Any]) -> dict[str, Any]:
    reject_links(root / "installation.json")
    state = read_json(root / "installation.json")
    parts = member_path(state.get("active", ""))
    if (
        state.get("kind") != MAGIC
        or state.get("installation_id") != identity["installation_id"]
        or len(parts) != 2
        or parts[0] != "versions"
        or not CANDIDATE.fullmatch(parts[1])
        or (identity.get("lifecycle") != LIFECYCLE and parts[1] != identity["candidate"])
    ):
        raise InstallError("Active selection/ownership mismatch")
    candidate = root.joinpath(*parts)
    reject_links(candidate)
    receipt_path = candidate / "receipt.json"
    reject_links(receipt_path)
    if digest(receipt_path) != state.get("receipt_sha256"):
        raise InstallError("Installed receipt checksum mismatch")
    receipt = read_json(receipt_path)
    if (
        receipt.get("kind") != MAGIC
        or receipt.get("installation_id") != identity["installation_id"]
    ):
        raise InstallError("Installed receipt/ownership mismatch")
    if tree_inventory(candidate) != receipt.get("files"):
        raise InstallError("Installed file inventory/checksum mismatch; no repair attempted")
    observed = launch_anchor(root, identity)
    if (
        identity.get("lifecycle") != LIFECYCLE
        and observed != receipt["files"]["control/Install-Waveform.ps1"]
    ):
        raise InstallError("Legacy launcher checksum mismatch; no repair attempted")
    selection: dict[str, Any] = receipt["selection"]
    if (
        selection != read_json(candidate / "selection.json")
        or selection["data_root"] != identity["data_root"]
        or selection["candidate"] != str(candidate)
        or selection["python"] != str(candidate / "runtime/python/python.exe")
    ):
        raise InstallError("Installed runtime selection mismatch")
    verify_data(root, identity)
    return selection


def check(root: Path, *, execute: Callable[[list[str], Path], str] = run) -> dict[str, Any]:
    selection = installed_selection(root, owner(root))
    candidate = Path(selection["candidate"])
    report = execute(
        [
            selection["python"],
            "-I",
            "-B",
            "-m",
            "ewp_waveform.installed_setup",
            "--selection",
            str(candidate / "selection.json"),
        ],
        candidate,
    )
    if json.loads(report).get("ok") is not True:
        raise InstallError("Installed-runtime check failed")
    return selection


@contextlib.contextmanager
def lifetime(root: Path) -> Iterator[None]:
    """Exclusive preparation/check/launch lifetime; stale files aren't locks."""
    # Windows adapter already holds a non-shared file handle, including during
    # bootstrap. This engine uses a different lock for direct Python invocations.
    path = root / ".engine-lock"
    reject_links(path)
    with path.open("r+b") as stream:
        if os.fstat(stream.fileno()).st_size != 1:
            raise InstallError("Invalid coordination lock; no repair attempted")
        if os.name == "nt":
            import msvcrt

            stream.seek(0)

            try:
                cast(Any, msvcrt).locking(stream.fileno(), cast(Any, msvcrt).LK_NBLCK, 1)
            except OSError as exc:
                raise InstallError("Another setup/check/GUI lifetime is active") from exc
        else:
            import fcntl

            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise InstallError("Another setup/check/GUI lifetime is active") from exc
        try:
            yield
        finally:
            if os.name == "nt":
                stream.seek(0)
                cast(Any, msvcrt).locking(stream.fileno(), cast(Any, msvcrt).LK_UNLCK, 1)


def launch(selection: dict[str, Any]) -> int:
    """Keep the engine lifetime lock until the visible GUI child really exits."""
    command = [
        selection["python"],
        "-I",
        "-B",
        "-m",
        "ewp_waveform.gui",
        "--python",
        selection["python"],
        "--ffmpeg",
        selection["ffmpeg"],
        "--ffprobe",
        selection["ffprobe"],
        "--data-root",
        selection["data_root"],
    ]
    child = subprocess.Popen(
        command,
        cwd=selection["data_root"],
        env=clean_environment(Path(selection["data_root"]) / "work"),
    )
    while True:
        try:
            return child.wait()
        except KeyboardInterrupt:
            # The GUI shares the visible console, receives Ctrl+C itself, stops
            # admission and waits for active jobs. subprocess.call would kill
            # the child on this exception and release our lock too early.
            print("Waiting for the GUI and active jobs; no cancellation or repair.", flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("install", "update", "check", "launch"))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--payload-directory", type=Path)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--authorization", type=Path)
    parser.add_argument("--authorization-sha256")
    parser.add_argument("--update-from-sha256")
    parser.add_argument("--consent", action="store_true")
    args = parser.parse_args(argv)
    try:
        if os.name != "nt" or cast(Any, sys).getwindowsversion().build < 22000:
            raise InstallError("Native Windows 11 x64 required; Linux/WSL is not qualification")
        if args.mode == "update":
            if not args.update_from_sha256 or not args.consent:
                raise InstallError("Explicit Quick update consent for the preflight state required")
        elif args.update_from_sha256 is not None or args.consent:
            raise InstallError("Engine update consent options are for update only")
        if args.mode in ("install", "update"):
            if any(
                v is None
                for v in (
                    args.candidate,
                    args.payload_directory,
                    args.manifest,
                    args.authorization,
                    args.authorization_sha256,
                )
            ):
                raise InstallError("Explicit payload/manifest/authorization/candidate required")
            result = prepare(
                args.root,
                args.candidate,
                args.payload_directory,
                args.manifest,
                args.authorization,
                args.authorization_sha256,
                update_from_sha256=args.update_from_sha256,
                consent=args.consent,
            )
        else:
            owner(args.root)
            with lifetime(args.root):
                result = check(args.root)
                if args.mode == "launch":
                    return launch(result)
        print(json.dumps({"ok": True, "result": result}, indent=2))
        return 0
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        zipfile.BadZipFile,
        tarfile.TarError,
        subprocess.SubprocessError,
    ) as exc:
        print(f"Waveform {args.mode} refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
