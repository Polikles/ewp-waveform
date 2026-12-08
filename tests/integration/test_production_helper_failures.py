"""Real helper subprocess fault scope; synthetic CPU assets only."""

from __future__ import annotations

import argparse
import errno
import json
from pathlib import Path
from typing import Any

import pytest

from ewp_waveform.application import production_render as production
from ewp_waveform.application.portable_experiments_process import run_command
from tests.integration.test_production_queue import frozen_tree, queue_argv
from tests.integration.test_production_render_cli import write_mono


def _explicit_argv(tmp_path: Path, selections: list[tuple[Path, str]]) -> list[str]:
    # Reuse the standard test's prepared runtime, limits and fresh roots, but
    # replace its legacy selections with the explicit paired input form.
    return [
        *(arg for source, preset in selections for arg in ("--job", str(source), preset)),
        *queue_argv(tmp_path, [source for source, _ in selections])[2 * len(selections) :],
    ]


@pytest.mark.parametrize("site", ["settings", "publication-readback"])
@pytest.mark.parametrize("error_number", [errno.EIO, errno.ENOSPC])
def test_real_child_storage_fault_stops_dispatch_and_preserves_prior_publication(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    site: str,
    error_number: int,
) -> None:
    sources = [tmp_path / f"speaker {i}/same name.wav" for i in range(3)]
    for i, source in enumerate(sources):
        source.parent.mkdir()
        write_mono(source, frequency=330 + 110 * i)
    before = [(p.read_bytes(), p.stat().st_mtime_ns) for p in sources]
    selections = list(
        zip(
            sources,
            ["iuris-ribbon-refined", "iuris-moving-mouth", "iuris-ribbon-refined"],
            strict=True,
        )
    )
    real_run, real_render = run_command, production._render_one
    held: dict[Path, tuple[dict[str, Any], int]] = {}
    first_media, first_logs = tmp_path / "batch/tracks/01", tmp_path / "evidence/01"
    injected: list[Path] = []

    def render(args: argparse.Namespace, source: Path, media: Path, evidence: Path) -> None:
        if held:
            assert frozen_tree(first_media, first_logs) == held
        try:
            real_render(args, source, media, evidence)
        finally:
            if source == sources[0]:
                held.update(frozen_tree(first_media, first_logs))
                assert held and (first_logs / "publication.json").is_file()
            else:
                assert frozen_tree(first_media, first_logs) == held

    def run(argv: list[str], folder: Path, **kwargs: Any) -> dict[str, Any]:
        if folder == tmp_path / "evidence/02" / site:
            injected.append(folder)
            # The supervisor, interpreter, helper main(), file reads/hashes and
            # error transport are real. Only one child-local storage operation
            # is replaced; no production test hook or global host fault is used.
            condition = "True" if site == "settings" else "path.suffix == '.mov'"
            code = (
                "import sys\n"
                "from ewp_waveform.application import production_render as p\n"
                "real_identity = p.identity\n"
                "def fail(path):\n"
                f"    if {condition}:\n"
                f"        raise OSError({error_number}, 'controlled child-side storage failure')\n"
                "    return real_identity(path)\n"
                "p.identity = fail\n"
                "raise SystemExit(p.main(sys.argv[1:]))\n"
            )
            record = real_run(
                [argv[0], "-c", code, *argv[argv.index("-m") + 2 :]], folder, **kwargs
            )
            assert record["shutdown_verified"] is True
            assert record["returncode"] != 0
            assert "controlled child-side storage failure" in record["stderr"]
            return record
        return real_run(argv, folder, **kwargs)

    monkeypatch.setattr(production, "run_command", run)
    monkeypatch.setattr(production, "_render_one", render)
    assert production.main(_explicit_argv(tmp_path, selections)) == 6
    assert injected == [tmp_path / "evidence/02" / site]
    assert "1 succeeded, 1 failed, 1 not attempted" in capsys.readouterr().out
    assert held == frozen_tree(first_media, first_logs)
    assert not (tmp_path / "batch/tracks/03").exists()
    assert not (tmp_path / "evidence/03").exists()
    assert not (tmp_path / "evidence/02/publication.json").exists()
    assert (tmp_path / "evidence/02/failure.json").is_file()
    assert before == [(p.read_bytes(), p.stat().st_mtime_ns) for p in sources]
    # A readback fault retains the already rendered second asset for inspection;
    # it neither publishes a success receipt nor deletes completed output bytes.
    assert len(list((tmp_path / "batch").rglob("*.mov"))) == (
        2 if site == "publication-readback" else 1
    )


@pytest.mark.parametrize("malformed", [False, True])
def test_real_selection_refusal_is_local_and_later_distinct_style_completes(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    malformed: bool,
) -> None:
    source = tmp_path / "synthetic mono.wav"
    write_mono(source, frequency=440)
    preset = "no-such-visual-preset"
    if malformed:
        path = tmp_path / "malformed preset.toml"
        path.write_text("schema_version = [broken TOML", encoding="utf-8")
        preset = str(path)
    before = source.read_bytes(), source.stat().st_mtime_ns
    selections = [
        (source, "iuris-ribbon-refined"),
        (source, preset),
        (source, "iuris-moving-mouth"),
    ]
    assert production.main(_explicit_argv(tmp_path, selections)) == 6
    assert "2 succeeded, 1 failed, 0 not attempted" in capsys.readouterr().out
    for slot, intended in (("01", "iuris-ribbon-refined"), ("03", "iuris-moving-mouth")):
        summary = json.loads((tmp_path / "evidence" / slot / "publication.json").read_text())
        assert summary["preset"]["name"] == intended
        assert Path(summary["output"]["path"]).is_file()
    refusal = json.loads((tmp_path / "evidence/02/settings/result.json").read_text())
    assert refusal["shutdown_verified"] is True and refusal["returncode"] != 0
    assert not (tmp_path / "evidence/02/publication.json").exists()
    assert before == (source.read_bytes(), source.stat().st_mtime_ns)
