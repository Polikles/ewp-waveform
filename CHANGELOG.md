# Changelog

## Unreleased

- Add Ribbon Aurora with independent per-file color, a luminous contour,
  seven moving strands and a fading reflection on transparent ProRes 4444.

- Protect a saved queue, plans, profiles and history from a second local GUI
  process, including during shutdown. Independent data folders still work.

- Name profiles and queue plans in the app even when the browser blocks
  JavaScript prompts. Give the profile selector a full row.

- Add opt-in scaled and center-weighted ribbons with linear visual gain,
  reduced vertical margins and verified CPU ribbon-lut finishing in the GUI.

- Save and restore named queue plans and render settings. Remove one batch or
  clear history without deleting files. Keep Explorer buttons in place.

- Group verified GUI MOV, JSON and optional MP4 files under one batch output
  folder. Keep previous queues across runs and the active tab across refresh.
- Use the original EwP gear, decimal GB, metadata-only file drops and
  foreground requests for Explorer. Clarify branding rights in License §17.1.

- Recover local drafts, accepted jobs, profiles and the last queue. Add an
  explicit queue table, work and results tabs, measured frame progress, Windows
  result selection, a disk plan and a configurable reserve of at least 10 GiB.
- Add the six EwP Brand® choices, optional quiet motion on production Refined
  Ribbon, and silent dark MP4 previews derived from the validated MOV.
- Confirm dropped paths without uploading audio. Recover Windows dialogs after
  disconnects, mark repeated jobs, skip duplicates and preserve form errors.
- Ignore spaces immediately around the grouping separator in project/track IDs
  so names such as `Episode 01 - voice.wav` publish correctly on Windows.

- Replace separate browser queues with one ordered list. Add Windows single and
  multi-selection by path, local folder checkboxes, PL/EN controls, shared defaults
  and per-file preset and color choices. The approved Refined Ribbon preset
  retains CPU ribbon-lut in mixed queues. The CLI contract is unchanged.
- Decode FFprobe output as UTF-8 on Windows, including paths containing Polish letters.

### Internal Windows evaluation build B (0.8.0)

- Fix Windows installation with the pinned CPython archive by honoring the
  first NUL terminator in USTAR name and prefix fields.
- Reinstall the bundled pip wheel offline during Windows setup so launcher
  paths and package hashes match the final private runtime during rendering.
- Add an ordered same-style browser queue using the saved sequential CPU / ProRes
  4444 / ribbon-lut recipe. Keep the two-entry mixed-style and CLI interfaces.
  Include per-entry log paths and verify the production recipe in the setup smoke.

### Internal Windows evaluation baseline A (0.7.0)

- Add Quick update using reviewed local payloads, verify the next version at its
  final path, then switch the active selection under the existing lifetime lock.
  Preserve WaveformData byte-for-byte, separate from setup diagnostics.

- Add the first internal Windows 11 x64 per-user PowerShell installer slice:
  explicit setup, read-only dependency check and offline private-runtime launch,
  final-path version candidates and verification before activation. Separate
  writable WaveformData folders from versioned application files. Offer a fresh
  installed-GUI output child without changing CLI output defaults; preserve
  readable Unicode preset filenames and existing visual identities. Repair,
  rollback, removal, redistribution approval and native Windows
  qualification remain outside this slice. See docs/28-windows-installer.md.

- Support non-editable installed runtime entry points from unrelated directories:
  package built-in resources and runtime verification data, share production
  module helpers, and allow trusted explicit GUI media-tool selection. Preserve
  the saved CPU/ProRes ribbon-LUT and sequential mixed-style GUI policies.
  Add a clean-environment wheel acceptance probe and a draft pinned Windows x64
  runtime/acquisition manifest. Native Windows qualification and installer
  install/update/repair/rollback/uninstall remain separate following tasks.

- Clear the GUI's separate connection-loss alert on the first successful state
  poll, restore queue-appropriate controls and retain genuine errors. Preserve
  exact nonempty input/destination path text and output folder whitespace while
  rejecting whitespace-only fields. Show concise actionable render failures with
  retained local log paths instead of child tracebacks; keep full diagnostics on
  disk and continue the valid sibling after a corrupt WAV.

- Add a loopback-only local browser interface for two WAV/MP3 files, independent
  existing visual presets and a fresh destination. A background application
  controller reuses the established sequential CPU production queue; polling
  shows per-entry states, readable failures and validated MOV/result JSON paths.
  Preserve explicit-job non-LUT and saved `--audio` CPU/ribbon-lut behavior.
  No renderer, visual preset, Windows package, GPU promotion or public release.

- Preserve failure scope across production settings/readback subprocesses. Only
  explicitly certified missing/malformed/unsupported configuration selections
  remain entry-local; child-side storage errors and unclassified helper failures
  stop further dispatch. Treat all publication-readback failures conservatively
  as global, preserving earlier publications and the ordinary rendering path.

- Add repeated `--job AUDIO PRESET` pairs to the sequential production launcher,
  mutually exclusive with legacy `--audio`. Select existing named/saved visual
  presets per entry, with a serial CPU/non-LUT default supporting refined ribbon
  and Moving mouth. Optional explicit-job `--performance` accepts serial profiles
  without silently rewriting incompatible selections. Retain requested/effective
  preset provenance and policy-aware publication readback. Preserve repeated
  `--audio`'s saved production CPU/ProRes4444 `ribbon-lut` path, queue ordering,
  failure isolation and global fail-closed rules; no new renderer, visual default,
  concurrency or Windows/GPU/full-media qualification.

- Add a bounded synthetic CPU integration smoke for independent ordinary jobs
  run sequentially versus externally concurrently. Check output/alpha/timing
  equivalence and local input-failure independence without adding production
  queue concurrency or claiming a throughput gain; Windows/GPU checks stay target-only.

- Fail closed in the sequential production queue on storage/evidence I/O errors,
  including supervisor result persistence and failure-log writes. Keep missing or
  unreadable source files input-local, retain completed outputs and report entries
  not attempted after a global refusal. Document longer queues and keep parallel
  CPU/GPU processing a separate future experiment.

- Accept repeated `--audio` options in the saved refined-ribbon production
  launcher. Process selected files sequentially through ordinary CPU/ProRes 4444
  `ribbon-lut`, with independent MOVs, results and logs. Preserve completed
  outputs after an input failure and report partial success with exit code 6.

- Close the saved single-file refined-ribbon pass around the existing CPU command:
  document completed full CPU/CUDA report `cf7c9a5277e5`, its n1/side AB limits,
  exact output identities and separate native Windows Resolve import/display
  acceptance. Recommend prepared-runtime ordinary Windows production without
  changing code, appearance or other-style defaults. Keep CUDA opt-in, full CUDA
  native assessment and multi-file/context-amortization work deferred; no closing
  render or benchmark replay is needed. Earlier preparation entries below retain
  their historical implementation scope, not current target-result status.

- Add standalone `--compare-cpu-cuda-full`: exactly one full-source CPU-LUT control
  then one combined CUDA-FIR candidate through the existing serial service, with
  explicit12GiB growth/10GiB reserve admission, complete-source normalization and
  history, independent native MOV checks and ordered final one-frame batch proof.
  Preserve the existing short4/gated32 defaults, ordinary Windows CPU command and
  appearance. Report n=1 service/cold-worker costs descriptively without subtracting
  qualification or claiming a backend winner. Retain complete JSON/Markdown even
  when bounded diagnostic ZIP packaging refuses. Record the supplied completed
  P4326f8e matched short campaign separately; full NVIDIA execution remains target-only.

- Record supplied November15 native Windows full production/Resolve import-display
  acceptance and completed RTX3090 combined-CUDA campaign as curated evidence,
  without inferring unavailable Windows commit/MOV hash or broader acceptance.
  Add the focused `--compare-cpu-cuda` campaign: fresh CPU serial/LUT versus combined
  CUDA through the actual service, same saved production look/interpreter/tools,
  disabled caches, same-side exact repeat oracles and gated4/32s ABBA only.
  Preserve independent qualification and explicit recursive-blur/FIR distinction;
  actual matched NVIDIA timings and native experimental Resolve gates stay target-only.

- Preserve native Windows input/output paths through ordinary CLI discovery instead
  of rewriting drive paths to `/mnt/...`; retain Linux/WSL drive conversion and
  native `/mnt/...` inputs, including quoted paths with spaces. Production-helper
  failures now report the child return code and available error/stdout/stderr.
  Linux synthetic launcher coverage and platform simulations are not native
  Windows execution qualification; appearance and rendering policy are unchanged.

- Keep combined CUDA campaign scheduling stdlib-only, moving rendering imports
  into the selected worker. Preserve full chained failure traceback, failing
  stage/frame and actual interpreter identity in future diagnostic exports.
  The existing CUDA-only4/32s command avoids repeating the CPU shortlist.
- Add read-only `scripts/authenticate_retained_success.py`: independently check
  retained successful CPU terminals and exact artifact bytes into a new report,
  preserving original FAILED/SALVAGED statuses and separating reused validation
  from fresh timing. Missing original records/media remain ineligible.

- Add `scripts/render_refined_ribbon.py`, a reuse-only, no-activation Windows/WSL
  helper for one ordinary full-file CPU serial/LUT render, separate from experimental
  `--full`/CUDA campaigns. Commit the explicit selected refined-ribbon visual
  variant and application config; retain the existing `ribbon-lut` execution policy.
  Use fresh nonoverwriting output/work/log roots, existing verified Python/tools,
  bounded process-tree supervision and read-back of validated publication. Cover
  tiny actual ordinary-CLI output, fractional alpha, source preservation and refusal;
  no new full render, Windows/GPU qualification or universal speedup is implied.

- Reduce exact stationary interpolation-coordinate work and raster floating coverage
  to interval boundaries, retaining output/appearance identity, multitap reductions
  and exotic/nonfinite fallbacks. Current combined32s service gain is modest;
  field-rewrite and threaded-lookahead negatives are retained, not promoted.

- Retain usable experiment Markdown and separate full/critical JSON when the bounded
  diagnostic packet refuses oversize data; record packaging independently from
  render outcomes. Add read-only report regeneration from retained records.
- Accept direct ribbon-LUT executable aliases only on verified filesystem identity,
  preserving command/geometry guards. Mark unperformed direct pre-encode lossless
  proofs as unknown, distinct from failed comparisons and reference-master equality.
- Add a focused `--optimize-single-file` current-code service campaign for serial
  GEQ/LUT shorts, jobs2/jobs1 GEQ32 and serial LUT32, with optional independent CUDA
  combined4/32. Keep the existing individual experiments separately selectable.
- Add the bounded opt-in FIR serial-service adapter and CUDA-only
  `--cuda-combined [--cuda-combined-service32]` campaign: device RGBA8, within-file
  batch2 and ordinary completed timing. Include initialization and per-encode
  qualification in matched service wall; keep external checks/cold envelopes
  distinct. CPU Torch tests do not establish native CUDA performance or acceptance.

- Add the opt-in `ribbon-lut` CPU ProRes execution profile, preserving the exact
  ribbon finish through runtime-qualified LUT tables, including spawn workers.
  Qualify per encode inside service wall, retain worker diagnostics in results,
  and refuse unsupported routes; existing execution defaults remain unchanged.

- Restrict finite mirrored-contour coverage and alpha conversion to rows touched
  by nonempty intervals, retaining the complete owned uint8 mask, original tap
  reduction/arithmetic, center line, full-grid fallbacks and appearance identity.

- Reuse private contour coverage scratch for subtraction, clipping and alpha
  conversion, and avoid an unused initial alpha plane. Preserve raster arithmetic,
  exact output pixels, appearance identity and independent per-call results.

- Tolerate verified descendant disappearance during active isolated installation
  with bounded storage resampling, retained incomplete samples and strict final
  reconciliation. Keep persistent-root/permission failures fail-closed and report
  storage-observation failures separately from actual resource-limit refusals.
- Discover and independently verify retained preparations across recipe-key
  changes before acquiring another interpreter; retain selection diagnostics and
  preserve changed environments and historical failures without repair.
- Make missing-uv startup errors platform-actionable with an exact rerun and
  explicit PATH-neutral isolated uv/runtime preparation. Admit dependency capacity
  before downloads using separate installation/cache versus render policies.
- Globally deduplicate overlapping/hardlinked allocation accounting and report
  logical versus allocated bytes. Reverify/reuse lock/interpreter/platform/backend
  keyed dependency preparations and pinned FFmpeg across campaigns, including
  independent verification of environments retained by failed runs. Preserve all
  attempts and production defaults; no native Windows/CUDA qualification implied.
- Preserve optional-failure isolation through damaged worker evidence and qualify
  matched NumPy controls in the interpreter that actually runs each comparison.
  Global resource/ownership refusals remain explicit no-further-dispatch gates.
- Retain complete compact diagnostic structure despite large stderr, distinguish
  inventory observations from qualification checks, and explain per-case failures.
- Add per-frame/spatial Vulkan blur metrics and a diagnostic-only padded boundary
  control without changing reference pixels or tolerances. The reported RTX tiny
  mismatch remains pending target diagnosis; a production-size pass does not hide it.

## [0.6.0] - 2026-11-13

- Add a platform-neutral opt-in experiment workflow for WSL and native Windows,
  with original-environment capture, independent backend qualification,
  same-build CPU controls and retained partial-failure diagnostics. Keep the WSL
  command as a compatibility entry and maintain one canonical `EXPERIMENTS.md`.
- Add an explicitly output-changing finite-Gaussian CPU oracle/CUDA finishing
  prototype, transfer attribution and visible CPU ProRes encoding. It remains
  experimental; no numerical metric promotes appearance or production defaults.
- Preserve the operator's actual successful WSL CPU reference and failed GPU
  campaigns, including the unresolved Dozen upload/format-negotiation failure.
  Exact upgraded WSL release/device capabilities require target inventory.
- Permit native Windows development/testing/execution; Ubuntu remains a reference,
  not a platform mandate. Missing Unix resource telemetry is explicitly unavailable
  on Windows rather than preventing application imports.
- GUI/additional styles remain future work. No release/tag, global tool/driver
  replacement, hardware execution success or Resolve qualification is implied.

## [0.5.0] - 2026-11-13

- Add one complete standard-library-first WSL experiment entry point and one
  canonical operator guide. Capture the original host/tool inventory before
  selecting the project environment; freeze installed-tool baselines separately
  from same-build CPU/GPU controls and manage optional isolated builds internally.
- Retain failures and safe source/input/tool-bound continuation, automatic external
  directories, validation/views and an exact main report path on partial failures.
- Permit explicit observed installed-tool provenance without pretending a system
  installation has a pinned-source build receipt. Reuse authenticated full-media
  validation only for byte-identical full MOVs; keep fresh rendering measurements
  and verification costs separate. Record service CPU and sampled process behavior.
- No production rendering/default/appearance change, release/tag, driver/global
  installation or WSL/RTX3090/Resolve qualification is implied.

## [0.4.1] - 2026-11-12

- Correct opt-in WSL experiment export usability with immutable human-readable
  Markdown alongside JSON/CSV, a returned report handle and exact serialized-byte
  admission for all four export files. Include scoped paired wall-time changes,
  repetition limits, separate cost/acceptance axes and hash-deduplicated visual
  artifact navigation. No media execution, default/render/performance change or
  WSL/GPU/Resolve qualification is implied.
- Add checksum-pinned retained-JSON diagnostic presentation without weakening
  live session/source/ledger guards; historical media is explicitly unverified.
- Keep all cost-table rows contiguous and retain late views comparison validation
  in either pair order. Lead with all-cell status/cost/validation, compact identity
  and paired results; preserve full provenance in an appendix. Escape recorded
  inline diagnostics and reject extra retained pair members; no approval is inferred.

## [0.4.0] - 2026-11-12

- Add the opt-in checkout-delivered WSL CPU/GPU experiment suite: stock-service
  full reference/production32, same-host CPU controls, Vulkan transfer/blur/ProRes
  and conditional shared-buffer CPU/GPU FFV1, runtime probes, strict decode/alpha
  checks, immutable resume, viewing artifacts and JSON/CSV export.
- Version finite manifests/schema, authenticated historical VM reference and a
  separately pinned FFmpeg source-build helper. No binary/tool/driver installation,
  production GPU selection or canonical default/output-contract change.
- Target WSL/GPU execution and all output-changing visual/Studio promotion remain
  pending until actually performed; source implementation is not target qualification.

## [0.3.1] - 2026-11-12

- Reuse exact refined-ribbon frame-local texture descriptors in a bounded,
  sequence-identity-scoped memo. Arithmetic, history, noise origins, finishing,
  output contracts and default appearance are unchanged.
- VM-bounded matched service screens retain byte-identical MOVs across speech,
  quiet, onset and 32-second pool execution. Full-source qualification remains
  capacity-pending; short results are not a whole-episode speedup claim.

## [0.3.0] - 2026-11-11

Internal opt-in experiment-tooling increment; no public release/tag, dependency
update, default renderer change or unassessed output-profile promotion.

### Added

- Reproducible bounded CPU experiment tooling with frozen source/input/settings,
  shared pre-encode fixture provenance, effective-factor checks, append-only
  attempts, counterbalanced sequential execution and resumable reporting.
- Separate transparent masters, correctly composited viewing copies and labelled
  comparison proxies with setup/render/proxy/view/verification costs distinguished.
- Portable discovery/target-probe preparation and explicit unrun GPU/WSL/Windows
  recipes; advertised capability does not imply runtime or Resolve compatibility.
- Explicit exact-versus-approximation acceptance guidance. Technical validity cannot
  approve appearance; unchanged default-path oracles and media holds remain.

### Operator observation

- The optimized 0.2.1 MOV reportedly looks correct in DaVinciResolve Studio; screenshot
  reported supplied. Bounded observation only, not exhaustive/NLE-profile-wide
  qualification, download confirmation or cleanup authority.

## [0.2.1] - 2026-11-11

Internal compatible ribbon-finishing optimization; not a public release, package
publication, tag or whole-production performance qualification.

### Changed

- Guard the independent horizon geq expression by its exact intersecting pixel-row
  support, skipping coverage arithmetic only where coverage is zero. Preserve the
  original expression on intersecting rows, reflected `lum(X,Y)` sampling and
  default interpolation. Keep the legacy expression for inactive/zero-thickness
  lines and full-support cases. All formats, encoder/thread settings, visual/reuse
  contracts and other styles remain unchanged.
- Add compact boundary tests for gray/RGBA, both automatic foreground colors,
  glow, overscan/downsampling, odd/even heights, inactive and fractional/full line
  support and reflection endpoints. Compare actual canonical RGBA, native 10-bit
  encoder-input and decoded 12-bit ProRes buffers exactly, including alpha.
- Align current source/lock/example/documentation version declarations to 0.2.1;
  retain historical entries and separate production comparison/acceptance gates.

## [0.2.0] - 2026-11-11

Internal development integration of the accepted task chain; not a public release,
package publication or tag. New functionality receives a minor increment under the
existing pre-1.0 policy. This metadata/documentation commit changes no renderer
algorithm, dependency resolution or media artifact.

### Added and changed

- Integrate opt-in `iuris-ribbon-fixed` and `iuris-ribbon-refined`; the final refined
  ribbon is `filled-ribbon-v2` mapping7: a stationary, irregular speech-activity
  amplitude field, not faithful frequency position or speaker identification.
- Preserve `iuris-moving-mouth` / `moving-mouth-v1` as a separate revision4 style,
  additional to the four reference variants, with its original bounded short-look
  acceptance. Shared analysis/raster/encoder foundations and legacy defaults remain.
- Include selectable detail, brand color, glow, height and thickness, plus validated
  optional coherent visual noise, idle activity, rate and seed controls. Effective
  appearance settings participate in planning and output/reuse identity.
- Include independent lower-body/halo reflection alpha and horizon enable, opacity
  and centered extent, with final-pixel baseline thickness; explicit dark/light-
  background foreground modes and auto/custom color policy keep production assets
  transparent rather than baking in a background.
- Include production one/two-worker, canonical PNG/decoded ProRes appearance
  regression coverage for reflection, horizon and silence, with straight-alpha
  interpretation and full-source versus cropped-analysis context documented.

### Documentation and scope

- Document the external straight-alpha full-master MOV-to-MP4 viewing-copy workflow
  with exact cadence/count and no-overwrite safeguards; transparent masters remain
  unchanged. Bounded operator feedback on 2026-11-11: both full-length MP4 viewing
  copies look correct and the transparent MOV inspected in Resolve displays
  correctly there. This is not separate inspection of both masters, exhaustive
  frame-by-frame review, performance acceptance, release approval, download
  confirmation or cleanup authority.
- Align current version declarations and navigation; require prompt accepted-task
  main integration/publication after applicable checks, separate independent review
  and required visual assessment, regular non-force working-branch pushes, and
  future work based on freshly fetched integrated main. Preserve newer/dirty work,
  historical holds and history; packaging/tagging remain separate authorization.
- The next separate task is profiling the accepted mapping7 ribbon from current
  integrated main. Profiling/optimization have not begun here and no new performance
  claim or Rust/native rewrite choice is made. Automatic MP4 companion export,
  Monowave and full separate CLI/GUI manuals remain future work, not implementation.

## Historical development-chain entries — now included in 0.2.0

The entries below were recorded at intermediate development checkpoints before
integration on 2026-11-11. Their pending/rejected assessments, revision choices and
"no version change" statements are dated history, not the final selected source or
current acceptance scope. The retained `Unreleased` heading belongs to that
historical chain; those entries are now included in 0.2.0. Existing text and older
version claims are preserved rather than retrospectively rewritten.

- Filled ribbon: protect real one/two-worker production reflection, horizon and silence appearance; clarify existing straight-alpha interpretation and full/cropped analysis context. No renderer, appearance-setting or version change.

- Filled ribbon: explicit dark-background/light-background foreground modes with auto/custom color policy; transparent output and geometry preserved.

- Filled ribbon: independent lower body/halo alpha and centered horizon opacity/extent/enable; existing stroke_width remains final-pixel baseline thickness. Mapping7 and other styles preserved.

- Refined ribbon mapping7: irregular amplitude field, validated optional coherent noise/idle/rate/seed controls; exact Moving mouth and legacy defaults preserved. Future-only Mexican-wave/speaker-annotation proposals documented.

The project follows Semantic Versioning. Development is an internal beta; there is no public release. Product versioning is independent of raster, recipe, result-schema and orchestration versions. See `Instructions/runbook.md` for the development-version and compatibility policy.

## Unreleased

### Documentation

- Document bounded full-length MP4/Resolve observations and the verified full-master
  straight-alpha MOV-to-MP4 workflow, preserving exact cadence/count and no-overwrite
  safeguards. Transparent masters and runtime behavior are unchanged.
- Retain future optional MP4 companion export and separate CLI/GUI manuals; add the
  future-only Monowave style proposal without changing other styles or public options.

### Changed
- Refined filled ribbon mapping revision6 uses seven overlapping causal audio
  envelopes with independently evolving local lobe heights and widths, minority
  broadband support and pause gating. Preserve separate Moving mouth revision4,
  appearance controls and legacy/v1; new ribbon operator assessment pending.

### Added
- Additional `iuris-moving-mouth` / `moving-mouth-v1` preserves revision-4 activity
  behavior independently of evolving filled ribbon. Shared controls/pipeline; the
  supplied short-look acceptance is not full-episode/NLE/performance qualification.

### Fixed

- Replace refined ribbon's frequency-position-led silhouette with a stationary
  designed midpoint-organized speech-activity carrier. Existing broadband activity
  controls current height; bounded audio-derived detail has a separate calmer finite
  response, without collapsing weak-band regions, random animation, panning or peak
  tracking. Preserve selectable detail/color/glow/height/thickness and legacy/v1;
  bump only refined mapping identity to revision 4. No new public control/version.
- Preserve the revision-3 centering attempt as REQUEST_CHANGES: monotone spectral
  midpoint did not establish the actual-audio compositional target. The new activity
  target is separately clarified; technical checks are not operator motion/NLE or
  full-style acceptance.

- Refined ribbon v2 now rejects incomplete explicit frequency-bound pairs in saved
  presets and its JSON Schema before planning. Tighten only its waveform color
  schema to six digits and document glow-color equality as runtime semantic
  validation. Preserve legacy admission, rendering recipes and preset bytes.

### Added

- Opt-in `iuris-ribbon-refined` with validated smooth/balanced/detailed audio-derived
  contours, five named brand colors, existing glow levels, height and baseline
  thickness controls shared by TOML/service/CLI. Explicit overrides reach rendering,
  planning and identity; unsupported requests fail. Preserve v1 and legacy defaults,
  palettes, visual-contract oracles and version. Record general selectable-appearance
  requirement; no UI, full-episode production or automatic main integration.

### Added

- Opt-in experimental `iuris-ribbon-fixed` visual preset: continuous pale-cyan
  filled contours, stationary midpoint-organized activity and high glow, reusing
  the optimized center-out VisualField/ribbon/alpha pipeline. A validated named
  visual profile participates in effective appearance identity. Existing presets,
  default selections, raster contracts and product version remain unchanged.
  Add bounded alpha, reuse, immutability, representation and worker-equivalence
  coverage; appearance/Resolve acceptance and full renders remain separate gates.

## [0.1.4] - 2026-11-09

### Changed

- Vectorize fixed-axis gapless span preparation and fractional-edge coverage
  for eligible batches, retaining exact scalar coverage and RGB/alpha tie
  semantics. Keep bounded 64-row interior tiles, scalar fallback for ineligible
  batches and general-span behavior. Visual contracts, render identity and
  public interfaces remain unchanged; no dependency change.

## [0.1.3] - 2026-11-09

### Changed

- Batch opaque gapless envelope column interiors in bounded 64-row raster tiles,
  preserving scalar fractional-edge coverage, RGB/alpha tie rules and invalid-
  geometry fallback behavior. Gapped spans, visual contract, appearance recipes,
  render identity and public interfaces remain unchanged; no dependency change.

- Dispatch the existing FFmpeg fixed-axis and scroll implementations through a
  narrow internal protocol and immutable built-in adapters. Keep common lifecycle,
  raw option transport, live helper/worker compatibility and public interfaces;
  preserve selection, invocation/publication order, identity and visual oracles.
  No public plugins, new capability, visual fix or performance claim.

- Extract the maintained fixed-axis option/frame/field/cache/worker/parallel-encode/
  concat pipeline into `application.render_fixed`. Preserve live helper and spawn
  compatibility seams, original reports/publication failure ordering, all existing
  analysis/raster/cache/identity behavior and public interfaces. Lifecycle and
  scroll implementations are unchanged; no registry, visual fix or performance
  claim is introduced.

- Extract the existing time-scroll envelope/chunk/checkpoint/scheduling/concat
  pipeline into `application.render_scroll`, retaining live helper and spawn-worker
  compatibility forwards. Preserve analysis/raster/style/opacity, continuity,
  resume/failure reports, identity and public interfaces. Fixed-axis rendering and
  final publication/lifecycle stay in place; no behavior fix or performance claim.

- Extract the existing render destination/workdir/validation/publication/cleanup
  and job-result lifecycle behind an internal typed application boundary. Preserve
  legacy helper/import/patch seams, SKIP/force and recovery policy, direct-move
  ordering and existing partial-publication/failure behavior. Scroll/fixed-axis
  pipelines, production validation strength, identity, schemas and public APIs
  are unchanged; this does not implement atomic publication or rollback.

- Introduce an internal typed render execution boundary while retaining the legacy
  render/service interfaces, raw option values, result dictionary identity and
  service/benchmark patch seams. Orchestration and worker helpers stay in place;
  no lifecycle, algorithm, visual-contract, identity, schema or version change.

### Fixed

- Benchmark manifests retain optional per-input start/duration seconds through
  planning, production rendering and reporting. Dry-run exposes requested/effective
  bounds; estimates use the effective interval. Invalid or empty intervals reject
  before allocation; EOF truncation and interval-sensitive identity reuse the
  existing production path. Full-source manifests retain their behavior.

- Correct benchmark cell isolation and reporting: validated PROCESS-only throughput,
  effective clip duration, separate planned/runtime outcomes, honest timer/feed/worker
  scope, and explicit unavailable resource measurements. Renderer behavior unchanged;
  no speedup claim.

### Documentation

Documentation clarification (no runtime or version change): per-track independent
assets, baseline/optimization/refinement sequence, complete per-style s0e00 acceptance,
transparent-content verification and exact-identity download/comparison retention.
Yellow remains unresolved; presets, visual fixtures and historical receipts unchanged.

## [0.1.2] - 2026-11-04

### Fixed

- Production output validation rejects malformed, incomplete, wrong-size or
  non-RGBA PNG sequences, including gaps and damaged later frames. Missing PNG
  work output can no longer become a successful job. Valid outputs remain reusable.
- ProRes reuse/publication now checks FPS, duration, known frame count, 4444
  profile/alpha and first-frame readability as well as dimensions. This sampled
  MOV check is not a full decode or arbitrary-corruption guarantee. No renderer,
  visual baseline, output lifecycle or dependency change.

## [0.1.1] - 2026-11-04

### Documentation

- Correct clip commands (`preview`/`dry-run`, not `render`) and distinguish scroll,
  legacy spectrum and thresholded field parallelism. Align internal checkout/uv
  installation, current environment/version and future QA boundaries without
  claiming new deployment/platform qualification or new performance measurements.

### Fixed

- Planning/dry-run no longer creates the output root. Capacity warnings inspect an
  existing ancestor without changing destinations; unavailable space checks report
  `W_OUTPUT_SPACE`. Normal render directory creation remains supported.

## 0.1.0 — 2026-11-04 (local development baseline; not a public release)

First assigned development baseline after the accepted MVP and identity correction; previous development snapshots all declared 0.0.0. This single minor increment includes the accumulated changes below, rather than a second bump for the same accepted work. The frequency identity migration is a bug correction with intentional persisted-output reuse invalidation, not an incompatible public API or raster change. Old assets are retained; frequency jobs rerender. Raster v13, appearance recipe v1 and results schema v1 remain separate and unchanged.

### Changed

- Roadmap separates configuration-only saved visual variants from later executable geometry extensions and orders customization after built-in regression baselines and render-pipeline optimization.
- Classic time-scroll rendering fills its former empty gaps with configurable lower-opacity bars (`signal.classic_alternate_opacity`, default 0.25) to reduce motion strobing while preserving the jagged envelope. Preset, benchmark, and application API overrides operate on resolved copies.
- Visual contract version 13 invalidates pre-baseline render identities after the classic opacity and fixed-axis segmented geometry changes.
- MASK_FAST colorize writes RGB 0 on transparent pixels so ProRes playback is not a solid fill when a player ignores alpha.
- Field-ribbon encode selects a RenderPlan below VisualField. Monochrome ribbon and mirrored bars both use MASK_FAST when effects allow; RGBA_2D remains the reference fallback (`--path rgba_2d`).
- `render(..., waveform_color=)` overrides stroke/glow color per track. Example palettes: white `#FFFFFF`, blue `#6E7BA7`.
- Fixed-axis `classic_ticks` geometry: thin sparse bars, low glow, same VisualField as ribbon/mirrored bars.
- Default mirrored-line combo is thin bars (5 px), open gap (7 px), alternating `#C7E6EC`/`#6E7BA7`, and a 2 px center stroke. Other combinations remain selectable via bar_* kwargs.
- Mirrored bars support thickness/gap, optional alternating colors (RGBA_2D), and a full-width center stroke. Monochrome stays MASK_FAST.
- Fixed-axis VisualField can draw stationary mirrored bars (`field_geometry=mirrored_bars`) from the same analysis as the filled ribbon. Bar layout can be period, equal-count, or one bar per VisualField slot.
- Fixed-axis ribbon default supersample is 2× (`RIBBON_SUPERSAMPLE`). Scroll raster stays 12×. Restore the 12× ribbon with `ribbon_supersample=12` or `RIBBON_SUPERSAMPLE_BASELINE`.
- Spectrum analysis uses NumPy `rfft` on PCM loaded once (batched windows, precomputed band/tilt weights). Runtime dependency: `numpy==2.5.3`.

### Added

- Fixed-axis segmented impulse geometry clips a stationary cell grid by the shared centered smooth VisualField contour, preserving the base shape while adding horizontal and vertical separation.
- Fixed-axis mirrored bars from the same VisualField as the filled ribbon (`field_geometry=mirrored_bars`, default width 5 / gap 3). A/B script: `scripts/spectrum_field_ab.py`.
- Phase timers on the field-ribbon path (`decode`, `frequency_span`, `spectral_analysis`, `visual_field`, `raster`, `ffmpeg_feed`, `ffmpeg_wait`). Bench script: `scripts/perf_ribbon.py`.
- Deterministic analysis cache keyed by source identity and analysis settings only (not VisualField mapping, glow, or ribbon style). Override directory with `EWP_ANALYSIS_CACHE`.
- Field-ribbon process-pool encode for clips of at least 1800 frames (~30 s at 60 fps). Shorter clips stay on the fused single-process generator; `jobs=2` was slower on an 8 s preview.
- Center-out shoulders: the central Gaussian continues under the first side slots as a floor so the ribbon does not neck between center and side lobes.
- Center-out VisualField: 11-slot broadband unimodal core; side spectral lobes scaled to stay under 0.9× the center apex.
- Center-out VisualField uses a 7-slot unimodal core from one shared RMS mix; side bands start outside the core so the center is one apex, not two shoulders.
- Visual pipeline split: AnalysisFrame → static VisualField → filled-ribbon renderer. 65-slot center-out mapping (one visual center). Script: `scripts/spectrum_field_ribbon.py`. Old recentered/fold modes remain.
- Static center-out fold of 64 spectral bands (X slots never move). Temporal-envelope experiment rejected: X must be stationary. Script: `scripts/spectrum_fold_abc.py`.
- Centered temporal-envelope visual experiment (1.5 s RMS / RMS+peak) vs recentered 64-band spectrum. Script: `scripts/spectrum_envelope_abc.py`.
- Spectrum layout experiment: dominant-region recenter + optional edge taper on the 64-band B mapping. Script: `scripts/spectrum_layout_abc.py`.
- Spectrum mapping experiment: 32/64 log-RMS bands, tilt, and compression before the existing contour. Production mapping unchanged. Script: `scripts/spectrum_mapping_abc.py`.
- Spectrum log-Hz spatial-scale experiment: true Gaussian LPF at 1× / 2× / 3.5× current σ, contour raster on. Production still uses 3-box spatial smoothing. Script: `scripts/spectrum_spatial_abc.py`.
- Spectrum contour raster experiment (`draw_spectrum_frame`, PCHIP, no peak overshoot) behind an internal flag; production spectrum stays column raster. A/B script: `scripts/spectrum_contour_ab.py`.
- Wall time and real-time factor are first-class performance requirements (`NFR-PERF-005`, `FR-BENCH-016`). The custom renderer must be designed to use available CPU, and later GPU (`NFR-PERF-006`, `FR-BENCH-017`).
- Scroll chunk encode uses `jobs` as a process pool after the global peak is stored. Concat order is unchanged. `jobs=1` and `jobs=2` PNG sequences match. Spectrum remains a single encode.
- Clip start/duration are part of render identity, so an 8 s preview cannot SKIP a full-file dest.
- Progress lines on stderr during hash/decode/chunk/encode.
- Windows drive paths (`D:\\foo`) map to `/mnt/d/foo` on Linux/WSL.
- `W_OUTPUT_SPACE` when output size cannot be estimated or the estimate is close to free space.
- `timestamps.duration_seconds` on per-job and run summaries.
- Operator install + runbook under `Instructions/` (Ubuntu/WSL2, doctor, SKIP/resume, fresh-VM checklist).
- `waveform doctor` checks writable temp dir, free disk, and the encoders/filters the render path actually uses.
- `waveform benchmark dry-run|run` expands a manifest matrix and records wall time / RSS / output size without mutating canonical presets.
- `waveform preset list|show`, `performance list|show`, richer `dry-run` (signature, dests, SKIP/PROCESS), run-level `run_*_results.json`, and `clean --workdirs`.
- Fixed-axis spectrum (`iuris-spectrum`) uses an application log-Hz span: `auto` from source energy or explicit `fmin_hz`/`fmax_hz`, drawn with mirrored bars. Scroll signatures are unchanged.
- Scroll jobs resume from validated workdir checkpoints: reuse completed chunks, reject stale signatures, emit `W_JOB_RESUMED`.
- Envelope jobs split into 60 s logical chunks with window+FIR preroll and FFmpeg copy-concat of published segments (ADR-0006).
- Equivalent-job SKIP: complete dests with a matching signature are skipped, listed in `outputs`, and re-validated; empty leftovers are rerendered.
- Published MOV/PNG are probed for codec, alpha, size, and frame count before publish.
- First identifiable CLI: `waveform doctor|inspect|capabilities|dry-run|preview|render`.
- Frozen exit codes 0/2/3/4/5/6.
- Scrolling RMS envelope renderer (5 s window, mirrored bars, glow) and experimental `showfreqs` spectrum path.
- Scroll path is translation-only of a frozen envelope (no vertical bounce). Auto-gain so speech fills the canvas.
- Operator-adopted scroll default is `iuris-default` as rendered in `*ad0c99b500c0.mov`: 60 fps, dense RMS (oversample 4), temporal-Nyquist sinc LOD (~0.09 cyc/px), shutter 0, 12× raster, medium glow.
- Initial specification baseline.
- Core documentation and ADR set.
- Draft schemas and TOML examples, including an application config schema.
- Repository governance and traceability rules.
- EWP Waveform Community License 1.0, licensing overview, contributor terms, and notices.
- FFmpeg spike note convention under `docs/notes/ffmpeg-spike/`, including an environment and `lavfi` smoke-test record.
- FFmpeg spike synthetic CPU findings: style/glow capability ratings, chunk warm-up seam, 30 s resource sample.
- Speech-cut spike follow-up; 30 and 60 documented as supported production FPS (`FR-RENDER-013`).
- FFmpeg spike analysis of Iuris et Logos reference boards (style names, speaker colors, 1/2/3-speaker layouts).

### Fixed

- Effective fixed-axis appearance now participates in render identity before SKIP/output selection; contour, mapping, field/bar geometry and sampling changes cannot reuse an old look. Frequency identities intentionally migrate to a versioned recipe (also stored in results); time-scroll signatures, raster v13 and analysis-cache behavior are unchanged.
- Unsupported output formats now reject the complete effective request with `E_CONFIG_INVALID` (CLI exit 2) before source/media or output/work/result side effects, including config-derived, mixed and direct-job requests. Supported, repeated and default selections retain their existing behavior and identity.
- Long FFmpeg stdin encodes no longer deadlock when the child fills a piped stderr (stats). Frame progress is logged every 300 frames.
- Dual PNG+ProRes encode no longer concatenates `flags=area` with `split` (`areasplit`).

### Changed

- `waveform doctor` requires `gblur`/`overlay`/`scale` rather than unused `showwaves`/`showfreqs`.
- Merged engineering workflow and legal contribution rules into `CONTRIBUTING.md`.
- Status documents now treat the license as adopted and describe internal betas rather than a release candidate.
- `FR-CLI-005` includes `capabilities`; `FR-CLI-009` covers `preset`, `performance`, `benchmark`, and `clean`.
- Default look is **mirrored** vertical bars + medium glow @ 30 fps per the brand boards. `lowpass=80` rejected. `iuris-default` style is `mirrored`. FFmpeg cannot draw that geometry faithfully yet.
- Visualization domain: time+scroll (current podcast target), time+playhead (later), frequency fixed-axis (second choosable default, `iuris-spectrum`). `FR-STYLE-004`–`006`.

### Fixed

- None.
