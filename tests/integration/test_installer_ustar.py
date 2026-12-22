"""Verify the Windows bootstrap's USTAR handling with a tiny synthetic archive."""

import gzip
import os
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest

BOOTSTRAP = Path(__file__).resolve().parents[2] / "installer/Install-Waveform.ps1"


def member(name: bytes, suffix: bytes = b"", prefix: bytes = b"") -> bytes:
    header = bytearray(tarfile.TarInfo().tobuf(format=tarfile.USTAR_FORMAT))
    # The pinned CPython archive has leftover bytes after the first NUL.
    header[:100] = (name + suffix).ljust(100, b"\0")
    header[345:500] = prefix.ljust(155, b"\0")
    header[148:156] = b" " * 8
    header[148:156] = b"%06o\0 " % sum(header)
    return bytes(header)


@pytest.mark.parametrize("duplicate", [False, True])
def test_python_ustar_name_boundaries(tmp_path: Path, duplicate: bool) -> None:
    pwsh = shutil.which("pwsh")
    if not pwsh:
        pytest.skip("PowerShell Core required for bootstrap extraction")

    name = b"python/DLLs/_asyncio.pyd"
    records = [
        member(name, b"\0cio.pyd"),
        member(b"python.exe", prefix=b"python\0ignored"),
    ]
    if duplicate:
        records.append(member(name, b"\0different"))
    data = gzip.compress(b"".join(records) + bytes(1024))
    (tmp_path / "test.tar.gz").write_bytes(data)
    # Load only the production function definitions. Skip the install entry point.
    script = r"""
$ErrorActionPreference = 'Stop'
$tokens = $errors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile(
    $env:WAVEFORM_BOOTSTRAP_TEST, [ref]$tokens, [ref]$errors)
if ($errors) { throw $errors[0] }
foreach ($node in $ast.EndBlock.Statements) {
    if ($node -is [System.Management.Automation.Language.FunctionDefinitionAst]) {
        . ([scriptblock]::Create($node.Extent.Text))
    }
}
$fullName = 'b' * 100
$header = [Text.Encoding]::ASCII.GetBytes($fullName + 'next field')
if ((Tar-Text $header 0 100) -cne $fullName) { throw 'Full-width name truncated' }
$pin = @{
    archive_member_count = [int]$env:WAVEFORM_TEST_MEMBERS
    archive_expanded_regular_file_bytes = 0
    sha256 = Get-Sha "$PWD/test.tar.gz"
    bytes = (Get-Item -LiteralPath "$PWD/test.tar.gz").Length
}
Expand-VerifiedPython "$PWD/test.tar.gz" "$PWD/runtime" $pin
"""
    result = subprocess.run(
        [pwsh, "-NoProfile", "-NonInteractive", "-Command", script],
        cwd=tmp_path,
        env={
            **os.environ,
            "WAVEFORM_BOOTSTRAP_TEST": str(BOOTSTRAP),
            "WAVEFORM_TEST_MEMBERS": str(len(records)),
        },
        capture_output=True,
        timeout=30,
    )
    runtime = tmp_path / "runtime"
    if duplicate:
        assert result.returncode != 0 and b"Duplicate/case-colliding" in result.stderr
        assert not runtime.exists()
    else:
        assert result.returncode == 0, result.stderr
        assert (runtime / name.decode()).is_file()
        assert (runtime / "python/python.exe").is_file()
