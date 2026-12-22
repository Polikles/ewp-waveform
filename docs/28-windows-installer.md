# 28 — Internal Windows per-user installer slice

## Scope and trust boundary

The lifecycle adapter supports `install`, Quick update, `check` and `launch`, for
Windows 11 x64 under a standard user account. It uses a private Python, a
non-editable Waveform wheel, the exact selected FFmpeg/ffprobe pair and the
existing system browser. It does not implement background updates, repair, rollback,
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
    launch.ps1                    stable dispatcher; unchanged across update

%LOCALAPPDATA%\EwP\WaveformData\
    output\                       GUI default publication parent
    presets\                      user visual preset TOML files
    profiles\                     user performance profile TOML files
    settings\                     application preferences, not visual settings
    work\                         intermediates and retained recovery data
    logs\                         private diagnostics
    state\                        private application state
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
If first-install preparation is interrupted after creating its data root, that
surviving root is not silently adopted on retry. Retain the failed candidate and logs for
diagnosis; select a new empty program root and a new separate empty data root
for another first-install evaluation. Reassociation, cleanup and in-place recovery
need a separate lifecycle task; do not delete surviving files to make setup proceed.

The pinned Windows CPython archive contains pip metadata that references
absent launchers and different distlib executable hashes. After checking every
extracted member, setup reinstalls the exact pip wheel from the archive's
`Lib/ensurepip/_bundled` directory in the same offline, hash-checked transaction
as the application wheels. This generates launchers and RECORD entries for
the final private path. Render preflight verifies the resulting files.

The ownership/versioned-candidate/verify-before-activation pattern is informed
by EwP Transcripts at `fb7b9a5e311ba5c47c9ed536f00aa3fa9374c899`, notably
`installer/manager.py` root checks and final-path releases. Its speech/GPU,
WPF/WebView2, model, updater and removal infrastructure is not transplanted.
Same-account private storage is not a sandbox against malicious code running as
that account. Do not claim cryptographic publisher authentication from ownership
markers or content hashes.

## Quick update transaction

The short flow follows the version-aware Transcripts entry at
`f96a99f79c1f64ac49348616d028929ee699c8cb`: show the target and both versions,
then run preflight and ask for explicit consent before changing files. Waveform
reports equal as already installed and refuses downgrade, without offering
repair, internet downloads, or alternate detected roots. Detection is scoped
to the default root; custom installations require the exact `-Root`. Ownership,
receipt and active runtime must match that root. Only canonical numeric release
versions have an ordering in this adapter.

Use the incoming kit's trusted authorization and the same exact local artifact
checks as Install. Already-acquired archives and dependency wheels are reused
only after size/SHA-256 revalidation. Inspect the active installed runtime and
program-volume capacity before showing the interactive `UPDATE` prompt. The
PowerShell operation lock excludes other supported operations from preflight
through completion; the engine's lock excludes the running GUI and competing
engine calls. At bootstrap handoff the engine must reacquire its lock, recheck
the consented state digest and inspect the active selection before preparation.

New installations mark `stable-launch-v1` in the immutable ownership association.
The owner marker's `candidate` identifies the original install, not the current
launch target, and its `launcher_sha256` binds the original dispatcher. Each
activation identifies a final `versions/candidate-…` directory and binds an
inventoried, verified receipt associated with that installation. The existing
dispatcher checks and uses the selected candidate's private interpreter and
manager. The installed runtime and real CPU smoke run before a single atomic
replacement of `installation.json`. The smoke uses the new candidate's private
`smoke` directory, inventoried with the runtime; no setup work, logs, owner
marker changes, or other writes go into the data root on update. The prior
launcher, owner markers and candidates stay as-is. On a pre-activation failure
or interruption the prior launch path still selects the prior runtime. A retry
uses a fresh candidate and leaves incomplete candidates for diagnosis.

First-install-only roots (including `c39c3e4`) have no stable-launch marker: their
original launcher and manager both require the active candidate to equal the
owner's original one. Switching only the pointer would break launch; swapping
the launcher/owner and pointer separately is not an atomic transaction. Quick
update refuses these installations and never retrofits them. Use two reviewed
builds, first installing an update-capable A and then updating to newer B.

## GUI output and unchanged CLI

Installed launch supplies a trusted data-root option, never a browser-selected
runtime path. The GUI offers a fresh, not-yet-created child beneath `output`
for each queue. An explicit fresh custom destination wins exactly as entered;
no trimming, silent relocation, fallback to the default on failure, or movement
of earlier results is permitted. The existing fresh-root/exclusive-claim and
sequential CPU policy continues to apply. In build B, the browser offers both
the two-job mixed-style queue and the ordered same-style production queue from
[the GUI contract](26-local-gui.md). Browser close does not stop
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
preparation and inactive-candidate restart; A→B update from distinct reviewed kits
with default and explicit custom roots; equal-version, downgrade, cancellation,
busy, legacy, corrupt-cache and interrupted-update refusal; unchanged launcher,
owner markers, and all user-data sentinels; same launch path after failure and
success; measured candidate/cache/work/peak allocations and approved budgets. Capture
OS/build/account/browser, exact artifact and source hashes, commands, exit
codes and before/after state. No native Windows result is inferred from Linux.
