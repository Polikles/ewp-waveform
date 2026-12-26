"""Windows desktop file names only. No shell, browser file inputs or audio streams."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

from ewp_waveform.config.filenames import validate_windows_path

# Static script. No user-supplied path, title or PowerShell source is interpolated.
_DIALOG = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
Add-Type -AssemblyName System.Windows.Forms
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class WaveformDpi {
    [DllImport("user32.dll")]
    public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr context);
}
'@
[void][WaveformDpi]::SetThreadDpiAwarenessContext([IntPtr](-4))
[System.Windows.Forms.Application]::EnableVisualStyles()
$owner = New-Object System.Windows.Forms.Form
$owner.ShowInTaskbar = $false
$owner.TopMost = $true
$owner.StartPosition = 'CenterScreen'
$owner.Opacity = 0
$owner.Text = 'EwP Waveform'
$folder = $env:EWP_PICK_FOLDER -eq '1'
$dialog = if ($folder) {
    New-Object System.Windows.Forms.FolderBrowserDialog
} else {
    New-Object System.Windows.Forms.OpenFileDialog
}
try {
    if ($folder) {
        $dialog.Description = 'EwP Waveform'
        $dialog.ShowNewFolderButton = $true
    } else {
        $dialog.Title = 'EwP Waveform'
        $dialog.Filter = 'Audio (*.wav, *.mp3)|*.wav;*.mp3|WAV (*.wav)|*.wav|MP3 (*.mp3)|*.mp3'
        $dialog.Multiselect = $env:EWP_PICK_MULTIPLE -eq '1'
        $dialog.CheckFileExists = $true
        $dialog.RestoreDirectory = $true
    }
    $owner.Show()
    $owner.Activate()
    if ($dialog.ShowDialog($owner) -eq [System.Windows.Forms.DialogResult]::OK) {
        if ($folder) {
            [Console]::Out.Write((ConvertTo-Json -InputObject @($dialog.SelectedPath) -Compress))
        } else {
            [Console]::Out.Write((ConvertTo-Json -InputObject @($dialog.FileNames) -Compress))
        }
    } else {
        [Console]::Out.Write('[]')
    }
} finally {
    $dialog.Dispose()
    $owner.Dispose()
}
"""


def _parse_selection(output: str, multiple: bool, *, folder: bool = False) -> list[str]:
    names = json.loads(output)
    if not isinstance(names, list) or (not multiple and len(names) > 1):
        raise ValueError("invalid picker response")
    for name in names:
        if not isinstance(name, str) or (
            not folder and not name.lower().endswith((".wav", ".mp3"))
        ):
            raise ValueError("select WAV or MP3 files")
        validate_windows_path(name)
    return names


def pick_audio(
    *, multiple: bool, cancelled: Callable[[], bool] | None = None, folder: bool = False,
) -> list[str]:
    """Cancel returns an empty list. The local browser picker remains available."""
    if sys.platform != "win32":
        raise RuntimeError("native Windows dialog unavailable")
    executable = Path(os.environ["SYSTEMROOT"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    try:
        with subprocess.Popen(
            [str(executable), "-NoProfile", "-NonInteractive", "-STA", "-Command", _DIALOG],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            encoding="utf-8", creationflags=subprocess.CREATE_NO_WINDOW,
            env={**os.environ, "EWP_PICK_MULTIPLE": "1" if multiple else "0",
                 "EWP_PICK_FOLDER": "1" if folder else "0"},
        ) as process:
            deadline = time.monotonic() + 600
            try:
                while True:
                    try:
                        output, _ = process.communicate(timeout=0.25)
                        break
                    except subprocess.TimeoutExpired:
                        if cancelled is not None and cancelled():
                            return []
                        if time.monotonic() >= deadline:
                            raise
            finally:
                if process.poll() is None:
                    process.kill()  # Only the dialog child owned by this request.
                    process.communicate()
            if process.returncode:
                raise ValueError("dialog exited unsuccessfully")
            return _parse_selection(output, multiple, folder=folder)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise RuntimeError("Windows selection unavailable. Use the local file list.") from exc
