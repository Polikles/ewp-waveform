# Internal Windows setup adapter

Supported operations: `Install`, `QuickUpdate`, `Check`, `Launch`, through
`Install-Waveform.ps1` (Windows PowerShell 5.1 syntax). This source has Linux
logic/installed-wheel tests; PowerShell and native Windows qualification are
pending. Commands below document the implemented interface, not a claim they
were executed on Windows. Do not bypass execution policy, SmartScreen or AV.

Read [the lifecycle and data contract](../docs/28-windows-installer.md) and
[the dependency/compliance inventory](../docs/27-installed-runtime.md) first.
No system Python/Git/Node/uv, elevation, global PATH change, browser download,
background updater, repair, rollback or removal is part of this adapter.

## Explicit payload preparation and authorization

Setup is intentionally local-payload-only. It does not contain a downloader.
Only an explicitly approved setup/evaluation process may acquire dependencies;
ordinary check, launch, GUI readiness and render never acquire anything.

The operator/reviewer must independently approve the exact internal evaluation
build, chosen pins and trusted delivery channel. `evaluation-authorization.schema.json`
describes the required receipt; setup never creates or approves an instance.
Do not edit the reviewed kit's `windows-runtime-manifest.json`. Each kit binds
the exact embedded `uv.lock` and dependency pins. Preserve the gate values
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

Even an empty pre-existing root is refused for `Install`. No existing installation
or surviving data is adopted, reset or removed. If first installation fails after
creating either root, inspect the inactive candidate and use new dedicated program
AND data roots for another first installation. In-place recovery/reassociation is
not supported.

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

## Quick update an existing managed installation

Finish any active jobs and close the visible GUI service with Ctrl+C. From the
**newer** reviewed kit, using its own approval and application wheel:

```powershell
.\Install-Waveform.ps1 -Mode QuickUpdate `
    -PayloadDirectory 'C:\Users\YOUR_ACCOUNT\Downloads\Waveform payloads' `
    -Authorization 'C:\Users\YOUR_ACCOUNT\Downloads\approved-new-evaluation.json' `
    -AuthorizationSha256 'EXACT_64_LOWERCASE_HEX_DIGEST_FROM_TRUSTED_CHANNEL'
```

Without `-Root`, only `%LOCALAPPDATA%\EwP\Waveform` is checked. For any custom
installation add its exact `-Root`, e.g. `-Root 'D:\Private apps\Waveform Łódź'`.
No drive, registry, sibling directory or checkout scan is performed. The
recorded data root is used as-is; do not pass `-DataRoot` or `-Consent`.

Quick update shows the managed program location, installed version and incoming
version. A matching version reports **already installed** (no repair); an older
kit is refused (no downgrade). This internal adapter accepts only canonical
numeric `major.minor.patch` versions. For an eligible newer kit, preflight
checks the prior installed runtime, approved local payloads, and program-volume
capacity. Reuse an existing dependency archive or wheel only if its exact
filename, size and SHA-256 match the incoming kit. No download is started.
Type `UPDATE` at the prompt to proceed; anything else cancels without writes.

The newer runtime is prepared at a new final version path. Only after verifying
installed imports, resources, tools and a real two-job CPU render/probe/
decoded-alpha/result smoke does setup publish the active selection. Smoke output
and its receipt stay inside that candidate. Quick update does not write to the
associated data tree, change either owner marker, rewrite `launch.ps1`, or prune
the old version. Use the same `launch.ps1` to launch the new runtime. On an
interrupted/failed pre-activation attempt, that path still launches the old
version; retrying prepares a different candidate, not an overwrite of the failed
one. Retention is not a rollback command.

The original first-install-only kit (including `c39c3e4`) is **not** an eligible
update base. Its launcher and manager are pinned to its original candidate, and
changing the active pointer alone would break launch. There is no launcher or
ownership retrofit. Keep the legacy installation intact; for an A→B evaluation
first install an update-capable A in fresh dedicated program and data roots.

Setup success is not complete clean-Windows/browser/owner acceptance.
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
