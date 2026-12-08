# First internal Windows setup adapter

Supported operations: `Install`, `Check`, `Launch`, through
`Install-Waveform.ps1` (Windows PowerShell 5.1 syntax). This source has Linux
logic/installed-wheel tests; PowerShell and native Windows qualification are
pending. Commands below document the implemented interface, not a claim they
were executed on Windows. Do not bypass execution policy, SmartScreen or AV.

Read [the lifecycle and data contract](../docs/28-windows-installer.md) and
[the dependency/compliance inventory](../docs/27-installed-runtime.md) first.
No system Python/Git/Node/uv, elevation, global PATH change, browser download,
updater, repair, rollback or removal is part of this adapter.

## Explicit payload preparation and authorization

Setup is intentionally local-payload-only. It does not contain a downloader.
Only an explicitly approved setup/evaluation process may acquire dependencies;
ordinary check, launch, GUI readiness and render never acquire anything.

The operator/reviewer must independently approve the exact internal evaluation
build, chosen pins and trusted delivery channel. `evaluation-authorization.schema.json`
describes the required receipt; setup never creates or approves an instance.
Keep `windows-runtime-manifest.json` unchanged, including
`redistribution_approved: false` and `native_windows_qualification: not-run`.
An internal evaluation receipt is not a redistribution or native acceptance
waiver, product signing identity, or approval of measured Windows disk budgets.

1. Verify the kit's exact source, file sizes and SHA-256 through the private
   handoff receipt and an independently trusted channel. Review the scripts.
   The handoff template is deliberately unapproved and setup must reject it.
2. Before any acquisition, resolve applicable internal-use/compliance permissions.
   Do not bundle/rehost the third-party archives while redistribution is blocked.
   Obtain the exact private Python archive, FFmpeg archive and all 14 wheels
   listed in the acquisition manifest, with unchanged filenames. Use only its
   pinned HTTPS URLs and HTTPS-only redirects, bounded download time/size and
   fresh length/SHA-256 verification. A missing/expired artifact is a refusal,
   not permission to select another version, index, sdist or PATH tool. The
   adapter itself makes no claim to authenticate an external acquisition tool.
3. Put those payloads and the exact application wheel identified by the reviewed
   build receipt into a dedicated local payload directory. The private handoff
   does not include third-party payloads. Keep that directory unchanged during
   setup; the adapter verifies every artifact again. Its capacity formula includes
   dependency bytes, bounded preparation overhead and an unchanged 10 GiB reserve;
   this is not a measured/approved Windows footprint promise.
4. Review a separate authorization instance binding source revision, build ID,
   application wheel name/version/filename/length/hash, manifest hash and both
   control-file hashes. Only the responsible operator may set approval and the
   unqualified-native-runtime acknowledgment, identify the reviewer and convey
   the resulting authorization SHA-256 out-of-band. An adjacent hash file is not
   publisher authentication. No default/trust-me/ignore-hash option exists.

## Implemented command interface (native execution pending)

In standard-user Windows PowerShell, from the reviewed kit directory, with
actual approved local paths and the independently verified authorization digest:

```powershell
.\Install-Waveform.ps1 -Mode Install -Consent `
    -PayloadDirectory 'C:\Users\YOUR_ACCOUNT\Downloads\Waveform payloads' `
    -Authorization 'C:\Users\YOUR_ACCOUNT\Downloads\approved-evaluation.json' `
    -AuthorizationSha256 'EXACT_64_LOWERCASE_HEX_DIGEST_FROM_TRUSTED_CHANNEL'
```

The capitalized placeholders above are not valid authorization values. Explicit
`-Root` and `-DataRoot` may select different dedicated, non-overlapping empty
local fixed-volume locations. By default:

```text
Root     = %LOCALAPPDATA%\EwP\Waveform
DataRoot = %LOCALAPPDATA%\EwP\WaveformData
```

Even an empty pre-existing root is refused. No existing installation or surviving
data is adopted, reset or removed. A failed/interrupted preparation remains
inactive and retained. Inspect it and its logs; another evaluation needs new
empty program AND data roots. In-place recovery/reassociation is a later task.

After a verified activation, these commands use the existing private runtime:

```powershell
.\Install-Waveform.ps1 -Mode Check
.\Install-Waveform.ps1 -Mode Launch
# Or use the installed compatible dispatcher (default mode Launch):
& "$env:LOCALAPPDATA\EwP\Waveform\launch.ps1"
# An explicitly different program root must be selected for kit-side commands:
.\Install-Waveform.ps1 -Mode Check -Root 'D:\Private apps\Waveform evaluation'
```

Check rehashes the installed inventory and verifies dependencies/resources/tool
startup without creating data/output or repairing. Launch first checks, then keeps
an OS-backed lifetime lock while the visible loopback GUI child runs. A duplicate
launch/check is refused while that lifetime is held. Closing the browser does
not stop rendering. Use Ctrl+C in the visible console; the GUI stops admission
and waits for active jobs rather than killing them. No installer process detaches
silently or announces a successful GUI render merely because it started a child.
Missing/corrupt dependencies require diagnosis, not automatic downloads.

Setup success means the unique final-path candidate was verified, including
installed imports/resources/tool startup and a two-job real synthetic CPU
render/probe/decoded-alpha/result smoke, before the no-clobber active selection
was published. It is not complete clean-Windows/browser/owner acceptance.
Native DLL loading, PowerShell semantics, NTFS paths/SIDs/reparse/locking,
interruptions and measured allocations still need the clean Windows VM gates.

## Source validation

```text
uv run --no-sync pytest tests/unit/test_windows_installer.py tests/unit/test_windows_runtime_manifest.py tests/unit/test_installed_runtime.py tests/integration/test_installed_setup.py -q
make check
make test-integration
```

Portable fault tests are labeled synthetic and do not execute Windows binaries.
`ewp_waveform.installed_setup --selection ABS.json` is the isolated installed
verifier used by setup/check; adding `--smoke-root ABS_NEW_DIR` is explicit
setup-only verification, not part of read-only check or normal launch.
