# 28 — Internal Windows per-user installer slice

## Scope and trust boundary

The first lifecycle adapter supports `install`, `check` and `launch` only, for
Windows 11 x64 under a standard user account. It uses a private Python, a
non-editable Waveform wheel, the exact selected FFmpeg/ffprobe pair and the
existing system browser. It does not implement update, repair, rollback,
uninstall, registry registration, shortcuts, an EXE/MSI, or public distribution.
An already active installation is not an invitation to replace or repair it.
The implemented command and authorization interface is in
[`installer/README.md`](../installer/README.md). Setup accepts explicitly acquired
local payloads only; this slice deliberately contains no network downloader.

The dependency acquisition draft in `installer/windows-runtime-manifest.json`
remains an inventory, not publisher authentication or redistribution approval.
Its blocked compliance, native qualification and measured-budget states remain
visible. Internal evaluation authorization must be explicit and separate from
redistribution approval. Neither copying this kit nor running setup approves
FFmpeg GPL corresponding-source delivery, Python bundled/MSVC terms, NumPy's
bundled libraries, or pydantic-core's native dependency obligations. Do not
assemble those third-party payloads into a handoff while their gates are open.
The private handoff contains the application wheel and control files, not a
standalone dependency-complete installer. Verify its receipt through a trusted
out-of-band channel; an adjacent hash file is not a signature.

## Ownership and preparation

Default roots are separate:

```text
%LOCALAPPDATA%\EwP\Waveform\
    versions\<unique-candidate>\   private runtime, tools and versioned controls
    owner.json                    exact product/root/installation association
    installation.json             verified active version selection

%LOCALAPPDATA%\EwP\WaveformData\
    output\                       GUI default publication parent
    presets\                      user visual preset TOML files
    profiles\                     user performance profile TOML files
    settings\                     application preferences, not visual settings
    work\                         intermediates and retained recovery data
    logs\                         private diagnostics
```

Dedicated-root ownership and ancestry admission precede archive-derived writes.
Reject unrelated directories, links/junctions/reparse ancestors, unsafe overlap,
network/drive/home roots and ambiguous Windows names. Never adopt data based on
its directory name alone. Check is offline and must not create data directories
or download, install, upgrade or repair anything. Launch verifies and uses the
selected existing private runtime, not a PATH-selected Python or tool fallback.

Prepare each candidate at its final private version path; do not move a created
Windows environment. Verify exact artifact lengths and SHA-256, all archive
member paths/types/collisions/expansion limits before extraction, offline wheel
installation, installed distribution versions/import origins/resources and
exact tool identities/startup. Verification must finish before the active
selection is published. A refusal, crash or interrupted candidate may leave an
inactive diagnostic candidate; it must never delete prior files or user data
or make an incomplete candidate active. This slice performs no pruning.
If preparation is interrupted after creating its data root, that surviving root
is not silently adopted on retry. Retain the failed candidate and logs for
diagnosis; select a new empty program root and a new separate empty data root
for another evaluation. Reassociation, cleanup and in-place recovery need a
separate lifecycle task; do not delete surviving files to make setup proceed.

The ownership/versioned-candidate/verify-before-activation pattern is informed
by EwP Transcripts at `fb7b9a5e311ba5c47c9ed536f00aa3fa9374c899`, notably
`installer/manager.py` root checks and final-path releases. Its speech/GPU,
WPF/WebView2, model, updater and removal infrastructure is not transplanted.
Same-account private storage is not a sandbox against malicious code running as
that account. Do not claim cryptographic publisher authentication from ownership
markers or content hashes.

## GUI output and unchanged CLI

Installed launch supplies a trusted data-root option, never a browser-selected
runtime path. The GUI offers a fresh, not-yet-created child beneath `output`
for each queue. An explicit fresh custom destination wins exactly as entered;
no trimming, silent relocation, fallback to the default on failure, or movement
of earlier results is permitted. The existing fresh-root/exclusive-claim and
sequential two-job CPU policy continues to apply. Browser close does not stop
the backend: keep the visible service console open and use Ctrl+C when idle.

The CLI keeps `<source-directory>/waveform-output/` as its default and respects
its exact `--output-dir`. GUI convenience paths do not change canonical MOV/JSON
basenames, track identities, render signatures, grouping, force suffixes or SKIP.
Built-in presets/profiles remain immutable wheel resources. Writable `presets`
and `profiles` are not seeded with stale duplicates of built-ins. A preset editor,
user catalog and expanded GUI selection are separate tasks.

## Readable user preset paths

Preserve spaces and Polish Unicode in filenames AND folder components:

```text
presets\Iuris Refined Ribbon.toml
presets\Iuris Refined Ribbon\Soft Blue.toml
presets\Wstęga żółć - Łódź.toml
profiles\CPU - Sequential.toml
```

A filename is storage metadata, not permission to change a preset's embedded
TOML `name`, style/recipe registry key, effective visual identity, signature or
canonical publication basename. Existing explicit paths are never silently
normalized, renamed or rewritten. Copy/import is byte-for-byte and requires
explicit consent; copying is not an identity migration.

For NEW suggested components, use NFC and preserve readable Unicode/spaces.
Windows forbids controls and `< > : " / \\ | ? *`, ADS/path traversal, trailing
dots/spaces and reserved device stems even before extensions (CON, PRN, AUX,
NUL, COM1–9, LPT1–9, superscript-digit variants, CONIN$, CONOUT$). Reject unsafe
explicit names instead of repairing them silently; generated suggestions may
visibly encode forbidden characters and prefix device stems. Literal percent
must remain distinguishable from any visible escape syntax. Bound actual final
UTF-16 paths; never assume long-path support.

Use a conservative NFC + casefold comparison against every existing sibling,
including unmanaged names, plus real exclusive filesystem creation. `Preset`
and `preset`, or precomposed/decomposed `ó`, are conflicts even on Linux. A
suggested suffix such as `Readable name -- 2.toml` needs confirmation; suffix
search alone is not protection against a race. Never overwrite silently, follow
links/junctions, or normalize an existing file in place. Cross-platform fixture
results are not proof that Python casefold models every NTFS naming behavior.
Any future replacement/editor requires separate no-clobber publication,
concurrent-edit handling, confirmation and recoverable previous bytes.

## Qualification

Linux tests exercise admission/failure/preservation logic, installed-wheel
resources, imports and CPU process boundaries. They do not execute Win32 DLL
loading, Windows PowerShell, NTFS ACL/reparse/locking behavior or the system
browser on Windows. The handoff instructions and run receipts distinguish real
execution from synthetic fault fixtures.

Remaining clean Windows 11 x64 VM checks include: standard account with no
system developer tools; approved exact dependency acquisition and byte-count/
hash readback; actual private CPython and native wheel DLL imports; installed
resources/helpers from unrelated CWD; FFmpeg version/license/configuration and
ProRes/FFV1 encode/probe/decoded-alpha checks; verified candidate activation;
real browser readiness and two sequential CPU renders to default and custom
Unicode/space destinations; source immutability and schema-valid result JSON;
duplicate launch/console stop/relaunch; offline check/launch with acquisition
blocked; ownership/junction/case-collision/checksum/capacity refusal; interrupted
preparation and inactive-candidate restart; all user-data sentinels unchanged;
measured candidate/cache/work/peak allocations and approved budgets. Capture
OS/build/account/browser, exact artifact and source hashes, commands, exit
codes and before/after state. No native Windows result is inferred from Linux.
