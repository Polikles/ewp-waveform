#requires -Version 5.1
<#
.SYNOPSIS
First internal per-user Windows 11 x64 install, offline check and GUI launch.
.DESCRIPTION
No system Python, network requests, elevation, execution-policy changes or global
PATH changes. Install uses explicitly obtained exact local payloads only. Requires
an operator-reviewed internal evaluation receipt and its out-of-band SHA-256.
Redistribution/native qualification are NOT granted by that receipt.
#>
[CmdletBinding()]
param(
    [ValidateSet('Install','Check','Launch')][string]$Mode = $(if ([IO.Path]::GetFileName($PSCommandPath) -eq 'launch.ps1') { 'Launch' } else { 'Install' }),
    [string]$Root = $(if ([IO.Path]::GetFileName($PSCommandPath) -eq 'launch.ps1') { $PSScriptRoot } else { Join-Path $env:LOCALAPPDATA 'EwP\Waveform' }),
    [string]$DataRoot = (Join-Path $env:LOCALAPPDATA 'EwP\WaveformData'),
    [string]$PayloadDirectory,
    [string]$Authorization,
    [string]$AuthorizationSha256,
    [switch]$Consent
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$Magic = 'ewp-waveform-first-install-v1'
$HeldLock = $null

function Get-Sha([string]$Path) {
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}
function Read-Json([string]$Path) {
    return (Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json)
}
function Assert-Hash([string]$Path, [string]$Expected) {
    if ($Expected -cnotmatch '^[0-9a-f]{64}$' -or (Get-Sha $Path) -cne $Expected) {
        throw "Checksum mismatch: $Path"
    }
}
function Assert-NoReparse([string]$Path) {
    $Item = [IO.DirectoryInfo]::new($Path)
    while ($null -ne $Item) {
        if (Test-Path -LiteralPath $Item.FullName) {
            $Actual = Get-Item -LiteralPath $Item.FullName -Force
            if (($Actual.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
                throw "Reparse/junction ancestry refused: $($Item.FullName)"
            }
        }
        $Item = $Item.Parent
    }
}
function Assert-Component([string]$Name) {
    if (-not $Name -or $Name.Length -gt 255 -or $Name -in @('.','..') -or $Name -match '[<>:"/\\\\|?*\x00-\x1f]' -or
        $Name -match '[ .]$' -or
        $Name -match '^(?i:con|prn|aux|nul|com[1-9\u00b9\u00b2\u00b3]|lpt[1-9\u00b9\u00b2\u00b3]|conin\$|conout\$)(\.|$)') {
        throw "Unsafe Windows component: $Name"
    }
}
function Assert-Root([string]$Path) {
    if (-not [IO.Path]::IsPathRooted($Path) -or $Path.StartsWith('\\') -or
        $Path -cne [IO.Path]::GetFullPath($Path) -or
        $Path.TrimEnd('\') -eq [IO.Path]::GetPathRoot($Path).TrimEnd('\') -or
        $Path.TrimEnd('\') -eq $env:USERPROFILE.TrimEnd('\')) {
        throw "Choose a literal dedicated absolute local root: $Path"
    }
    foreach ($Part in $Path.Substring(3).Split('\')) { Assert-Component $Part }
    Assert-NoReparse $Path
    $Drive = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($Path))
    if ($Drive.DriveType -ne [IO.DriveType]::Fixed) { throw 'Only fixed local volumes are supported' }
    $Item = [IO.DirectoryInfo]::new($Path)
    while ($null -ne $Item) {
        if (Test-Path -LiteralPath (Join-Path $Item.FullName '.git')) { throw 'Root inside checkout refused' }
        $Item = $Item.Parent
    }
}
function Assert-Owner([string]$Path, [string]$Sid) {
    $Acl = Get-Acl -LiteralPath $Path
    $Actual = $Acl.GetOwner([Security.Principal.SecurityIdentifier]).Value
    if ($Actual -cne $Sid) { throw "Directory must be owned by current standard user: $Path" }
}
function Write-NewJson([string]$Path, $Value) {
    $Bytes = [Text.UTF8Encoding]::new($false).GetBytes(($Value | ConvertTo-Json -Depth 20))
    $Stream = [IO.File]::Open($Path, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
    try { $Stream.Write($Bytes, 0, $Bytes.Length); $Stream.Flush($true) } finally { $Stream.Dispose() }
}
function Read-Exact([IO.Stream]$Stream, [int]$Count) {
    $Buffer = [byte[]]::new($Count)
    $Offset = 0
    while ($Offset -lt $Count) {
        $Read = $Stream.Read($Buffer, $Offset, $Count - $Offset)
        if ($Read -eq 0) { throw 'Truncated private Python tar archive' }
        $Offset += $Read
    }
    return ,$Buffer
}
function Tar-Text([byte[]]$Header, [int]$Offset, [int]$Count) {
    return [Text.Encoding]::ASCII.GetString($Header, $Offset, $Count).TrimEnd([char]0)
}
function Tar-Octal([byte[]]$Header, [int]$Offset, [int]$Count) {
    $Text = [Text.Encoding]::ASCII.GetString($Header, $Offset, $Count).Trim([char[]]@([char]0, [char]32))
    if ($Text -notmatch '^[0-7]+$') { throw 'Non-octal tar field refused' }
    return [Convert]::ToInt64($Text, 8)
}
function Expand-VerifiedPython([string]$Archive, [string]$Destination, $Pin) {
    # Two passes: validate EVERY member before any archive-derived writes.
    # The pinned archive is plain ustar regular files. PAX/GNU/link/special headers
    # are rejected, not delegated to an OS tar implementation.
    $ExpectedMembers = [int]$Pin.archive_member_count
    $ExpectedBytes = [long]$Pin.archive_expanded_regular_file_bytes
    # Keep one read-share-only handle across hashing and both passes. Windows
    # denies writes/deletion/replacement while these exact bytes are admitted.
    $LockedArchive = [IO.File]::Open($Archive, 'Open', 'Read', 'Read')
    try {
    $Hasher = [Security.Cryptography.SHA256]::Create()
    try {
        $Observed = [BitConverter]::ToString($Hasher.ComputeHash($LockedArchive)).Replace('-', '').ToLowerInvariant()
        if ($Observed -cne $Pin.sha256 -or $LockedArchive.Length -ne $Pin.bytes) { throw 'Locked Python archive identity mismatch' }
    } finally { $Hasher.Dispose() }
    for ($Pass = 0; $Pass -lt 2; $Pass++) {
        $LockedArchive.Position = 0
        $Gzip = [IO.Compression.GzipStream]::new($LockedArchive, [IO.Compression.CompressionMode]::Decompress, $true)
        $Members = 0; [long]$Expanded = 0
        $Names = [Collections.Generic.Dictionary[string,string]]::new([StringComparer]::OrdinalIgnoreCase)
        try {
            while ($true) {
                $Header = Read-Exact $Gzip 512
                $NonZero = $false
                foreach ($Byte in $Header) { if ($Byte -ne 0) { $NonZero = $true; break } }
                if (-not $NonZero) {
                    $End = Read-Exact $Gzip 512
                    foreach ($Byte in $End) { if ($Byte -ne 0) { throw 'Invalid tar end marker' } }
                    $Tail = [byte[]]::new(65536)
                    [long]$Padding = 0
                    while (($Read = $Gzip.Read($Tail, 0, $Tail.Length)) -gt 0) {
                        $Padding += $Read
                        if ($Padding -gt 1048576) { throw 'Excessive tar padding' }
                        for ($I = 0; $I -lt $Read; $I++) {
                            if ($Tail[$I] -ne 0) { throw 'Trailing tar payload refused' }
                        }
                    }
                    break
                }
                $StoredChecksum = Tar-Octal $Header 148 8
                [long]$Checksum = 0
                for ($I = 0; $I -lt 512; $I++) {
                    if ($I -ge 148 -and $I -lt 156) { $Checksum += 32 } else { $Checksum += $Header[$I] }
                }
                if ($Checksum -ne $StoredChecksum) { throw 'Tar header checksum mismatch' }
                if ((Tar-Text $Header 257 6) -notin @('ustar','ustar ')) { throw 'Only ustar archives supported' }
                $Type = $Header[156]
                if ($Type -ne 48 -and $Type -ne 0) { throw 'Only regular Python archive members supported' }
                $Name = Tar-Text $Header 0 100
                $Prefix = Tar-Text $Header 345 155
                if ($Prefix) { $Name = "$Prefix/$Name" }
                if ($Name.StartsWith('/') -or $Name.Contains('\')) { throw 'Absolute/backslash archive path' }
                $Parts = $Name.Split('/')
                if ($Parts[0] -cne 'python') { throw 'Unexpected Python archive root' }
                foreach ($Part in $Parts) { Assert-Component $Part }
                $Canonical = $Name.Normalize([Text.NormalizationForm]::FormC).ToUpperInvariant()
                if ($Names.ContainsKey($Canonical)) { throw 'Duplicate/case-colliding tar member' }
                # Also reject file/directory and differently-cased ancestor collisions.
                for ($I = 1; $I -le $Parts.Length; $I++) {
                    $Ancestor = [string]::Join('/', $Parts[0..($I-1)])
                    $Key = $Ancestor.Normalize([Text.NormalizationForm]::FormC).ToUpperInvariant()
                    $Value = if ($I -lt $Parts.Length) { "D:$Ancestor" } else { "F:$Ancestor" }
                    if ($Names.ContainsKey($Key) -and $Names[$Key] -cne $Value) { throw 'Tar ancestor collision' }
                    $Names[$Key] = $Value
                }
                [long]$Size = Tar-Octal $Header 124 12
                $Members++; $Expanded += $Size
                if ($Members -gt $ExpectedMembers -or $Expanded -gt $ExpectedBytes) { throw 'Python expansion budget exceeded' }
                $Target = Join-Path $Destination ($Name.Replace('/', '\'))
                if ($Target.Length -gt 240) { throw 'Private runtime path exceeds conservative 240 UTF-16 units' }
                $Output = $null
                if ($Pass -eq 1) {
                    Assert-NoReparse $Target
                    [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($Target)) | Out-Null
                    $Output = [IO.File]::Open($Target, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
                }
                try {
                    [long]$Remaining = $Size
                    while ($Remaining -gt 0) {
                        $Chunk = Read-Exact $Gzip ([int][Math]::Min(65536, $Remaining))
                        if ($null -ne $Output) { $Output.Write($Chunk, 0, $Chunk.Length) }
                        $Remaining -= $Chunk.Length
                    }
                } finally { if ($null -ne $Output) { $Output.Dispose() } }
                $Padding = [int]((512 - ($Size % 512)) % 512)
                if ($Padding -gt 0) { $null = Read-Exact $Gzip $Padding }
            }
            if ($Members -ne $ExpectedMembers -or $Expanded -ne $ExpectedBytes) { throw 'Python member inventory mismatch' }
        } finally { $Gzip.Dispose() }
    }
    } finally { $LockedArchive.Dispose() }
}

try {
    if ([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT -or
        [Environment]::OSVersion.Version.Build -lt 22000 -or
        -not [Environment]::Is64BitOperatingSystem -or -not [Environment]::Is64BitProcess -or
        [Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne [Runtime.InteropServices.Architecture]::X64 -or
        $env:PROCESSOR_ARCHITECTURE -cne 'AMD64') { throw 'Native Windows 11 x64 required' }
    $Identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $Sid = $Identity.User.Value
    $Principal = [Security.Principal.WindowsPrincipal]::new($Identity)
    if ($Principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'Run as a standard user, not an elevated administrator'
    }
    Assert-Root $Root
    if ($Mode -eq 'Install') {
        if (-not $Consent -or -not $PayloadDirectory -or -not $Authorization -or -not $AuthorizationSha256) {
            throw 'Install requires -Consent -PayloadDirectory -Authorization -AuthorizationSha256'
        }
        Assert-Root $DataRoot
        if ($Root.Equals($DataRoot, [StringComparison]::OrdinalIgnoreCase) -or
            $Root.StartsWith($DataRoot + '\', [StringComparison]::OrdinalIgnoreCase) -or
            $DataRoot.StartsWith($Root + '\', [StringComparison]::OrdinalIgnoreCase)) { throw 'Overlapping roots refused' }
        # Never adopt even an empty pre-existing root. Interrupted attempts remain
        # untouched for inspection; explicitly choose fresh roots for another try.
        if ((Test-Path -LiteralPath $Root) -or (Test-Path -LiteralPath $DataRoot)) {
            throw 'Existing installation/data root refused; no update/adoption/repair support'
        }
        Assert-NoReparse $Authorization
        Assert-Hash $Authorization $AuthorizationSha256
        $Auth = Read-Json $Authorization
        if ($Auth.kind -cne 'waveform-internal-evaluation-v1' -or
            $Auth.operator_approved -isnot [bool] -or $Auth.operator_approved -ne $true -or
            $Auth.purpose -cne 'internal-evaluation-only' -or
            $Auth.acknowledge_unqualified_native_runtime -isnot [bool] -or
            $Auth.acknowledge_unqualified_native_runtime -ne $true -or -not $Auth.reviewed_by) {
            throw 'Reviewed explicit internal-evaluation authorization required'
        }
        $ManifestPath = Join-Path $PSScriptRoot 'windows-runtime-manifest.json'
        $ManagerPath = Join-Path $PSScriptRoot 'manager.py'
        Assert-NoReparse $ManifestPath; Assert-NoReparse $ManagerPath
        Assert-Hash $ManifestPath $Auth.manifest_sha256
        Assert-Hash $ManagerPath $Auth.manager_sha256
        Assert-Hash $PSCommandPath $Auth.bootstrap_sha256
        $Manifest = Read-Json $ManifestPath
        if ($Manifest.redistribution_approved -isnot [bool] -or $Manifest.redistribution_approved -ne $false -or
            $Manifest.native_windows_qualification -cne 'not-run' -or
            $Manifest.kind -cne 'windows-runtime-acquisition-draft') { throw 'Unexpected admission contract' }
        $PythonPin = $Manifest.private_python
        Assert-Component $PythonPin.filename
        Assert-NoReparse $PayloadDirectory
        $Archive = Join-Path $PayloadDirectory $PythonPin.filename
        Assert-NoReparse $Archive
        if ((Get-Item -LiteralPath $Archive).Length -ne $PythonPin.bytes) { throw 'Private Python byte count mismatch' }
        Assert-Hash $Archive $PythonPin.sha256
        $Required = 10GB + 3 * 512MB + [long]$Manifest.size_observations.selected_dependency_download_bytes + [long]$Auth.application_wheel.bytes
        foreach ($Path in @($Root, $DataRoot)) {
            $Drive = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($Path))
            if ($Drive.AvailableFreeSpace -lt $Required) { throw "Insufficient capacity; require $Required free bytes" }
        }
        foreach ($Path in @($Root, $DataRoot)) {
            $Parent = [IO.DirectoryInfo]::new([IO.Path]::GetDirectoryName($Path))
            while (-not $Parent.Exists) { $Parent = $Parent.Parent }
            Assert-Owner $Parent.FullName $Sid
        }
        [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($Root)) | Out-Null
        # Named mutex covers the create-new gap. First install never mutates old roots.
        $MutexHash = [Security.Cryptography.SHA256]::Create()
        $MutexName = 'Local\EwPWaveform-' + [BitConverter]::ToString($MutexHash.ComputeHash([Text.Encoding]::UTF8.GetBytes($Root.ToUpperInvariant()))).Replace('-', '')
        $Mutex = [Threading.Mutex]::new($false, $MutexName)
        if (-not $Mutex.WaitOne(0)) { throw 'Another setup is active' }
        try {
            if (Test-Path -LiteralPath $Root) { throw 'Root appeared concurrently; refusing' }
            [IO.Directory]::CreateDirectory($Root) | Out-Null
            Assert-Owner $Root $Sid
            $HeldLock = [IO.File]::Open((Join-Path $Root '.operation-lock'), 'OpenOrCreate', 'ReadWrite', 'None')
            [IO.File]::WriteAllBytes((Join-Path $Root '.engine-lock'), [byte[]]@(48))
            $CandidateId = 'candidate-' + [Guid]::NewGuid().ToString('N')
            $Candidate = Join-Path $Root "versions\$CandidateId"
            [IO.Directory]::CreateDirectory((Join-Path $Candidate 'control')) | Out-Null
            [IO.Directory]::CreateDirectory((Join-Path $Candidate 'runtime')) | Out-Null
            Copy-Item -LiteralPath $ManagerPath -Destination (Join-Path $Candidate 'control\manager.py')
            Copy-Item -LiteralPath $PSCommandPath -Destination (Join-Path $Candidate 'control\Install-Waveform.ps1')
            Copy-Item -LiteralPath $PSCommandPath -Destination (Join-Path $Root 'launch.ps1')
            # Admit the actual copied controls before executing them. A source
            # digest checked before Copy-Item does not verify its destination.
            Assert-Hash (Join-Path $Candidate 'control\manager.py') $Auth.manager_sha256
            Assert-Hash (Join-Path $Candidate 'control\Install-Waveform.ps1') $Auth.bootstrap_sha256
            Assert-Hash (Join-Path $Root 'launch.ps1') $Auth.bootstrap_sha256
            Write-NewJson (Join-Path $Root 'owner.json') @{
                kind=$Magic; root=$Root; data_root=$DataRoot; owner_sid=$Sid;
                installation_id=[Guid]::NewGuid().ToString(); candidate=$CandidateId
            }
            Expand-VerifiedPython $Archive (Join-Path $Candidate 'runtime') $PythonPin
            $Python = Join-Path $Candidate ('runtime\' + $PythonPin.executable_relative_path.Replace('/', '\'))
            Assert-Hash $Python $PythonPin.executable_sha256
            & $Python -I -B (Join-Path $Candidate 'control\manager.py') install --root $Root --candidate $Candidate --payload-directory $PayloadDirectory --manifest $ManifestPath --authorization $Authorization --authorization-sha256 $AuthorizationSha256
            if ($LASTEXITCODE -ne 0) { throw "Candidate preparation failed ($LASTEXITCODE); prior files preserved" }
        } finally { $Mutex.ReleaseMutex(); $Mutex.Dispose(); $MutexHash.Dispose() }
    } else {
        Assert-Owner $Root $Sid
        Assert-NoReparse (Join-Path $Root 'owner.json')
        $Owner = Read-Json (Join-Path $Root 'owner.json')
        if ($Owner.kind -cne $Magic -or $Owner.root -cne $Root -or $Owner.owner_sid -cne $Sid) { throw 'Ownership mismatch' }
        $DataRoot = $Owner.data_root
        Assert-Root $DataRoot
        Assert-Owner $DataRoot $Sid
        Assert-NoReparse (Join-Path $Root '.operation-lock')
        $HeldLock = [IO.File]::Open((Join-Path $Root '.operation-lock'), 'Open', 'ReadWrite', 'None')
        $StatePath = Join-Path $Root 'installation.json'
        Assert-NoReparse $StatePath
        $State = Read-Json $StatePath
        if ($State.kind -cne $Magic -or $State.installation_id -cne $Owner.installation_id -or
            $State.active -cne ('versions/' + $Owner.candidate)) { throw 'Invalid active selection' }
        Assert-Component $Owner.candidate
        $Candidate = Join-Path $Root ('versions\' + $Owner.candidate)
        Assert-NoReparse $Candidate
        $ReceiptPath = Join-Path $Candidate 'receipt.json'
        Assert-NoReparse $ReceiptPath
        Assert-Hash $ReceiptPath $State.receipt_sha256
        $Receipt = Read-Json $ReceiptPath
        $Manager = Join-Path $Candidate 'control\manager.py'
        Assert-NoReparse $Manager
        Assert-Hash $Manager $Receipt.files.'control/manager.py'
        $Python = $Receipt.selection.python
        $ExpectedPython = Join-Path $Candidate 'runtime\python\python.exe'
        if ($Python -cne $ExpectedPython) { throw 'Private interpreter selection mismatch' }
        Assert-NoReparse $Python
        # Verify the full Python payload before executing even the offline checker.
        # This includes DLLs, stdlib and site packages; receipt is the local trust
        # anchor, not a same-account tamper-proof signature.
        foreach ($Entry in $Receipt.files.PSObject.Properties) {
            $Name = $Entry.Name
            if ($Name.StartsWith('runtime/', [StringComparison]::Ordinal)) {
                foreach ($Part in $Name.Split('/')) { Assert-Component $Part }
                $Path = Join-Path $Candidate ($Name.Replace('/', '\'))
                Assert-NoReparse $Path; Assert-Hash $Path $Entry.Value
            }
        }
        foreach ($Item in (Get-ChildItem -LiteralPath (Join-Path $Candidate 'runtime') -Recurse -Force)) {
            Assert-NoReparse $Item.FullName
            if (-not $Item.PSIsContainer) {
                $Relative = $Item.FullName.Substring($Candidate.Length + 1).Replace('\', '/')
                if ($null -eq $Receipt.files.PSObject.Properties[$Relative]) { throw "Unexpected runtime file: $Relative" }
            }
        }
        $EngineMode = $Mode.ToLowerInvariant()
        & $Python -I -B $Manager $EngineMode --root $Root
        if ($LASTEXITCODE -ne 0) { throw "Offline $Mode failed ($LASTEXITCODE); no repair attempted" }
    }
    # Read back the exact activation, not just child exit status.
    if (-not (Test-Path -LiteralPath (Join-Path $Root 'installation.json'))) { throw 'Activation receipt absent' }
    Write-Output "Waveform $Mode completed. Program: $Root ; data: $DataRoot"
    exit 0
} catch {
    [Console]::Error.WriteLine("Waveform $Mode refused: " + $_.Exception.Message)
    exit 2
} finally {
    if ($null -ne $HeldLock) { $HeldLock.Dispose() }
}
