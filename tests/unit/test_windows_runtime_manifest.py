"""Offline pin consistency only; not acquisition or native Windows qualification."""

from __future__ import annotations

import hashlib
import json
import re
import tomllib
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

import pytest
from packaging.markers import Marker
from packaging.tags import compatible_tags, cpython_tags
from packaging.utils import parse_wheel_filename

ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = ROOT / "installer" / "windows-runtime-manifest.json"
SHA256 = re.compile(r"[0-9a-f]{64}\Z")


@pytest.fixture
def manifest() -> dict[str, Any]:
    value: dict[str, Any] = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    return value


def _windows_environment() -> dict[str, str]:
    return {
        "implementation_name": "cpython",
        "implementation_version": "3.12.16",
        "os_name": "nt",
        "platform_machine": "AMD64",
        "platform_python_implementation": "CPython",
        "platform_release": "11",
        "platform_system": "Windows",
        "platform_version": "10.0",
        "python_full_version": "3.12.16",
        "python_version": "3.12",
        "sys_platform": "win32",
        "extra": "",
    }


def test_manifest_is_a_blocked_acquisition_draft(manifest: dict[str, Any]) -> None:
    assert manifest["schema_version"] == 1
    assert manifest["kind"] == "windows-runtime-acquisition-draft"
    assert manifest["status"] == "draft-not-approved-for-distribution"
    assert manifest["target"] == {
        "os": "Windows 11",
        "architecture": "x86_64",
        "python_implementation": "CPython",
        "python_version": "3.12",
        "wheel_platform": "win_amd64",
        "scope": "per-user",
        "default_root": "%LOCALAPPDATA%\\EwP\\Waveform",
    }
    assert manifest["native_windows_qualification"] == "not-run"
    assert manifest["redistribution_approved"] is False
    assert manifest["normal_launch_network_allowed"] is False
    assert manifest["lifecycle_implementation_included"] is False
    assert manifest["blockers"]
    assert manifest["application_wheel"]["sha256"] is None
    assert manifest["size_observations"]["installed_active_bytes"] is None
    assert manifest["size_observations"]["peak_install_bytes"] is None


def test_windows_wheel_closure_matches_uv_lock(manifest: dict[str, Any]) -> None:
    lock_path = ROOT / "uv.lock"
    lock = tomllib.loads(lock_path.read_text(encoding="utf-8"))
    assert manifest["lock"]["sha256"] == hashlib.sha256(lock_path.read_bytes()).hexdigest()
    assert lock["requires-python"] == "==3.12.*"
    packages = {package["name"]: package for package in lock["package"]}
    direct = {dependency["name"] for dependency in packages["ewp-waveform"]["dependencies"]}
    assert manifest["direct_pins"] == {
        name: packages[name]["version"] for name in sorted(direct)
    }
    expected: set[str] = set()
    pending = list(direct)
    environment = _windows_environment()
    while pending:
        name = pending.pop()
        if name in expected:
            continue
        expected.add(name)
        for dependency in packages[name].get("dependencies", []):
            marker = dependency.get("marker")
            if marker is None or Marker(marker).evaluate(environment):
                pending.append(dependency["name"])
    wheels = manifest["runtime_wheels"]
    assert len({wheel["name"] for wheel in wheels}) == len(wheels)
    assert {wheel["name"] for wheel in wheels} == expected
    supported_tags = set(cpython_tags((3, 12), ["cp312"], ["win_amd64"]))
    supported_tags.update(compatible_tags((3, 12), "cp312", ["win_amd64"]))
    for wheel in wheels:
        package = packages[wheel["name"]]
        assert wheel["version"] == package["version"]
        assert wheel["filename"] == unquote(urlsplit(wheel["url"]).path.rsplit("/", 1)[1])
        _, _, _, tags = parse_wheel_filename(wheel["filename"])
        assert tags & supported_tags, wheel["filename"]
        matching = [artifact for artifact in package["wheels"] if artifact["url"] == wheel["url"]]
        assert len(matching) == 1
        artifact = matching[0]
        assert artifact["hash"] == "sha256:" + wheel["sha256"]
        assert artifact["size"] == wheel["bytes"]
        assert wheel["dependencies"] == package.get("dependencies", [])
        assert wheel["verification"] == "downloaded-sha256-size-and-pypi-metadata-match"
        assert wheel["license_notices"]
        assert wheel["license_summary"]
        assert wheel["metadata_url"] == (
            f"https://pypi.org/pypi/{wheel['name']}/{wheel['version']}/json"
        )


def test_private_python_and_media_pins_are_explicit(manifest: dict[str, Any]) -> None:
    python = manifest["private_python"]
    assert python["version"] == "3.12.16"
    assert python["release_tag"] == "20261201"
    assert python["asset_id"] == 818490835
    assert python["filename"] == (
        "cpython-3.12.16+20261201-x86_64-pc-windows-msvc-install_only_stripped.tar.gz"
    )
    assert python["sha256"] == "952f83b16f7e8023bac5e1c48dba9e4c1b9a14d63341eb5433c05869093acb97"
    assert python["filename"] == unquote(urlsplit(python["url"]).path.rsplit("/", 1)[1])
    assert python["url"] == (
        "https://github.com/astral-sh/python-build-standalone/releases/download/20261201/"
        "cpython-3.12.16%2B20261201-x86_64-pc-windows-msvc-install_only_stripped.tar.gz"
    )
    assert python["bytes"] == 22379892
    assert python["verification"] == "downloaded-sha256-size-match-github-asset-metadata"
    assert python["license_notices"]
    media = manifest["media_runtime"]
    portable_path = ROOT / "src/ewp_waveform/ffmpeg/portable_ffmpeg_lock.json"
    portable = json.loads(portable_path.read_text(encoding="utf-8"))
    assert media["source_lock_sha256"] == hashlib.sha256(portable_path.read_bytes()).hexdigest()
    assert media["build_version"] == portable["build_version"]
    assert media["url"] == portable["url"]
    assert media["sha256"] == portable["sha256"]
    assert media["bytes"] == portable["archive_bytes"]
    assert media["filename"] == portable["archive_name"]
    assert media["bin_sha256"] == portable["bin_sha256"]
    assert {"ffmpeg.exe", "ffprobe.exe"} <= media["bin_sha256"].keys()
    assert media["verification"] == "github-asset-metadata-matches-existing-lock-no-redownload"
    assert media["binary_license_readback"] == "not-run"
    assert media["cpu_required_encoders"] == ["prores_ks", "ffv1"]
    assert media["gpu_qualification_required"] is False


def test_digest_shapes_and_size_accounting(manifest: dict[str, Any]) -> None:
    def walk(value: Any) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                if key == "sha256" or key.endswith("_sha256"):
                    if isinstance(child, dict):
                        assert child
                        assert all(SHA256.fullmatch(digest) for digest in child.values())
                    elif child is not None:
                        assert isinstance(child, str) and SHA256.fullmatch(child), key
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)

    walk(manifest)
    wheels = manifest["runtime_wheels"]
    assert all(type(wheel["bytes"]) is int and wheel["bytes"] > 0 for wheel in wheels)
    sizes = manifest["size_observations"]
    assert sizes["wheel_download_bytes"] == sum(wheel["bytes"] for wheel in wheels)
    assert sizes["selected_dependency_download_bytes"] == (
        sizes["wheel_download_bytes"]
        + manifest["private_python"]["bytes"]
        + manifest["media_runtime"]["bytes"]
    )
    assert sizes["selected_dependency_download_bytes"] == 125313239
