#requires -Version 5.1
<#
.SYNOPSIS
Internal per-user Windows 11 x64 install, Quick update, offline check and GUI launch.
.DESCRIPTION
No system Python, network requests, elevation, execution-policy changes or global
PATH changes. Install and Quick update use exact local payloads only. Requires
an operator-reviewed internal evaluation receipt and its out-of-band SHA-256.
Redistribution/native qualification are NOT granted by that receipt.
#>
[CmdletBinding()]
param(
    [ValidateSet('Install','QuickUpdate','Check','Launch')][string]$Mode = $(if ([IO.Path]::GetFileName($PSCommandPath) -eq 'launch.ps1') { 'Launch' } else { 'Install' }),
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
$Lifecycle = 'stable-launch-v1'
$HeldLock = $null
$BootstrapLock = $null
$PayloadLocks = [Collections.Generic.List[IO.FileStream]]::new()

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
function Assert-LocalInput([string]$Path) {
    if ($Path -cnotmatch '\A[A-Za-z]:\\' -or $Path -cne [IO.Path]::GetFullPath($Path)) {
        throw "Input must be a literal absolute local path: $Path"
    }
    $Drive = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($Path))
    if ($Drive.DriveType -ne [IO.DriveType]::Fixed) { throw 'Input must be on a fixed local volume' }
    Assert-NoReparse $Path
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
function Get-ReleaseVersion($Value) {
    if ($Value -isnot [string] -or $Value -cnotmatch '\A(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}\z') {
        throw 'Quick update requires an exact numeric version: major.minor.patch'
    }
    return [version]$Value
}
function Open-OperationLock([string]$Path) {
    Assert-NoReparse $Path
    try { return [IO.File]::Open($Path, 'Open', 'ReadWrite', 'None') }
    catch [IO.IOException] { throw 'Another setup/check/GUI is busy, or the operation lock is inaccessible' }
}
function Open-BootstrapLock([string]$Path) {
    # Match the manager's Windows byte-range lock. No write to the lock file.
    Assert-NoReparse $Path
    $Stream = [IO.File]::Open($Path, 'Open', 'ReadWrite', 'ReadWrite')
    try {
        if ($Stream.Length -ne 1) { throw 'Invalid engine lock; no repair attempted' }
        $Stream.Lock(0, 1)
        return $Stream
    } catch {
        $Stream.Dispose()
        throw 'Another setup/check/GUI engine is busy, or the engine lock is invalid'
    }
}
function Get-ManagedOwner([string]$ProgramRoot, [string]$Sid) {
    $OwnerPath = Join-Path $ProgramRoot 'owner.json'
    Assert-NoReparse $OwnerPath
    if (-not (Test-Path -LiteralPath $OwnerPath -PathType Leaf)) {
        throw "No managed installation at $ProgramRoot. Use -Root for an exact custom location; no other roots were searched."
    }
    Assert-Owner $ProgramRoot $Sid
    $Owner = Read-Json $OwnerPath
    if ($Owner.kind -cne $Magic -or $Owner.root -cne $ProgramRoot -or $Owner.owner_sid -cne $Sid -or
        $Owner.candidate -cnotmatch '\Acandidate-[0-9a-f]{32}\z' -or
        ($null -ne $Owner.PSObject.Properties['lifecycle'] -and $Owner.lifecycle -cne $Lifecycle)) {
        throw 'Invalid managed ownership; no other roots were searched'
    }
    Assert-Root $Owner.data_root
    Assert-Owner $Owner.data_root $Sid
    return $Owner
}
function Get-ActiveRuntime([string]$ProgramRoot, $Owner) {
    $StatePath = Join-Path $ProgramRoot 'installation.json'
    Assert-NoReparse $StatePath
    $StateSha = Get-Sha $StatePath
    $State = Read-Json $StatePath
    $Stable = $null -ne $Owner.PSObject.Properties['lifecycle']
    if ($State.kind -cne $Magic -or $State.installation_id -cne $Owner.installation_id -or
        $State.active -cnotmatch '\Aversions/candidate-[0-9a-f]{32}\z' -or
        (-not $Stable -and $State.active -cne ('versions/' + $Owner.candidate))) { throw 'Invalid active selection' }
    $Candidate = Join-Path $ProgramRoot ($State.active.Replace('/', '\'))
    $ReceiptPath = Join-Path $Candidate 'receipt.json'
    Assert-NoReparse $ReceiptPath
    Assert-Hash $ReceiptPath $State.receipt_sha256
    $Receipt = Read-Json $ReceiptPath
    if ($Receipt.kind -cne $Magic -or $Receipt.installation_id -cne $Owner.installation_id -or
        $Receipt.selection.candidate -cne $Candidate -or $Receipt.selection.data_root -cne $Owner.data_root) {
        throw 'Installed receipt/ownership mismatch'
    }
    $Launcher = Join-Path $ProgramRoot 'launch.ps1'
    Assert-NoReparse $Launcher
    if ($Stable) { Assert-Hash $Launcher $Owner.launcher_sha256 }
    else { Assert-Hash $Launcher $Receipt.files.'control/Install-Waveform.ps1' }
    $Manager = Join-Path $Candidate 'control\manager.py'
    Assert-NoReparse $Manager
    Assert-Hash $Manager $Receipt.files.'control/manager.py'
    $Python = Join-Path $Candidate 'runtime\python\python.exe'
    if ($Receipt.selection.python -cne $Python) { throw 'Private interpreter selection mismatch' }
    Assert-NoReparse $Python
    Assert-Hash $Python $Receipt.files.'runtime/python/python.exe'
    # Verify DLLs, stdlib and site packages before executing the private interpreter.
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
    Assert-Hash $StatePath $StateSha
    return @{ Python=$Python; Manager=$Manager; StateSha=$StateSha; Receipt=$Receipt; Stable=$Stable }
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
    # USTAR text ends at the first NUL. The pinned CPython archive has
    # nonzero padding after it, and full-width names have no terminator.
    $Text = [Text.Encoding]::ASCII.GetString($Header, $Offset, $Count)
    $End = $Text.IndexOf([char]0)
    if ($End -ge 0) { return $Text.Substring(0, $End) }
    return $Text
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
    $Installing = $Mode -eq 'Install'
    $Updating = $Mode -eq 'QuickUpdate'
    if (($Installing -or $Updating) -and [IO.Path]::GetFileName($PSCommandPath) -eq 'launch.ps1') {
        throw 'Use Install-Waveform.ps1 from the reviewed evaluation kit for setup'
    }
    if ($Installing) {
        if (-not $Consent) { throw 'Install requires -Consent' }
        Assert-Root $DataRoot
        if ($Root.Equals($DataRoot, [StringComparison]::OrdinalIgnoreCase) -or
            $Root.StartsWith($DataRoot + '\', [StringComparison]::OrdinalIgnoreCase) -or
            $DataRoot.StartsWith($Root + '\', [StringComparison]::OrdinalIgnoreCase)) { throw 'Overlapping roots refused' }
        # Never adopt even an empty pre-existing root. Interrupted attempts remain
        # untouched for inspection; explicitly choose fresh roots for another try.
        if ((Test-Path -LiteralPath $Root) -or (Test-Path -LiteralPath $DataRoot)) {
            throw 'Existing root refused for Install. Use QuickUpdate for a managed installation, not adoption or repair.'
        }
    } else {
        if ($Updating -and ($PSBoundParameters.ContainsKey('DataRoot') -or $Consent)) {
            throw 'Quick update uses the recorded data root and prompts for consent; omit -DataRoot and -Consent'
        }
        $Owner = Get-ManagedOwner $Root $Sid
        $DataRoot = $Owner.data_root
        $HeldLock = Open-OperationLock (Join-Path $Root '.operation-lock')
        $Active = Get-ActiveRuntime $Root $Owner
        if (-not $Updating) {
            $EngineMode = $Mode.ToLowerInvariant()
            & $Active.Python -I -B $Active.Manager $EngineMode --root $Root
            if ($LASTEXITCODE -ne 0) { throw "Offline $Mode failed ($LASTEXITCODE); no repair attempted" }
            Write-Output "Waveform $Mode completed. Program: $Root ; data: $DataRoot"
            exit 0
        }
    }

    if (-not $Authorization -or -not $AuthorizationSha256) {
        throw 'Setup requires an absolute -Authorization path and the trusted -AuthorizationSha256'
    }
    $ManifestPath = Join-Path $PSScriptRoot 'windows-runtime-manifest.json'
    $ManagerPath = Join-Path $PSScriptRoot 'manager.py'
    foreach ($Path in @($Authorization, $ManifestPath, $ManagerPath, $PSCommandPath)) {
        Assert-LocalInput $Path
        $PayloadLocks.Add([IO.File]::Open($Path, 'Open', 'Read', 'Read'))
    }
    Assert-Hash $Authorization $AuthorizationSha256
    $Auth = Read-Json $Authorization
    if ($Auth.kind -cne 'waveform-internal-evaluation-v1' -or
        $Auth.operator_approved -isnot [bool] -or $Auth.operator_approved -ne $true -or
        $Auth.purpose -cne 'internal-evaluation-only' -or
        $Auth.acknowledge_unqualified_native_runtime -isnot [bool] -or
        $Auth.acknowledge_unqualified_native_runtime -ne $true -or
        [string]::IsNullOrWhiteSpace($Auth.reviewed_by) -or
        $Auth.source_revision -cnotmatch '\A[0-9a-f]{40}\z' -or
        $Auth.build_id -cnotmatch '\A[A-Za-z0-9][A-Za-z0-9._-]{0,60}\z' -or
        $Auth.application_wheel.name -cne 'ewp-waveform' -or
        $Auth.application_wheel.filename -cnotmatch '-py3-none-any\.whl\z') {
        throw 'Reviewed explicit internal-evaluation authorization and exact build identity required'
    }
    Assert-Hash $ManifestPath $Auth.manifest_sha256
    Assert-Hash $ManagerPath $Auth.manager_sha256
    Assert-Hash $PSCommandPath $Auth.bootstrap_sha256
    $Manifest = Read-Json $ManifestPath
    if ($Manifest.redistribution_approved -isnot [bool] -or $Manifest.redistribution_approved -ne $false -or
        $Manifest.native_windows_qualification -cne 'not-run' -or
        $Manifest.normal_launch_network_allowed -isnot [bool] -or $Manifest.normal_launch_network_allowed -ne $false -or
        $Manifest.kind -cne 'windows-runtime-acquisition-draft') { throw 'Unexpected admission contract' }
    $Incoming = Get-ReleaseVersion $Auth.application_wheel.version
    if ($Updating) {
        $Installed = Get-ReleaseVersion $Active.Receipt.selection.distributions.'ewp-waveform'
        Write-Host "Managed program: $Root"
        Write-Host "Installed: $Installed ; incoming: $Incoming"
        if ($Incoming -eq $Installed) {
            Write-Output 'This version is already installed. No repair or changes performed.'
            exit 0
        }
        if ($Incoming -lt $Installed) { throw 'Downgrade refused; use a newer evaluation kit' }
        if (-not $Active.Stable) {
            throw 'Legacy launch.ps1 is bound to the initial candidate. Quick update cannot switch it safely; no changes made.'
        }
        Write-Host 'Quick update preflight: checking the installed runtime and local payloads...'
        $null = & $Active.Python -I -B $Active.Manager check --root $Root
        if ($LASTEXITCODE -ne 0) { throw "Installed runtime preflight refused ($LASTEXITCODE); stop the GUI or resolve the diagnostic first" }
        Assert-Hash (Join-Path $Root 'installation.json') $Active.StateSha
    }

    if (-not $PayloadDirectory) {
        throw 'Preparation requires an absolute -PayloadDirectory containing the approved local files'
    }
    Assert-LocalInput $PayloadDirectory
    $PythonPin = $Manifest.private_python
    $Pinned = @($PythonPin, $Manifest.media_runtime) + @($Manifest.runtime_wheels) + @($Auth.application_wheel)
    $FileNames = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
    [long]$Required = 10GB + 3 * 512MB
    foreach ($Pin in $Pinned) {
        Assert-Component $Pin.filename
        if (-not $FileNames.Add($Pin.filename.Normalize([Text.NormalizationForm]::FormC))) { throw 'Artifact filename collision' }
        $Path = Join-Path $PayloadDirectory $Pin.filename
        Assert-NoReparse $Path
        $Locked = [IO.File]::Open($Path, 'Open', 'Read', 'Read')
        $PayloadLocks.Add($Locked)
        if (($Pin.bytes -isnot [int] -and $Pin.bytes -isnot [long]) -or $Pin.bytes -le 0 -or
            $Locked.Length -ne $Pin.bytes) { throw "Artifact byte count mismatch: $Path" }
        Assert-Hash $Path $Pin.sha256
        $Required += $Pin.bytes
    }
    $CapacityRoots = if ($Installing) { @($Root, $DataRoot) } else { @($Root) }
    foreach ($Path in $CapacityRoots) {
        $Drive = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($Path))
        if ($Drive.AvailableFreeSpace -lt $Required) { throw "Insufficient capacity; require $Required free bytes" }
    }
    $Archive = Join-Path $PayloadDirectory $PythonPin.filename
    if ($Updating) {
        Write-Host "Preflight passed. User data is not changed: $DataRoot"
        if ((Read-Host "Type UPDATE to activate $Incoming after verification (anything else cancels)") -cne 'UPDATE') {
            Write-Output 'Quick update cancelled; no changes made.'
            exit 0
        }
        $BootstrapLock = Open-BootstrapLock (Join-Path $Root '.engine-lock')
        Assert-Hash (Join-Path $Root 'installation.json') $Active.StateSha
    }

    if ($Installing) {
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
            $HeldLock = [IO.File]::Open((Join-Path $Root '.operation-lock'), 'CreateNew', 'ReadWrite', 'None')
            $EngineLock = [IO.File]::Open((Join-Path $Root '.engine-lock'), 'CreateNew', 'Write', 'None')
            try { $EngineLock.WriteByte(48); $EngineLock.Flush($true) } finally { $EngineLock.Dispose() }
        } finally { $Mutex.ReleaseMutex(); $Mutex.Dispose(); $MutexHash.Dispose() }
    }

    $CandidateId = 'candidate-' + [Guid]::NewGuid().ToString('N')
    $Candidate = Join-Path $Root "versions\$CandidateId"
    Assert-NoReparse $Candidate
    if (Test-Path -LiteralPath $Candidate) { throw 'Final candidate exists; refusing to reuse or overwrite it' }
    [IO.Directory]::CreateDirectory((Join-Path $Candidate 'control')) | Out-Null
    [IO.Directory]::CreateDirectory((Join-Path $Candidate 'runtime')) | Out-Null
    $Manager = Join-Path $Candidate 'control\manager.py'
    [IO.File]::Copy($ManagerPath, $Manager, $false)
    [IO.File]::Copy($PSCommandPath, (Join-Path $Candidate 'control\Install-Waveform.ps1'), $false)
    # Admit the actual copied controls before executing the new manager.
    Assert-Hash $Manager $Auth.manager_sha256
    Assert-Hash (Join-Path $Candidate 'control\Install-Waveform.ps1') $Auth.bootstrap_sha256
    if ($Installing) {
        [IO.File]::Copy($PSCommandPath, (Join-Path $Root 'launch.ps1'), $false)
        Assert-Hash (Join-Path $Root 'launch.ps1') $Auth.bootstrap_sha256
        $Owner = @{
            kind=$Magic; root=$Root; data_root=$DataRoot; owner_sid=$Sid;
            installation_id=[Guid]::NewGuid().ToString(); candidate=$CandidateId;
            lifecycle=$Lifecycle; launcher_sha256=$Auth.bootstrap_sha256
        }
        Write-NewJson (Join-Path $Root 'owner.json') $Owner
    }
    Expand-VerifiedPython $Archive (Join-Path $Candidate 'runtime') $PythonPin
    if ($PythonPin.executable_relative_path -cne 'python/python.exe') { throw 'Unexpected private interpreter path' }
    $Python = Join-Path $Candidate 'runtime\python\python.exe'
    Assert-Hash $Python $PythonPin.executable_sha256
    $EngineArgs = @('install', '--root', $Root, '--candidate', $Candidate, '--payload-directory', $PayloadDirectory,
        '--manifest', $ManifestPath, '--authorization', $Authorization, '--authorization-sha256', $AuthorizationSha256)
    if ($Updating) {
        $EngineArgs[0] = 'update'
        $EngineArgs += @('--update-from-sha256', $Active.StateSha, '--consent')
        # The operation lock remains held. If a direct engine invocation wins
        # the handoff, the new engine must obtain its lock and recheck state or fail.
        $BootstrapLock.Dispose()
        $BootstrapLock = $null
    }
    $Prepared = & $Python -I -B $Manager @EngineArgs
    if ($LASTEXITCODE -ne 0) { throw "Candidate preparation failed ($LASTEXITCODE); inspect $Candidate" }
    $Reported = ($Prepared -join "`n") | ConvertFrom-Json
    $StatePath = Join-Path $Root 'installation.json'
    Assert-NoReparse $StatePath
    $State = Read-Json $StatePath
    if ($Reported.ok -ne $true -or $State.kind -cne $Magic -or $State.installation_id -cne $Owner.installation_id -or
        $State.active -cne "versions/$CandidateId" -or $State.active -cne $Reported.result.active -or
        $State.receipt_sha256 -cne $Reported.result.receipt_sha256) { throw 'Activation readback mismatch' }
    Assert-Hash (Join-Path $Candidate 'receipt.json') $State.receipt_sha256
    Write-Output $Prepared
    Write-Output "Waveform $Mode completed. Program: $Root ; data: $DataRoot"
    exit 0
} catch {
    [Console]::Error.WriteLine("Waveform $Mode refused: " + $_.Exception.Message)
    exit 2
} finally {
    if ($null -ne $BootstrapLock) { $BootstrapLock.Dispose() }
    if ($null -ne $HeldLock) { $HeldLock.Dispose() }
    foreach ($PayloadLock in $PayloadLocks) { $PayloadLock.Dispose() }
}
