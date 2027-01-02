"""Installed GUI suggestions are adapter-only; custom paths remain literal."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from threading import Thread
from types import SimpleNamespace
from typing import Any
from urllib.parse import quote

import pytest

from ewp_waveform import gui
from ewp_waveform.application.local_gui import LocalGUIController
from tests.unit.test_local_gui import payload
from tests.unit.test_local_gui_http import request


def data_root(tmp_path: Path) -> Path:
    root = tmp_path / "Dane Łódź"
    (root / "output").mkdir(parents=True)
    return root


def test_suggestion_is_fresh_uncreated_unicode_child(tmp_path: Path) -> None:
    root = data_root(tmp_path)
    controller = LocalGUIController(data_root=root)
    first = controller.output_suggestion()
    second = controller.output_suggestion()
    assert first["output_parent"] == str(root / "output")
    assert first["output_root"] != second["output_root"]
    assert "iuris-ribbon-refined + iuris-moving-mouth" in Path(first["output_root"]).name
    for suggestion in (first, second):
        path = Path(suggestion["output_root"])
        assert path.parent == root / "output" and not path.exists()
    assert list((root / "output").iterdir()) == []
    assert controller.snapshot()["output_root"] == ""
    controller.close_admission()


def test_suggestion_retries_conservative_case_collision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = data_root(tmp_path)
    ids = iter([SimpleNamespace(hex="a" * 32), SimpleNamespace(hex="b" * 32)])
    monkeypatch.setattr("ewp_waveform.application.local_gui.uuid4", lambda: next(ids))
    existing = root / "output" / ("IURIS-RIBBON-REFINED + IURIS-MOVING-MOUTH -- " + "A" * 12)
    existing.mkdir()
    controller = LocalGUIController(data_root=root)
    assert Path(controller.output_suggestion()["output_root"]).name.endswith("b" * 12)
    assert list(existing.iterdir()) == []
    controller.close_admission()


def test_checkout_no_default_and_no_implicit_creation(tmp_path: Path) -> None:
    assert LocalGUIController().output_suggestion() == {"output_parent": "", "output_root": ""}
    with pytest.raises(ValueError, match="existing"):
        LocalGUIController(data_root=tmp_path / "missing")
    assert list(tmp_path.iterdir()) == []
    root = data_root(tmp_path)
    linked = tmp_path / "linked"
    linked.symlink_to(root, target_is_directory=True)
    with pytest.raises(ValueError, match="symlink"):
        LocalGUIController(data_root=linked)


def test_default_failure_does_not_fall_back(tmp_path: Path) -> None:
    root = data_root(tmp_path)
    controller = LocalGUIController(data_root=root)
    (root / "output").rmdir()
    with pytest.raises(ValueError, match="no fallback"):
        controller.output_suggestion()
    assert not (root / "output").exists()
    controller.close_admission()


def test_default_then_custom_exact_root_real_queue(tmp_path: Path) -> None:
    root = data_root(tmp_path)
    controller = LocalGUIController(data_root=root)
    default = controller.output_suggestion()["output_root"]
    selected = payload(tmp_path)
    selected["output_root"] = default
    controller.start(selected)
    controller.wait(10)
    assert Path(default).is_dir()  # Production alone claims the child exclusively.
    assert [job["state"] for job in controller.snapshot()["jobs"]] == ["FAILED", "FAILED"]
    trailing = "" if sys.platform == "win32" else " "
    custom = tmp_path / (" Własny żółć" + trailing) / (" dokładny wynik" + trailing)
    selected["output_root"] = str(custom)
    accepted = controller.start(selected)
    controller.wait(10)
    assert accepted["output_root"] == str(custom) and custom.is_dir()
    assert len(list((root / "output").iterdir())) == 1
    assert controller.output_suggestion()["output_root"] != default
    with pytest.raises(FileExistsError):
        controller.start(selected)
    controller.close_admission()


@pytest.mark.parametrize("part", ["../escape", "a/../escape", "./fresh", "a//fresh"])
def test_explicit_paths_refused_without_normalization(tmp_path: Path, part: str) -> None:
    selected = payload(tmp_path)
    selected["output_root"] = str(tmp_path) + "/" + part
    with pytest.raises(ValueError, match="normalization"):
        LocalGUIController().start(selected)
    assert list(tmp_path.iterdir()) == []


def test_trusted_http_suggestion_and_no_root_override(tmp_path: Path) -> None:
    root = data_root(tmp_path)
    controller = LocalGUIController(data_root=root)
    server = gui.create_server(controller, port=0)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        assert request(server, "/api/output-suggestion", auth=False)[0] == 403
        status, _, body = request(server, "/api/output-suggestion")
        assert status == 200 and Path(json.loads(body)["output_root"]).parent == root / "output"
        assert request(server, "/api/output-suggestion?data_root=" + quote(str(tmp_path)))[0] == 400
        assert request(server, "/api/output-suggestion?first=untrusted-path.toml")[0] == 400
        assert request(server, "/api/output-suggestion?first=x&first=y")[0] == 400
        selected = payload(tmp_path)
        selected["data_root"] = str(tmp_path)
        assert request(server, "/api/start", method="POST", body=json.dumps(selected).encode(),
                       headers={"Content-Type": "application/json"})[0] == 400
        assert list((root / "output").iterdir()) == []
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)


def test_trusted_launch_option_reaches_controller(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = data_root(tmp_path)
    captured: list[dict[str, str]] = []

    def serve(server: gui.LocalGUIServer, *args: Any, **kwargs: Any) -> None:
        captured.append(server.controller.output_suggestion())
        raise KeyboardInterrupt

    monkeypatch.setattr(gui.LocalGUIServer, "serve_forever", serve)
    assert gui.main(["--data-root", str(root), "--port", "0", "--no-browser"]) == 0
    assert captured[0]["output_parent"] == str(root / "output")
    assert list((root / "output").iterdir()) == []


def test_raced_queue_root_is_never_reused_or_relocated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from ewp_waveform.application import production_render as production

    root = data_root(tmp_path)
    controller = LocalGUIController(data_root=root)
    selected = payload(tmp_path)
    destination = Path(controller.output_suggestion()["output_root"])
    selected["output_root"] = str(destination)
    original_run = production.run_queue

    def raced_run(
        args: Any, jobs: list[production.RenderEntry], *,
        observer: production.Observer | None = None,
    ) -> int:
        destination.mkdir()
        (destination / "unmanaged").write_bytes(b"sentinel")
        return original_run(args, jobs, observer=observer)

    monkeypatch.setattr(production, "run_queue", raced_run)
    controller.start(selected)
    controller.wait(10)
    state = controller.snapshot()
    assert [job["state"] for job in state["jobs"]] == ["NOT_ATTEMPTED"] * 2
    assert state["output_root"] == str(destination)
    assert list(destination.iterdir()) == [destination / "unmanaged"]
    assert (destination / "unmanaged").read_bytes() == b"sentinel"
    assert list((root / "output").iterdir()) == [destination]
    controller.close_admission()
