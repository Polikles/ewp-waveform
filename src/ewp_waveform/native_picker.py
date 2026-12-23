"""Windows desktop file names only. No shell, browser file inputs or audio streams."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from ewp_waveform.config.filenames import validate_windows_path

# Static script. No user-supplied path, title or PowerShell source is interpolated.
_DIALOG = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
Add-Type -AssemblyName System.Windows.Forms
[System.Windows.Forms.Application]::EnableVisualStyles()
$dialog = New-Object System.Windows.Forms.OpenFileDialog
try {
    $dialog.Title = 'EwP Waveform'
    $dialog.Filter = 'Audio (*.wav, *.mp3)|*.wav;*.mp3|WAV (*.wav)|*.wav|MP3 (*.mp3)|*.mp3'
    $dialog.Multiselect = $env:EWP_PICK_MULTIPLE -eq '1'
    $dialog.CheckFileExists = $true
    $dialog.RestoreDirectory = $true
    if ($dialog.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {
        [Console]::Out.Write((ConvertTo-Json -InputObject @($dialog.FileNames) -Compress))
    } else {
        [Console]::Out.Write('[]')
    }
} finally {
    $dialog.Dispose()
}
"""


def _parse_selection(output: str, multiple: bool) -> list[str]:
    names = json.loads(output)
    if not isinstance(names, list) or (not multiple and len(names) > 1):
        raise ValueError("invalid picker response")
    for name in names:
        if not isinstance(name, str) or not name.lower().endswith((".wav", ".mp3")):
            raise ValueError("select WAV or MP3 files")
        validate_windows_path(name)
    return names


def pick_audio(*, multiple: bool) -> list[str]:
    """Cancel returns an empty list. The local browser picker remains available."""
    if sys.platform != "win32":
        raise RuntimeError("native Windows dialog unavailable")
    executable = Path(os.environ["SYSTEMROOT"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    try:
        result = subprocess.run(
            [str(executable), "-NoProfile", "-NonInteractive", "-STA", "-Command", _DIALOG],
            stdin=subprocess.DEVNULL, capture_output=True, check=True, timeout=600,
            encoding="utf-8", creationflags=subprocess.CREATE_NO_WINDOW,
            env={**os.environ, "EWP_PICK_MULTIPLE": "1" if multiple else "0"},
        )
        return _parse_selection(result.stdout, multiple)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise RuntimeError("Windows selection unavailable. Use the local file list.") from exc
