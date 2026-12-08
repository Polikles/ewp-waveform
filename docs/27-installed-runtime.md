# 27 — Installed runtime and Windows acquisition draft

## Status and scope

The original runtime/acquisition slice below remains historical context. The
separately authorized first internal `install`/`check`/`launch` adapter is now
described in [28 — Windows installer](28-windows-installer.md). It does not
approve redistribution, native qualification, update/repair/rollback/uninstall,
or change this acquisition draft into an authenticated release manifest.

This slice makes the application suitable for a separately prepared, non-editable
wheel environment and records a concrete Windows dependency acquisition draft.
It does **not** implement install, update, repair, rollback, uninstall, registration,
shortcuts, an MSI/EXE, or an updater. It is not WIN-INSTALL-01 acceptance or
permission to redistribute dependencies. Native Windows installation/execution,
measured installation budgets and redistribution approval remain open.

The machine-readable draft is
[`installer/windows-runtime-manifest.json`](../installer/windows-runtime-manifest.json).
Its `kind` is `windows-runtime-acquisition-draft`: it is an inventory for review,
**not** a ready installed-runtime selection file or an executable installer.
`status`, `redistribution_approved`, `native_windows_qualification` and `blockers`
are deliberate admission stops, not fields a launcher should ignore. Unknown
artifact digests and sizes are `null`; no placeholder hash is an accepted pin.

Target: Windows 11 x64, standard user, private CPython 3.12, dedicated default
root `%LOCALAPPDATA%\EwP\Waveform`, CPU rendering and the existing system browser.
No system Python/Git/Node/uv, admin rights, GPU runtime, browser download, global
PATH mutation or Python registration is a normal launch prerequisite. The
first delivery's lifecycle and ownership/root admission rules remain a separate,
explicitly authorized implementation task.

## Installed-mode contract

Immutable application presets, profiles, production config, runtime lock,
schemas and web assets must be in the built wheel. Resolve them relative to the
installed package, not the current directory or a hidden source checkout.
Checkout mode may retain its repository resources; wheel mode must neither
import from `ROOT/src` nor call a repository `scripts/` helper. Worker helpers
must be importable installed modules, using the same interpreter as the GUI.

Select the exact private Python and FFmpeg/ffprobe pair through trusted local
startup configuration, never a browser request or mutable HTTP field. Record
absolute interpreter/tool identities in the installation receipt. A package
acquisition inventory alone does not establish those installed paths. A later
setup adapter must create the versioned runtime in its final location, populate
and verify the installed selection/inventory, then hand it to the runtime;
do not copy or move an already-created Windows venv.

Normal launch, readiness, queue execution and rendering must not acquire,
install, repair or upgrade anything. Missing/incompatible imports, resources or
tools produce a bounded dependency diagnostic and full private log, not a
bootstrap subprocess. Installed workers use isolated imports (`-I`), no user
site/injected Python environment or caller-CWD imports. Preserve existing
loopback/token/Host/Origin checks and sequential CPU/ProRes policy. A Linux
wheel smoke validates packaging and process boundaries only, not Windows
extension loading or DLL search behavior.

## Exact acquisition choices and verification performed

The source baseline is `b76cd90fa69608b7d0b6884e9762d9b8eacea6b8`.
The committed `uv.lock` SHA-256 is
`0d71348db2d7dbd87e2b42cf91e9163f11348d0b53a4de29f248b0f92ecf9468`.
It is authoritative; the draft does not re-resolve or change dependency versions.
A later application wheel needs its own immutable build/source/digest receipt.
This dependency inventory intentionally does not invent that wheel's digest.

### Private Python

Selected review candidate: Astral **python-build-standalone**, CPython **3.12.16**,
release **20261201**, provider commit
`f629dd15aab2fc16cfaf0ac089b620702e08d379`, GitHub asset `818490835`:

- File: `cpython-3.12.16+20261201-x86_64-pc-windows-msvc-install_only_stripped.tar.gz`.
- SHA-256: `952f83b16f7e8023bac5e1c48dba9e4c1b9a14d63341eb5433c05869093acb97`.
- Source: exact GitHub release URL in the manifest, not a floating `latest` URL.
- Downloaded and hashed on Linux; byte count and hash matched GitHub asset
  metadata. Archive inspection found `python/python.exe`, the expected private
  layout and bundled `pip==26.3`; executable identity is also recorded.
- This is a third-party CPython build, **not** a python.org installer. Neither
  Windows execution nor detached-signature/attestation verification was run.

The stripped install-only candidate avoids a full build/development archive.
Keep its complete payload for this draft; further pruning changes the payload
contract and requires separate inventory/compliance review. It includes Tcl/Tk
and bundled pip/vendor code even though those are not application dependencies.
No separate uv bootstrap has been selected. A future adapter can use the
verified private interpreter's already-pinned bundled pip for explicit setup;
this is an acquisition contract, not an implemented bootstrap.

### Windows application wheel closure

All **14** selected wheels were actually retrieved over HTTPS, checked against
both `uv.lock` and version-specific PyPI metadata for filename, URL, size,
SHA-256 and non-yanked status, and opened as ZIPs to retain license notices.
The manifest carries the exact filenames, URLs and hashes. These are not sdists,
Linux wheels, speculative Windows filenames or silently upgraded pins.

| Package | Locked version | Selection / primary notice summary |
| --- | --- | --- |
| numpy | 2.5.3 | `cp312-cp312-win_amd64`; NumPy and bundled native-library notices |
| pydantic | 2.13.4 | universal; MIT |
| typer | 0.27.1 | universal; MIT plus bundled Click BSD-3-Clause |
| annotated-doc | 0.0.5 | universal; MIT |
| annotated-types | 0.8.0 | universal; MIT |
| colorama | 0.4.6 | universal; BSD-3-Clause; Windows-only Typer dependency |
| markdown-it-py | 4.2.0 | universal; MIT including original markdown-it |
| mdurl | 0.1.2 | universal; MIT including Joyent/node.js-derived code |
| pydantic-core | 2.46.4 | `cp312-cp312-win_amd64`; MIT; native dependency audit pending |
| pygments | 2.21.0 | universal; BSD-2-Clause |
| rich | 15.0.0 | universal; MIT |
| shellingham | 1.5.4 | universal; ISC |
| typing-extensions | 4.16.0 | universal; PSF-2.0 / complete historical-license text |
| typing-inspection | 0.4.4 | universal; MIT |

Only normal runtime edges, Windows markers and no extras are selected. No
separate Click wheel belongs in this lock: Typer bundles it. Do not accidentally
include Ruff/mypy/pytest, their dependency trees, a build backend, or Pydantic's
optional email/timezone extras. Archive availability and compatible wheel tags
are not proof that Windows can import NumPy/pydantic-core or load their DLLs.

### FFmpeg and ffprobe

Reuse the concrete **existing portable lock as a candidate**, rather than
inventing or downloading another media runtime. Provider:
`FFmpeg-Builds/FFmpeg-Builds` (BtbN), release
`autobuild-2026-10-31-12-59`, asset `695397710`, build
`n9.0.2-39-g7adfbe40dc`, archive
`ffmpeg-n9.0.2-39-g7adfbe40dc-win64-gpl-shared-9.0.zip`.

- Archive SHA-256:
  `1d9823c35c7a7e2f54d1438cf61030d6efabe3278de01c191309d1e828bb74df`.
- Fresh GitHub release metadata matches the existing lock's exact asset name,
  URL, digest and **85,920,857** bytes. The archive was **not redownloaded**.
- The full source revision resolves to
  `7adfbe40dcde598f93a6963d2f7b22cd75202ccc`; provider tag resolves to
  `5031c6f1082414e53688d39e521849905071070d`. These lookups are provenance
  anchors, not reproducible-build attestations or signed source claims.
- Exact ffmpeg/ffprobe and shared-DLL hashes are copied from the committed
  portable lock, **not freshly recomputed from binaries in this task**. Retain
  its complete bin set, including unused ffplay, for compatibility with the
  existing exact-inventory verifier. A leaner repack requires a new inventory.
- Provider recipe `variants/defaults-gpl.sh` enables `--enable-gpl` and
  `--enable-version3`, selecting `COPYING.GPLv3`. The recipe and upstream license
  text were retrieved. Exact binary `-L`/build-configuration readback and the
  archive's full bundled-library notice/source inventory remain unverified.

This is a third-party GPL shared build, not an FFmpeg-project binary and not a
newly approved CPU-only redistribution. CPU acceptance requires the actual
`prores_ks`/`ffv1` paths and real render/probe/decoded-alpha validation, not Vulkan
encoders/filters. Do not turn the portable research lock's Vulkan requirements
into a CPU installer gate; do not mutate that historical lock to make this
candidate appear qualified. No GPU capability or native execution is claimed.
If the exact URL expires, fail; provider month-end retention is not a permanent
availability guarantee. An explicitly chosen external pair is a reduced-
automation alternative requiring its own identity and capability receipt, not
an automatic PATH fallback.

## Acquisition and setup verification contract (not implemented)

A separately authorized setup adapter must:

1. Verify the trusted application/build manifest and approved delivery channel
   before trusting payload hashes. A digest on the same unauthenticated delivery
   channel is not publisher authentication. No signing policy is approved here.
2. Obtain explicit consent and verify standard-user Windows 11 x64, ownership,
   dedicated local root, reparse/junction ancestry and available space. Do not
   adopt unrelated directories or mutate an active runtime while checking it.
3. Acquire only the pinned HTTPS artifacts into owned staging/cache locations.
   Enforce HTTPS on redirects, exact byte counts/SHA-256, transfer bounds and
   deadlines. Verify cached content too. An offline miss or unavailable pin must
   fail clearly; no latest-version, alternate-index or source-build fallback.
4. Validate **every** archive member before archive-derived writes: traversal,
   absolute/drive/ADS paths, links/reparse points, Windows reserved/trailing-dot
   names, case collisions, member counts and expansion limits. Python tar
   admission/member inventory and approved limits still need implementation;
   its observed member size/count are not a security review. Existing FFmpeg
   extraction ceilings are not a complete installer or disk-budget policy.
5. Materialize the private interpreter and create any venv at its final candidate
   path, without changing PATH/registry/global Python. Install the application
   and exactly the listed wheels from the verified local wheelhouse, offline,
   with hash-required requirements and dependency resolution disabled after
   closure validation. Never allow sdists, editable installs or end-user compiler
   fallback. The bundled pip's existence does not authorize network use.
6. Read back the installed inventory, licenses, exact interpreter version,
   architecture/ABI, import origins and distribution versions. Rehash tool
   binaries/DLLs and reject injection or missing files. Verify installed
   resources/helpers from an unrelated CWD with no checkout/user-site help.
7. On clean **native Windows**, run interpreter/import/DLL checks, exact tool
   version/license/configuration checks, loopback readiness and a tiny synthetic
   CPU render. Independently validate codec, frames, decoded alpha, schema-valid
   result JSON, input immutability and sequential worker execution. Mere
   `--version`, PE inspection, Linux tests or simulated Windows markers are not
   acceptance. Preserve command/exit-code/OS/account/path/digest receipts.
8. Record measured installed/temporary/cache/rollback allocations on their actual
   volumes and obtain numeric budget approval. No promotion/lifecycle behavior
   is implemented by this contract, and no active installation may be modified
   to turn a failed prerequisite into apparent success.

Read-only dependency checking and normal launch must remain network-free. These
requirements describe setup's future obligations; they are not instructions to
run an unimplemented install command or a promise of maintenance support.

## Notices and redistribution gate

The manifest's notice paths identify actual wheel/archive members. Payload
hashes bind those texts; per-notice hashes and retained verbatim bodies are in
this run's receipts. Preserve copyright, permission, disclaimer and attribution
texts, including nested/vendor licenses, rather than replacing them with this
summary or an SPDX label. A later distribution must make them available offline.

Important review findings:

- CPython's archive `python/LICENSE.txt` includes PSF/historical licenses,
  Windows Microsoft Distributable Code conditions and additional bundled terms.
  The provider repository's **MPL-2.0 build-system license is not the aggregate
  CPython binary license**. OpenSSL/libffi/SQLite/Tcl/Tk/pip/vendor and MSVC terms
  require complete payload-specific review; collected notice anchors are not a
  statement that all obligations have been satisfied.
- NumPy's wheel metadata expression is
  `BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0`, but its Windows binary
  `LICENSE.txt` also explicitly identifies OpenBLAS, LAPACK and the GCC runtime
  under `GPL-3.0-or-later WITH GCC-exception-3.1`. Preserve the full text and
  review the exception/source obligations; calling this wheel simply BSD would
  conceal relevant bundled terms.
- Typer's MIT license does not replace `typer/_click/LICENSE.txt` (BSD-3-Clause).
  mdurl and markdown-it-py also retain upstream-derived notices. Pydantic-core's
  MIT metadata is not a substitute for a complete native/Rust dependency audit.
- FFmpeg's GPLv3 recipe, dependencies, corresponding complete source/build
  recipes and applicable offer/delivery obligations need an approved compliance
  route. A process boundary, download-on-demand proposal, or a link to generic
  FFmpeg source does **not** establish compliance. The 9.0.2 release tarball is
  not asserted to be the complete corresponding source of this later build.

There is **no redistribution approval** for the selected aggregate. No binary,
codec, archive or notice bundle was vendored into Git, and no public package was
produced. Separate product license/delivery decisions must also be resolved.

## Size observations, not promises

| Quantity | Observed bytes | Meaning |
| --- | ---: | --- |
| Private Python archive | 22,379,892 | downloaded and hashed |
| Python regular-file member sizes | 64,420,628 | tar inventory sum, not installed allocation |
| Runtime wheels | 17,012,490 | downloaded and hashed |
| Wheel expanded member sizes | 56,412,638 | ZIP inventory sum, not installed allocation |
| FFmpeg archive | 85,920,857 | fresh upstream metadata matching existing lock |
| Selected dependency download total | 125,313,239 | Python + wheels + FFmpeg only |

The total excludes the application wheel, delivery ZIP, independently selected
bootstrap, setup logs/temp/cache overhead, venv/bytecode and retained versions.
No native installed active size, rollback size or peak installation size has
been measured. FFmpeg expanded size was not measured here. Its existing
250,000,000-byte extraction ceiling is a bound, not a footprint measurement or
an approved install budget. Free-space admission must eventually include old
and candidate runtime, rollback, staging and caches, and preserve render safety
reserves. Numeric budget approval remains blocked.

## Evidence and offline regression

Evidence run:
`/home/linuch/waveform-browser-work/analysis/waveform-installed-runtime-20261208T122417Z-44b5e47e/`.
All fetched payloads/notices/source responses are under `runtime-provenance/`;
they are analysis artifacts outside Git, not installed dependencies. Normal
caches and environments are not evidence locations. Metadata acquisition was
performed on 2026-12-08 UTC on Linux; no Windows executable was run.

- `metadata-receipts.json`: URLs, retrieval timestamps, response headers, status,
  body sizes and SHA-256 for versioned PyPI and Python/FFmpeg release metadata.
  Python's `latest` endpoint was used only for discovery; the selected release
  URL and provider commit are frozen in the draft.
- `wheel-verification.json`, `wheel-notices/`: actual downloaded wheel identities,
  embedded dependency metadata, per-notice hashes and verbatim notice bodies.
- `python-verification.json`, `python-notices/`: actual archive/hash/member-size
  verification, binary hash observations and collected notice bodies.
- `manifest-evidence-audit.json`: final draft-to-payload/metadata/notice comparison,
  active Windows wheel requirement/specifier checks and evidence file digests;
  all passed without executing a Windows binary.
- `license-source-receipts.json`, `additional-source-receipts.json` and source
  responses: provider/source license and commit/recipe facts. Initial guessed
  documentation/script paths returned 404; retained errors are not substituted
  with invented contents. Provider tree lookup located the actual GPL recipe.

`tests/unit/test_windows_runtime_manifest.py` is an **offline consistency gate**:
Windows marker closure against committed `uv.lock`, compatible CPython 3.12 x64
wheel tags, exact names/URLs/versions/hashes/byte counts, explicit Python/media
pins, digest/shape checks and blocked/unmeasured status. It neither contacts the
network nor qualifies Windows binaries. Run it with:

```text
uv run --no-sync pytest tests/unit/test_windows_runtime_manifest.py -q
```

This task exercised that module: **4 passed**; focused Ruff and mypy checks also
passed. Availability, metadata agreement and payload integrity are distinct
from publisher approval, complete license compliance, native execution,
installation lifecycle acceptance and owner-machine usability approval.
