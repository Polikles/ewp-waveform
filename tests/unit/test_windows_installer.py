"""Portable installer fault/admission tests. Synthetic payloads never qualify Windows."""

from __future__ import annotations

import importlib.util
import io
import json
import shutil
import stat
import tarfile
import uuid
import zipfile
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("waveform_installer", ROOT / "installer/manager.py")
assert SPEC and SPEC.loader
manager = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(manager)


def write_json(path: Path, value: dict[str, Any]) -> None:
    path.write_text(json.dumps(value), encoding="utf-8")


def pin(path: Path, **extra: Any) -> dict[str, Any]:
    return {
        "filename": path.name,
        "sha256": manager.digest(path),
        "bytes": path.stat().st_size,
        **extra,
    }


def wheel(
    path: Path,
    name: str,
    version: str,
    requires: list[str] | None = None,
    tag: str = "py3-none-any",
) -> None:
    dist = f"{name.replace('-', '_')}-{version}.dist-info"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            dist + "/METADATA",
            f"Metadata-Version: 2.4\nName: {name}\n"
            f"Version: {version}\n" + "".join(f"Requires-Dist: {req}\n" for req in requires or []),
        )
        archive.writestr(dist + "/WHEEL", f"Wheel-Version: 1.0\nTag: {tag}\n")


@pytest.fixture
def prepared(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    # Evidence paths on this Linux host are much deeper than supported native
    # roots. Test the 240-unit path gate separately; do not bypass it in CLI.
    monkeypatch.setattr(manager, "MAX_PATH_UNITS", 4096)
    root, data = tmp_path / "Program", tmp_path / "Data"
    candidate = root / "versions" / "candidate-fixture"
    (candidate / "control").mkdir(parents=True)
    (candidate / "runtime/python").mkdir(parents=True)
    payload = tmp_path / "payload"
    payload.mkdir()
    (root / ".engine-lock").write_bytes(b"0")
    identity = {
        "kind": manager.MAGIC,
        "root": str(root),
        "data_root": str(data),
        "installation_id": str(uuid.uuid4()),
        "candidate": candidate.name,
        "owner_sid": "synthetic-test-sid",
    }
    write_json(root / "owner.json", identity)
    python = candidate / "runtime/python/python.exe"
    python.write_bytes(b"synthetic nonexecutable Python test payload")
    python_archive = payload / "private-python.tar.gz"
    with tarfile.open(python_archive, "w:gz", format=tarfile.USTAR_FORMAT) as archive:
        info = tarfile.TarInfo("python/python.exe")
        info.size = python.stat().st_size
        archive.addfile(info, io.BytesIO(python.read_bytes()))
    media_archive = payload / "media.zip"
    with zipfile.ZipFile(media_archive, "w") as archive:
        for name in ("ffmpeg.exe", "ffprobe.exe"):
            archive.writestr(f"media/bin/{name}", b"synthetic nonexecutable media test payload")
    import hashlib

    media_hash = hashlib.sha256(b"synthetic nonexecutable media test payload").hexdigest()
    manifest = json.loads((ROOT / "installer/windows-runtime-manifest.json").read_text())
    manifest["private_python"] = pin(
        python_archive,
        archive_member_count=1,
        archive_expanded_regular_file_bytes=python.stat().st_size,
        executable_relative_path="python/python.exe",
        executable_sha256=manager.digest(python),
        version="3.12.16",
        bundled_acquisition_tool={"version": "26.3"},
    )
    manifest["media_runtime"] = pin(
        media_archive,
        archive_root="media",
        build_version="fixture",
        bin_sha256={"ffmpeg.exe": media_hash, "ffprobe.exe": media_hash},
    )
    for item in manifest["runtime_wheels"]:
        artifact = payload / item["filename"]
        wheel(artifact, item["name"], item["version"])
        item.update(pin(artifact), license_notices=[])
    app = payload / "ewp_waveform-0.6.0-py3-none-any.whl"
    wheel(app, "ewp-waveform", "0.6.0", [f"{n}=={v}" for n, v in manifest["direct_pins"].items()])
    controls = {}
    shutil.copyfile(ROOT / "installer/Install-Waveform.ps1", root / "launch.ps1")
    for key, filename in (("manager", "manager.py"), ("bootstrap", "Install-Waveform.ps1")):
        target = candidate / "control" / filename
        shutil.copyfile(ROOT / "installer" / filename, target)
        controls[key + "_sha256"] = manager.digest(target)
    manifest_path = tmp_path / "manifest.json"
    write_json(manifest_path, manifest)
    auth = {
        "kind": "waveform-internal-evaluation-v1",
        "operator_approved": True,
        "purpose": "internal-evaluation-only",
        "reviewed_by": "synthetic pytest fixture",
        "acknowledge_unqualified_native_runtime": True,
        "manifest_sha256": manager.digest(manifest_path),
        "source_revision": "a" * 40,
        "build_id": "fixture",
        "application_wheel": pin(app, name="ewp-waveform", version="0.6.0"),
        **controls,
    }
    auth_path = tmp_path / "authorization.json"
    write_json(auth_path, auth)
    return {
        "root": root,
        "candidate": candidate,
        "payload": payload,
        "manifest_path": manifest_path,
        "authorization_path": auth_path,
        "authorization_sha256": manager.digest(auth_path),
    }


def simulated_execute(command: list[str], cwd: Path) -> str:
    """Only state-machine fixture; never simulates a native acceptance result."""
    assert command[1:3] == ["-I", "-B"]
    assert "--no-index" in command or "ewp_waveform.installed_setup" in command
    assert cwd.name == "setup-work" or cwd.name == "Data"
    return json.dumps(
        {
            "ok": True,
            "scope": "mocked subprocess for transaction test only",
            "smoke": {
                "ok": True,
                "loopback_ready": True,
                "sequential_workers": True,
                "input_immutable": True,
                "publications": [{"mocked": True}, {"mocked": True}],
            },
        }
    )


@pytest.mark.parametrize(
    "name",
    [
        "../file",
        "/absolute",
        "C:/drive",
        "a\\b",
        "a:b",
        "a//b",
        "CON",
        "con.txt",
        "NUL.log",
        "COM¹.txt",
        "LPT9",
        "a.",
        "a ",
        "x/../y",
        "a/./b",
        "a\x00b",
        "a\nb",
        "a//",
        "x" * 256,
        "😀" * 128,
    ],
)
def test_unsafe_windows_member_paths(name: str) -> None:
    with pytest.raises(manager.InstallError):
        manager.member_path(name)


@pytest.mark.parametrize(
    "entries",
    [
        [("a", 1, False), ("A", 1, False)],
        [("a/x", 1, False), ("A/y", 1, False)],
        [("a", 1, False), ("a/x", 1, False)],
        [("ó", 1, False), ("o\u0301", 1, False)],
        [("a", 1, False), ("a", 1, False)],
    ],
)
def test_archive_case_normalization_and_file_ancestor_collisions(entries: list[Any]) -> None:
    with pytest.raises(manager.InstallError):
        manager.validate_members(entries)


def test_archive_expansion_and_member_limits() -> None:
    with pytest.raises(manager.InstallError, match="budget"):
        manager.validate_members([("file", 21, False)], limit=20)
    with pytest.raises(manager.InstallError, match="budget"):
        manager.validate_members([(f"file-{i}", 0, False) for i in range(20001)])


@pytest.mark.parametrize("bad", ["../escape", "A/file", "link", "nul.txt", "x" * 256])
def test_zip_preflights_every_member_before_any_write(tmp_path: Path, bad: str) -> None:
    archive, target = tmp_path / "payload.zip", tmp_path / "output"
    with zipfile.ZipFile(archive, "w") as source:
        source.writestr("a/file", b"first must not appear")
        info = zipfile.ZipInfo(bad)
        if bad == "link":
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
        source.writestr(info, b"bad")
    with pytest.raises(manager.InstallError):
        manager.unzip(archive, target)
    assert not target.exists()
    assert not (tmp_path / "escape").exists()


def test_nul_zip_name_cannot_be_truncated_to_safe_name(tmp_path: Path) -> None:
    path = tmp_path / "nul.zip"
    with zipfile.ZipFile(path, "w") as source:
        source.writestr("safeXevil", b"payload")
    path.write_bytes(path.read_bytes().replace(b"safeXevil", b"safe\0evil"))
    with pytest.raises(manager.InstallError, match="NUL-truncated"):
        manager.unzip(path, tmp_path / "output")
    assert not (tmp_path / "output").exists()


def test_final_path_limit_precedes_extraction(tmp_path: Path) -> None:
    archive = tmp_path / "deep.zip"
    with zipfile.ZipFile(archive, "w") as source:
        source.writestr("a/" + "b" * 180, b"payload")
    target = tmp_path / ("c" * 80)
    with pytest.raises(manager.InstallError, match="240 UTF-16"):
        manager.unzip(archive, target)
    assert not target.exists()


@pytest.mark.parametrize("local_name", [b"../x/", b"else/"])
def test_directory_local_header_checked_before_any_write(
    tmp_path: Path, local_name: bytes,
) -> None:
    archive = tmp_path / "directory-header.zip"
    with zipfile.ZipFile(archive, "w") as source:
        source.writestr("before.txt", b"must not be extracted")
        source.writestr("safe/", b"")
        source.writestr("safe/file.txt", b"must not be extracted either")
    with zipfile.ZipFile(archive) as source:
        offset = source.getinfo("safe/").header_offset + 30
    contents = archive.read_bytes()
    assert contents[offset:offset + 5] == b"safe/"
    archive.write_bytes(contents[:offset] + local_name + contents[offset + 5:])
    target = tmp_path / "output"
    with pytest.raises(manager.InstallError, match="local header"):
        manager.unzip(archive, target)
    assert not target.exists()
    assert not (tmp_path / "x").exists()


def test_bootstrap_rehashes_copied_controls_before_private_python_execution() -> None:
    # Static ordering only: native PowerShell/NTFS behavior remains a Windows gate.
    source = (ROOT / "installer/Install-Waveform.ps1").read_text(encoding="utf-8")
    copied = source.index("Copy-Item -LiteralPath $ManagerPath")
    invoked = source.index("& $Python -I -B", copied)
    for path, digest in (
        ("Join-Path $Candidate 'control\\manager.py'", "$Auth.manager_sha256"),
        ("Join-Path $Candidate 'control\\Install-Waveform.ps1'", "$Auth.bootstrap_sha256"),
        ("Join-Path $Root 'launch.ps1'", "$Auth.bootstrap_sha256"),
    ):
        admitted = source.index(f"Assert-Hash ({path}) {digest}", copied)
        assert copied < admitted < invoked


def test_roots_refuse_overlap_case_alias_checkout_and_symlinks(tmp_path: Path) -> None:
    for root, data in (
        (tmp_path / "app", tmp_path / "APP"),
        (tmp_path / "app", tmp_path / "app/data"),
    ):
        with pytest.raises(manager.InstallError):
            manager.validate_roots(root, data)
    real, linked = tmp_path / "real", tmp_path / "linked"
    real.mkdir()
    linked.symlink_to(real, target_is_directory=True)
    with pytest.raises(manager.InstallError, match="Link"):
        manager.safe_root(linked / "child")
    (real / ".git").write_text("gitdir: fixture")
    with pytest.raises(manager.InstallError, match="checkout"):
        manager.safe_root(real / "child")


def test_final_path_activation_and_read_only_check(prepared: dict[str, Any]) -> None:
    candidate = prepared["candidate"]
    original_python = candidate / "runtime/python/python.exe"
    before = manager.digest(original_python)
    result = manager.prepare(**prepared, execute=simulated_execute)
    assert result["active"] == "versions/" + candidate.name
    assert original_python.exists() and manager.digest(original_python) == before
    selection = manager.check(prepared["root"], execute=simulated_execute)
    assert selection["python"] == str(original_python)
    assert selection["redistribution_approved"] is False
    assert selection["native_windows_qualification"] == "not-run"
    root_files = {
        p: (p.read_bytes(), p.stat().st_mtime_ns)
        for p in prepared["root"].rglob("*")
        if p.is_file()
    }
    data = Path(selection["data_root"])
    user_file = data / "presets/Wstęga żółć.toml"
    user_file.write_text("user data sentinel", encoding="utf-8")
    manager.check(prepared["root"], execute=simulated_execute)
    assert user_file.read_text() == "user data sentinel"
    assert root_files == {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in root_files}
    assert all((data / name).is_dir() for name in manager.DATA_DIRS)
    with pytest.raises(manager.InstallError, match="active install"):
        manager.prepare(**prepared, execute=simulated_execute)
    assert user_file.read_text() == "user data sentinel"


@pytest.mark.parametrize(
    "stage",
    [
        "artifacts-verified",
        "python-verified",
        "before-offline-install",
        "before-data-create",
        "runtime-verified",
        "before-activation",
    ],
)
def test_interrupt_preserves_all_prior_files_and_never_activates(
    prepared: dict[str, Any],
    stage: str,
) -> None:
    sentinel = prepared["root"] / "unknown-user-file"
    sentinel.write_bytes(b"do not delete or overwrite")
    payload_hashes = {p: manager.digest(p) for p in prepared["payload"].iterdir()}

    def interrupted(checkpoint: str) -> None:
        if checkpoint == stage:
            raise KeyboardInterrupt("injected interruption")

    with pytest.raises(KeyboardInterrupt):
        manager.prepare(**prepared, execute=simulated_execute, checkpoint=interrupted)
    assert not (prepared["root"] / "installation.json").exists()
    assert sentinel.read_bytes() == b"do not delete or overwrite"
    assert payload_hashes == {p: manager.digest(p) for p in payload_hashes}
    assert (prepared["candidate"] / "runtime/python/python.exe").exists()


def test_capacity_and_hash_refusal_leave_data_absent(
    prepared: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = Path(manager.owner(prepared["root"])["data_root"])
    original = shutil.disk_usage
    monkeypatch.setattr(manager.shutil, "disk_usage", lambda p: original(p)._replace(free=100))
    with pytest.raises(manager.InstallError, match="capacity"):
        manager.prepare(**prepared, execute=simulated_execute)
    assert not data.exists()
    monkeypatch.setattr(manager.shutil, "disk_usage", original)
    artifact = next(prepared["payload"].iterdir())
    artifact.write_bytes(b"corrupt")
    with pytest.raises(manager.InstallError, match="checksum"):
        manager.prepare(**prepared, execute=simulated_execute)
    assert not data.exists()
    assert not (prepared["root"] / "installation.json").exists()


def test_authorization_is_fail_closed_and_never_upgrades_redistribution(
    prepared: dict[str, Any],
) -> None:
    auth_path = prepared["authorization_path"]
    auth = manager.read_json(auth_path)
    for field, value in (
        ("operator_approved", False),
        ("purpose", "public-distribution"),
        ("acknowledge_unqualified_native_runtime", False),
        ("reviewed_by", ""),
    ):
        write_json(auth_path, {**auth, field: value})
        with pytest.raises(manager.InstallError, match="authorization"):
            manager.authorize(prepared["manifest_path"], auth_path, manager.digest(auth_path))
    write_json(auth_path, auth)
    with pytest.raises(manager.InstallError, match="digest mismatch"):
        manager.authorize(prepared["manifest_path"], auth_path, "0" * 64)
    manifest, approved = manager.authorize(
        prepared["manifest_path"], auth_path, manager.digest(auth_path)
    )
    assert manifest["redistribution_approved"] is False
    assert approved["purpose"] == "internal-evaluation-only"


def test_injected_pyc_and_missing_lock_refused_without_repair(prepared: dict[str, Any]) -> None:
    manager.prepare(**prepared, execute=simulated_execute)
    cache = prepared["candidate"] / "runtime/python/__pycache__"
    cache.mkdir()
    (cache / "injected.cpython-312.pyc").write_bytes(b"not trusted")
    with pytest.raises(manager.InstallError, match="inventory"):
        manager.check(prepared["root"], execute=simulated_execute)
    lock = prepared["root"] / ".engine-lock"
    lock.unlink()
    with pytest.raises(FileNotFoundError), manager.lifetime(prepared["root"]):
        pytest.fail("must refuse missing lock")
    assert not lock.exists()


def test_bootstrap_member_identity_rechecked(prepared: dict[str, Any]) -> None:
    (prepared["candidate"] / "runtime/python/python.exe").write_bytes(b"unexpected bytes")
    with pytest.raises(manager.InstallError, match="Bootstrap member"):
        manager.prepare(**prepared, execute=simulated_execute)


def test_wrong_wheel_metadata_and_tags_refused(tmp_path: Path) -> None:
    path = tmp_path / "artifact.whl"
    wheel(path, "numpy", "2.5.3", tag="cp312-cp312-manylinux_2_28_x86_64")
    with pytest.raises(manager.InstallError, match="tags"):
        manager.wheel_identity(path, {"name": "numpy", "version": "2.5.3"})
    wheel(path, "other", "2.5.3")
    with pytest.raises(manager.InstallError, match="identity"):
        manager.wheel_identity(path, {"name": "numpy", "version": "2.5.3"})


def test_atomic_activation_never_clobbers(tmp_path: Path) -> None:
    path = tmp_path / "installation.json"
    manager.atomic_json(path, {"active": "first"})
    with pytest.raises(manager.InstallError):
        manager.atomic_json(path, {"active": "second"})
    assert manager.read_json(path) == {"active": "first"}


def test_cli_rejects_non_native_execution_without_writes(tmp_path: Path) -> None:
    import os

    if os.name == "nt":
        pytest.skip("Linux/WSL refusal fixture")
    root = tmp_path / "program"
    assert manager.main(["install", "--root", str(root)]) == 2
    assert not root.exists()


@pytest.mark.parametrize("change", ["missing", "extra", "requires"])
def test_closure_changes_fail_before_install(prepared: dict[str, Any], change: str) -> None:
    manifest_path = prepared["manifest_path"]
    manifest = manager.read_json(manifest_path)
    auth_path = prepared["authorization_path"]
    auth = manager.read_json(auth_path)
    if change == "missing":
        manifest["runtime_wheels"].pop()
    elif change == "extra":
        manifest["runtime_wheels"].append(manifest["runtime_wheels"][0])
    else:
        app = prepared["payload"] / auth["application_wheel"]["filename"]
        wheel(app, "ewp-waveform", "0.6.0", ["numpy==0.0.0"])
        auth["application_wheel"].update(pin(app))
    write_json(manifest_path, manifest)
    auth["manifest_sha256"] = manager.digest(manifest_path)
    write_json(auth_path, auth)
    prepared["authorization_sha256"] = manager.digest(auth_path)
    with pytest.raises(manager.InstallError, match="closure"):
        manager.prepare(**prepared, execute=simulated_execute)
    assert not (prepared["root"] / "installation.json").exists()
    assert not Path(manager.owner(prepared["root"])["data_root"]).exists()


def test_surviving_data_and_installed_sentinels_not_adopted(prepared: dict[str, Any]) -> None:
    data = Path(manager.owner(prepared["root"])["data_root"])
    data.mkdir()
    sentinels = []
    for name in manager.DATA_DIRS:
        (data / name).mkdir()
        sentinel = data / name / "unknown-user-bytes"
        sentinel.write_bytes(name.encode())
        sentinels.append((sentinel, manager.digest(sentinel)))
    with pytest.raises(manager.InstallError, match="adoption"):
        manager.prepare(**prepared, execute=simulated_execute)
    assert all(manager.digest(path) == expected for path, expected in sentinels)
    assert not (prepared["root"] / "installation.json").exists()


def test_data_marker_association_and_missing_directory_refused(prepared: dict[str, Any]) -> None:
    manager.prepare(**prepared, execute=simulated_execute)
    data = Path(manager.owner(prepared["root"])["data_root"])
    marker = manager.read_json(data / "owner.json")
    write_json(data / "owner.json", {**marker, "owner_sid": "other-owner"})
    with pytest.raises(manager.InstallError, match="Data ownership"):
        manager.check(prepared["root"], execute=simulated_execute)
    write_json(data / "owner.json", marker)
    (data / "settings").rmdir()
    with pytest.raises(manager.InstallError, match="Missing data directory"):
        manager.check(prepared["root"], execute=simulated_execute)
    assert not (data / "settings").exists()


def test_lifetime_is_exclusive_without_mutating_lock(prepared: dict[str, Any]) -> None:
    lock = prepared["root"] / ".engine-lock"
    before = lock.read_bytes(), lock.stat().st_mtime_ns
    with (
        manager.lifetime(prepared["root"]),
        pytest.raises((manager.InstallError, BlockingIOError)),
        manager.lifetime(prepared["root"]),
    ):
        pytest.fail("duplicate lifetime must not acquire")
    assert (lock.read_bytes(), lock.stat().st_mtime_ns) == before


def test_launch_keeps_waiting_on_interrupt_without_killing_gui(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    commands: list[list[str]] = []

    class Child:
        calls = 0

        def wait(self) -> int:
            self.calls += 1
            if self.calls == 1:
                raise KeyboardInterrupt
            return 0

    child = Child()

    def popen(command: list[str], **kwargs: Any) -> Child:
        commands.append(command)
        assert kwargs["cwd"] == str(tmp_path)
        return child

    monkeypatch.setattr(manager.subprocess, "Popen", popen)
    assert (
        manager.launch(
            {
                "python": "/private/python",
                "ffmpeg": "/private/ffmpeg",
                "ffprobe": "/private/ffprobe",
                "data_root": str(tmp_path),
            }
        )
        == 0
    )
    assert child.calls == 2
    assert commands[0][:5] == ["/private/python", "-I", "-B", "-m", "ewp_waveform.gui"]
    assert commands[0][-2:] == ["--data-root", str(tmp_path)]


def test_dependency_only_report_cannot_activate(prepared: dict[str, Any]) -> None:
    def incomplete(command: list[str], cwd: Path) -> str:
        return json.dumps({"ok": True, "scope": "mock dependency-only report"})

    with pytest.raises(manager.InstallError, match="full real setup smoke"):
        manager.prepare(**prepared, execute=incomplete)
    assert not (prepared["root"] / "installation.json").exists()
