"""Deliver one verified job to a shared, non-overwriting GUI batch folder."""

import json
import os
from pathlib import Path
from typing import Any

from ewp_waveform.application.portable_experiments_state import save
from ewp_waveform.application.results import result_payload_errors
from ewp_waveform.config.filenames import no_link_components


def deliver_job(media: Path, output: Path, summary: dict[str, Any]) -> None:
    """Keep immutable readback evidence. Only unlink this job's own staging names."""
    no_link_components(output)
    if not output.is_dir() or media.parent != output.parent / "tracks":
        raise ValueError("unexpected GUI batch directory")
    master = Path(summary["output"]["path"])
    result = Path(summary["result_json"])
    if (master.parent.parent != media / "output" or master.suffix != ".mov"
            or result.parent != master.parent or not result.name.endswith("_results.json")):
        raise ValueError("unexpected staged publication")
    no_link_components(result)
    payload = json.loads(result.read_bytes())
    published = output / f"{media.name} - {master.name}"
    receipt = output / (published.stem + "_results.json")
    if payload["outputs"][0]["path"] != str(master):
        raise ValueError("staged result does not match master")
    payload["outputs"][0]["path"] = str(published)
    if result_payload_errors(payload):
        raise ValueError("invalid batch result")
    links = [("output", master, published)]
    if "preview" in summary:
        preview = Path(summary["preview"]["path"])
        if preview != media / "previews" / master.with_suffix(".mp4").name:
            raise ValueError("unexpected staged preview")
        links.append(("preview", preview, published.with_suffix(".mp4")))
    for key, source, target in links:
        no_link_components(source)
        if not source.is_file() or source.stat().st_size != summary[key]["bytes"]:
            raise ValueError("verified media unavailable")
        if target.exists() or target.is_symlink():
            raise FileExistsError(target)
    if receipt.exists() or receipt.is_symlink():
        raise FileExistsError(receipt)
    staged = media / "tmp" / "batch-result.json"
    no_link_components(staged)
    save(staged, payload)
    # Same-volume, exclusive directory entries. Never copy multi-GB media.
    # Keep the staging names on any interruption before the receipt commits.
    for key, source, target in links:
        os.link(source, target)
        no_link_components(target)
        if not target.samefile(source):
            raise ValueError("media link mismatch")
        summary[key].update(path=str(target), resolved=str(target.resolve(strict=True)))
    os.link(staged, receipt)
    if json.loads(receipt.read_bytes()) != payload:
        raise ValueError("batch result verification failed")
    summary["result_json"] = str(receipt)
    for _, source, target in links:
        if not target.samefile(source):
            raise ValueError("media changed before handoff")
        source.unlink()
    staged.unlink()
