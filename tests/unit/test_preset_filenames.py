"""Portable filename policy and byte/semantic identity, without a preset editor."""

from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from ewp_waveform.config.filenames import (
    collision_key,
    copy_preset_exclusive,
    no_link_components,
    readable_component,
    suggested_name,
    utf16_length,
    validate_windows_component,
    validate_windows_path,
)
from ewp_waveform.config.load import list_presets, load_preset
from ewp_waveform.identity import render_signature, sha256_file


@pytest.mark.parametrize("label,expected", [
    ("Wstęga żółć - Łódź", "Wstęga żółć - Łódź"),
    ("Iuris Refined Ribbon", "Iuris Refined Ribbon"),
    ("CON", "_CON"), ("con.txt", "_con.txt"), ("COM¹", "_COM¹"),
    ("LPT².TOML", "_LPT².TOML"), ("CONIN$", "_CONIN$"), ("conout$", "_conout$"),
    ("A:B", "A%u003AB"), ("Mix/soft", "Mix%u002Fsoft"),
    ("A%u003AB", "A%u0025u003AB"), ("x.  ", "x%u002E%u0020%u0020"),
    ("a\n\x00", "a%u000A%u0000"), ("o\u0301", "ó"),
    ('<>:"/\\|?*', '%u003C%u003E%u003A%u0022%u002F%u005C%u007C%u003F%u002A'),
])
def test_readable_new_components(label: str, expected: str) -> None:
    assert readable_component(label) == expected
    validate_windows_component(expected)


@pytest.mark.parametrize("value", ["", ".", ".."])
def test_ambiguous_labels_require_an_explicit_name(value: str) -> None:
    with pytest.raises(ValueError):
        readable_component(value)


@pytest.mark.parametrize("value", [
    "CON", "con.TOML", "NUL.wav", "LPT9", "com³.x", "CONIN$", "CONOUT$.x",
    "folder.", "folder ", "a:b", "a/b", "a\\b", "..", ".", "", "x\x00", "x\t",
])
def test_exact_components_are_refused_not_repaired(value: str) -> None:
    with pytest.raises(ValueError):
        validate_windows_component(value)


@pytest.mark.parametrize("value", [
    r"C:\presets\..\elsewhere", r"C:\presets\.\name", r"C:\presets\A:B.toml",
    r"C:\presets\NUL.toml", "C:\\presets\\name. ", r"C:relative\file",
    r"\\server\share\file", r"\\?\C:\file", r"C:\presets\\file",
])
def test_windows_exact_path_admission(value: str) -> None:
    with pytest.raises(ValueError):
        validate_windows_path(value)


def test_unicode_path_preserved_and_length_bounded(tmp_path: Path) -> None:
    path = "C:\\Dane żółć\\Wstęga - Łódź.toml"
    validate_windows_path(path)
    assert path == "C:\\Dane żółć\\Wstęga - Łódź.toml"
    assert collision_key("O\u0301.TOML") == collision_key("ó.toml. ")
    assert collision_key("Preset") == collision_key("preset")
    name = suggested_name(tmp_path, "Łódź 😀" * 100, suffix=".toml", max_units=90)
    assert name.startswith("Łódź 😀") and " -- " in name
    assert utf16_length(name) <= 90
    assert utf16_length(str(tmp_path / name)) <= 240
    assert suggested_name(tmp_path, "Ó" * 200) == suggested_name(tmp_path, "O\u0301" * 200)
    assert collision_key(suggested_name(tmp_path, "Preset" * 100)) == collision_key(
        suggested_name(tmp_path, "PRESET" * 100)
    )
    with pytest.raises(ValueError, match="absolute parent"):
        suggested_name(Path("relative"), "hello")
    with pytest.raises(ValueError, match="too deep"):
        suggested_name(Path("/" + "a" * 230), "hello", suffix=".toml")
    with pytest.raises(ValueError, match="240"):
        validate_windows_path("C:\\" + "a" * 238)


def test_copy_collision_unmanaged_names_and_no_overwrite(tmp_path: Path) -> None:
    source = list_presets()[0][1]
    parent = tmp_path / "presets"
    parent.mkdir()
    existing = parent / "PRESET.TOML"
    existing.write_bytes(b"unmanaged sentinel")
    first = copy_preset_exclusive(source, parent, "preset")
    second = copy_preset_exclusive(source, parent, "Preset")
    assert first.name == "preset -- 2.toml"
    assert second.name == "Preset -- 3.toml"
    assert existing.read_bytes() == b"unmanaged sentinel"
    assert first.read_bytes() == second.read_bytes() == source.read_bytes()
    accent = copy_preset_exclusive(source, parent, "ó")
    decomposed = copy_preset_exclusive(source, parent, "o\u0301")
    assert accent.name == "ó.toml" and decomposed.name == "ó -- 2.toml"
    literal = copy_preset_exclusive(source, parent, "_CON")
    device = copy_preset_exclusive(source, parent, "CON")
    assert literal.name == "_CON.toml" and device.name == "_CON -- 2.toml"
    assert not list(parent.glob(".waveform*"))


def test_all_builtin_copies_preserve_bytes_effective_config_and_signature(tmp_path: Path) -> None:
    # Frozen ca1c42e baseline, source_sha256='abc', fps=60, no overrides.
    golden = json.loads((Path(__file__).parents[1] / "fixtures/preset_identity_ca1c42e.json")
                        .read_text("utf-8"))
    reference = json.loads((Path(__file__).parents[1] / "fixtures/preset_identity_reference.json")
                           .read_text("utf-8"))
    assert set(reference).isdisjoint(golden)
    golden.update(reference)
    assert {name for name, _ in list_presets()} == set(golden)
    for index, (selector, source) in enumerate(list_presets()):
        before = source.read_bytes()
        copied = copy_preset_exclusive(source, tmp_path, f"Wstęga żółć - Łódź {index}")
        original = load_preset(selector)
        loaded = load_preset(str(copied))
        assert source.read_bytes() == copied.read_bytes() == before
        assert loaded.model_dump(mode="json") == original.model_dump(mode="json")
        assert sha256_file(source) == golden[selector]["sha256"]
        assert render_signature(source_sha256="abc", preset=loaded, fps=60.0) == (
            golden[selector]["signature"]
        )
        assert render_signature(source_sha256="abc", preset=loaded, fps=60.0) == render_signature(
            source_sha256="abc", preset=original, fps=60.0,
        )


def test_link_and_busy_lock_refusal(tmp_path: Path) -> None:
    source = list_presets()[0][1]
    parent = tmp_path / "linked"
    parent.symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(ValueError, match="symlink"):
        copy_preset_exclusive(source, parent, "new")
    with pytest.raises(ValueError, match="symlink"):
        no_link_components(parent / "missing")
    lock = tmp_path / ".waveform-filenames.lock"
    lock.write_bytes(b"another writer")
    with pytest.raises(FileExistsError):
        copy_preset_exclusive(source, tmp_path, "new")
    assert lock.read_bytes() == b"another writer"
    assert not (tmp_path / "new.toml").exists()


def test_exclusive_publication_rejects_raced_destination(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = list_presets()[0][1]
    original_link = os.link

    def raced_link(temporary: Path, destination: Path) -> None:
        destination.write_bytes(b"raced unmanaged sentinel")
        original_link(temporary, destination)

    monkeypatch.setattr(os, "link", raced_link)
    with pytest.raises(FileExistsError):
        copy_preset_exclusive(source, tmp_path, "New preset")
    assert (tmp_path / "New preset.toml").read_bytes() == b"raced unmanaged sentinel"
    assert not list(tmp_path.glob(".waveform*"))


def test_concurrent_copies_never_overwrite(tmp_path: Path) -> None:
    source = list_presets()[0][1]

    def copy(_: int) -> Path | None:
        try:
            return copy_preset_exclusive(source, tmp_path, "Wstęga Łódź")
        except FileExistsError:
            return None  # Explicit busy admission; no implicit retry/overwrite.

    with ThreadPoolExecutor(max_workers=8) as pool:
        copied = [p for p in pool.map(copy, range(16)) if p is not None]
    assert copied and len(copied) == len(set(copied))
    assert all(path.read_bytes() == source.read_bytes() for path in copied)
    assert len({collision_key(p.name) for p in copied}) == len(copied)
