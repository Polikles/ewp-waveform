# 99 — Roadmap

No dates are assigned until evidence supports them.

## Active queue and Windows backlog

Record incoming work here **before starting it**, including owner observations,
scope and acceptance checks. Update the same IDs after testing. Keep local
paths, credentials, private media and logs out of the repository. This section
supersedes older status and next-task suggestions below.

### Ribbon Aurora

- [ ] R19. Add the approved Aurora motion study to the GUI with independent
  per-file colors, retaining the centered geometry, luminous contour, layered
  strands and reflection. Preserve existing CPU ribbon-lut styles and signatures.
- [ ] R20. Render both full s0e00 mono files on Windows in one sequential
  Aurora queue, blue for the first speaker and gold for the second. Verify
  color, timing, alpha content, result files, source preservation and previews.

### Owner review of R16 and next work

- [x] R17. The owner accepted both moving ribbon comparisons, scaled and
  centered. Retain the original baseline and the two approved variants.
- [x] G30. Integration gates for the G29 queue and accepted ribbon changes
  passed. Independent review approved f368aec and the follow-up fbdff38.
  Full WSL integration on f368aec passed 273 tests with 14 skipped. After
  anchoring embedded relative paths, fbdff38 passed all eight affected GUI
  integrations, Ruff, mypy and 3,095 unit/regression checks with 54 skips.
  See QA11 for Windows coverage.
- [x] G31. The independent reviewer noted that an embedded caller can pass a
  relative state directory and later change working directories. Pinned that
  path at construction. The new Windows regression test confirmed the saved
  plan remains in the locked folder. The private Windows launcher now checks
  the catalog in memory and leaves the persistent queue to the actual server.
- [x] QA11. The first native run passed 177 checks and failed one installed
  runtime expectation using a literal POSIX string. The corrected test checks
  the same isolated command with a native path containing spaces. The Windows
  rerun passed 179 checks. Three symlink fixtures excluded on Windows passed
  in WSL. Native checks also confirmed case aliases and default vs explicit
  data roots contend, and a junction was refused without touching its target.
- [x] R18. The owner approved the 12-second Ribbon Aurora study shown
  alongside Ribbon Centered. Proceed with R19 and R20.

### Owner review of 2fc209d and automatic checks

- [x] G28. The embedded test browser could not open JavaScript name prompts.
  In-page naming now supports cancellation, overwrite checks and Unicode.
  Confirmed profile replacement, plan copy, reload and cancel in the browser.
  The profile selector uses a full row.
- [x] R15. The owner likes the scaled and centered still previews. Retain
  both choices and the URL token. See R16 for the motion comparison.
- [x] G27. Two Windows processes rejected each other's API tokens on reads
  and writes and refused a port collision. Separate data roots retained
  independent plans, results and profiles. Restart invalidated both old tokens.
- [x] G29. Previously two processes could accept revision zero on the same
  root and overwrite the first plan. A persistent controller now takes an OS
  lock before recovery and holds it through the final save. Real concurrent
  Windows launches admitted one owner, rejected the other before binding a
  port and recovered the original plan after abrupt exit. Unit checks cover
  shutdown during work, bad checkpoint recovery and lock-file preservation.
  Separate data roots continue to allow independent queues.
- [x] QA10. Checked G24–G26 in an isolated browser workspace. Loaded two
  plans, saved a third, switched and edited profiles, restored work after
  refresh and cleared test history without changing either MOV. The second
  reveal button kept identical bounds before, during and after a delayed
  response. Explorer itself was simulated in this layout test.
  Windows passed 144 focused tests including the Node harness. Three other
  fixtures failed to create symlinks (WinError 1314). They passed in WSL,
  where make check passed Ruff, mypy and 3,091 tests with 54 skips.
- [x] R16. Rendered both full mono recordings in both styles on Windows
  through independent CPU queues at 2fc209d. All four 1400 × 280 ProRes 4444
  masters and silent MP4 copies have 23,741 evenly timed frames at 60 fps.
  All result files passed schema validation. Source hashes stayed unchanged.
  The first and last alpha rows were transparent in all 94,964 MOV frames.
  Minimum top margins to the core (alpha ≥ 190 of 255) were 37/27 px scaled
  and 33/27 px centered. The median of the larger of the two outer peaks
  (outer 20% per side) fell from 29 to 10 px for both recordings on frames
  reaching 15 px or more. Retain the masters, a synchronized 50 s comparison
  and a 24 s native-size peak comparison with holds outside Git.

### Owner review of a6254e5 and next steps

- [x] G22. Keep current browser selection and path-only behavior. Defer native
  drag and drop improvements to the native interface.
- [x] G23. Explain why a local single-user session still authenticates requests.
  Keep the existing access checks.
- [x] G24. Make button positions stable during interaction. Remove redundant
  Explorer advice. Reserve space above the control for actual feedback.
- [x] G25. Inspect Transcripts project/profile management. Save, name, restore
  and clear planned queues and completed or unfinished work states. Protect
  active processing and preserve all files.
- [x] G26. Edit named profiles and restore their render settings as well as color
  and style. Preserve existing saved data.
  G24–G26 use the Transcripts named selector and explicit overwrite pattern.
  Controlled DOM tests cover save, reload, restore and reveal. A local HTTP test
  confirmed revision checks and state-only removal with two retained MOVs.
  QA10 supersedes the earlier browser timeout. Windows foreground behavior
  remains separate from the position of the button inside the page.
- [x] R9/R10. Operator approved the scaled crest shape in the two comparisons.
  The original preset still flattens peaks. See R11–R14 for the new trials.
- [x] R11. Verify the last Windows outputs. Show the frame, drawing range,
  actual crest and margins in one annotated comparison. Separate glow space
  from any future particle requirements.
  Both previous six-frame outputs used auto with soft clipping. The private
  frame comparison measures 72 px versus 111 px from the axis at alpha ≥ 190.
  Per-side core margin drops from 66 to 26 px with medium glow, no particles.
- [x] R12. Offer the approved scaled shape for real renders and a centered
  test style (ribbon-centered) with visible edges. Preserve baseline CPU/LUT
  compatibility, glow, quiet behavior and separate render identities.
  Both trials passed real Windows GUI API MOV/alpha/MP4/JSON checks with
  qualified LUT and quiet motion. The existing preset remains unchanged.
- [x] R13. Match typical active heights for recordings of the same episode
  using shared headroom and per-track linear visual gains. Do not mix or
  alter audio, normalize unrelated episodes together or flatten loud peaks.
  On two full 23,741-frame analysis sequences the scaled ribbon reached the
  same 46% active P75 and distinct 90.8% and 98.9% maxima. The reference
  target is independent per track. An extreme transient can lower a track's
  typical height. There is no shared scan of sibling audio.
- [x] R14. R16 verified motion, margins and peaks on both complete tracks.
  R17 records owner approval. These two recordings reached the same speech
  target without additional episode adjustment. Reassess on a new recording
  if a strong transient prevents the speech target from being reached.
- [x] RES1. Prepare private Markdown and PDF instructions outside Git covering
  audio selection, template and transparent MOV placement in Resolve Studio,
  scale, alpha, synchronization, export and verification. Inspect available
  local artwork and provide usable placement coordinates.
  Verified both six-page guides, linked PNG files and two adjusted Fusion
  scales. Native Resolve import, font availability, sync and export remain
  operator checks.
- [x] QA9. WSL integration on 467233b passed 272 with 14 skipped. The initial
  unit gate caught the two added preset names. Added separate golden data in
  4b473c4 without changing application code or the previous signatures.
  WSL make check passed Ruff, mypy and 3,090 tests with 54 skipped. Windows
  covered the Node adapter and both new ribbons, 26 final focused passes.
  Native Windows mypy still reports 32 diagnostics in eight unchanged files
  involving POSIX APIs and platform-specific type suppressions.

### Owner review of 873c61d and follow-up

- [x] QA8. Initial WSL contour PNG test failed during decode before the
  image comparison. Retained stderr did not identify a definitive cause.
  Final WSL integration passed, as did three additional isolated reruns.
  Reopen if it recurs. Keep concurrent suites in distinct temporary roots.

- [x] QA6. Close the response side before a bounded discard on a POST refusal.
  Windows passed 24 malformed-header requests and the full body-contract
  matrix. No change to token checks, JSON limits or transfer policy.
- [x] QA7. Resolved WSL type findings for the Windows-only shell flag and
  history reads. At f87a92a Ruff and mypy (270 files) passed, unit/regression
  had 3,085 passes and 54 skips and integration had 271 passes and 14 skips.
  The focused Windows run at 9fec5b6 passed 146 tests. Three Windows symlink
  fixtures refused by the host were deselected and passed in WSL. The live
  browser at f87a92a verified reload, two earlier queues, MP4 toggling,
  a real MOV/JSON/MP4 render and the Explorer request.

- [x] G7, G9–G13 and G16 passed their operator checks, subject to the
  refinements below. G13 switched to progress automatically. The terminal
  was clean. G14 selected the correct file and VLC played the MOV.
- [x] G8. First drop opens the Windows source folder picker directly if
  necessary. Reuse the previous input folder. Controlled 700 and 720 MB
  file descriptors sent metadata only. Real Explorer drop remains in G17.
- [x] G9a/G13a. Copied the unmodified gear from Transcripts f96a99f.
  Removed personal color guidance and adopted first-person singular copy.
- [x] B1. Recorded palette usage and restrictions on original graphics in
  [the bilingual guide](26-local-gui.md) and [License §17.1](../LICENSE).
- [x] G11a. Decimal GB display and 11 GB minimum, preserving the 10 GiB
  internal floor. Existing binary reserves round up to a whole GB.
- [x] G12a. Documented the stable loopback port and fresh session fragment.
- [x] G14a. Located both original MP4s in per-track preview folders and
  matched their receipt hashes. Each is H.264 with 23,741 frames. The
  selected format list and successful file list now show MP4 when present.
- [x] G14b. Request foreground on the matching Explorer selection only.
  Windows returned success in the browser test. Check desktop focus in G19.
- [x] G15. Kept the chosen tab after refresh. A second dispatch archives the
  prior batch in the local checkpoint. Tested two earlier batches in a real
  browser. No automatic replay. Previous overwritten snapshots stay unavailable.
- [x] R7/R8. Confirmed flat peaks. [Measured the single-scale comparison](notes/refined-ribbon-peak-review.md)
  without changing the saved production preset. Operator assessment remains open.
- [x] O1. Browser deliveries share one shallow output folder per batch.
  Slot numbers protect repeated names. Separate diagnostics and the old
  CLI layout remain. Verified three MP4-on jobs followed by one MP4-off.
- [ ] O2. Later allow individual destination overrides per job. Check volume
  capacity, naming, collisions and independent evidence for each target.
- [x] QA5. Provide [a plain PL/EN list](../Instructions/windows-queue-review.md), no forms.
- [x] OPS4. Inspected all heads. The owner-reviewed 873c61d code and all six
  historical tips are reachable from main at 54cb073. Two rejected experiments
  remain history only. Retired six remote heads after remote readback. Two remain.
- [ ] G17–G21. Native drop is deferred under G22. R9/R10 shape review is
  complete. Follow G24–G26 and R14 for current desktop checks. Complete
  independent review of the new changes before promotion.

### Owner review of 5142320

- [x] R1–R3. Both independently colored mono MOVs import and display in
  DaVinci Resolve Studio. The additional Windows test completed both jobs.
- [x] R4. Keep slight motion during quiet passages. It is intentional.
- [x] R5. Dark background approved and prioritized. No general light-mode sign-off.
- [x] R6. Scrubbing is smooth. The Resolve timeline thumbnail sometimes shows
  activity in quiet passages. Compare the actual frame and audio before treating
  a cached thumbnail as a rendering defect.
- [x] G1 and G3–G6 accepted for this trial. G2 needs fixes below. Peak shape,
  colors and the experience after completing a batch remain open.

### Current work on the Windows workstation

- [x] QA3. A space before a filename separator yielded a project folder with
  trailing space and broke Windows publication. Fixed in e0643c4. A real
  two-recording browser retry published both masters. Terminal errors hide the
  progress bar. No failed attempt or previous master was overwritten.
- [x] Q1a. Copy the last batch back to the draft with its colors and styles.
  Verified after restarting the server. No automatic replay.
- [x] OPS1. The owner-reviewed GUI (5142320), task rule and QA1 are on main
  at 57b5a6c. Both integrated installer branches retired. See OPS4 for later cleanup.
- [x] OPS1a. Reached the two-branch target while retaining the historical commits.
  Work locally. If Hermes is needed later, synchronize its Hyper-V VM first.
- [x] QA1. Local WSL FFmpeg clamps the final coordinate, native Windows
  samples it directly. The independent GEQ probe now drives the coverage oracle
  with exact checks on the clamped edges. Both hosts passed all eight appearance
  tests. Renderer, alpha contract and benchmarks unchanged.
- [x] G2a. Windows dialogs now use a DPI-aware thread and an owner. The picker
  child exits when the requesting connection closes. The browser test started
  selection after rendering, refreshed mid-dialog and started selection again.
  No second write on WinError 10053. Timeout and busy handling covered in tests.
- [x] G2d. Owner passed G7 and G16. No broader multi-monitor certification.
- [x] G2b. Keep the local list as fallback. Use “Wybierz pliki poniżej” for
  normal guidance and “Wybierz wszystkie nagrania” for select all. Keep
  checkboxes visible even if every recording is already queued. Separate
  connection, current form and prior job errors across polls.
- [x] G2c. Mark identical entries on all affected rows. Render the first only,
  report skipped duplicates, preserve order and allow the same input with
  different effective style, color or other settings.
- [x] Q1. Persist drafts, accepted jobs, ordering, settings, destination and
  results across reload and local server restart. Adapted recovery principles
  from Transcripts (f96a99f). One local queue snapshot, no multi-server editing.
  Handle interruptions explicitly, never auto-replay or overwrite completed jobs.
- [x] Q2. Separate editing, “Dodaj do kolejki”, accepted summary table and
  “Start kolejki”. Switch to a progress tab on start. Show real percentages,
  a working gear with explanatory text during waits, and per-result
  “Pokaż w folderze” selecting the published file in Windows Explorer.
- [x] Q3. Drop from one folder, suppress browser playback and confirm
  the directory. Test name, size and mtime. No file contents in HTTP.
- [x] Q4. Offer a system output-folder dialog with new-folder support and
  retain exact custom paths and fresh-output collision protection.
- [x] Q4a. Owner verified file selection in Explorer. G8 and G14b track
  fixes to the first drop and Explorer focus. Retest under G17–G21.
- [x] C1. Match the EwP Brand palette and Damian's blue from Transcripts
  captions. Keep arbitrary colors. Save named profiles and other settings
  in the local checkpoint. The six colors include #00AEEF and #F2C55B.
- [ ] C2. Add portable, human-readable profile files under profiles/ with
  independent import/export. Keep visual presets and performance separate.
- [x] V1. Sampled 792 frames per existing full MOV. Both subjects reached
  74 opaque rows above the axis with at least 13 completely clear top rows
  in sampled frames. Wide near-level peaks at 157.5 s and 271 s. The observed
  shape is inside the canvas. Check percentile scaling and soft saturation.
  Optional quiet motion now uses the existing deterministic idle control.
- [x] V1a. Two five-second dark MP4 viewing copies from the existing masters
  center the two observed timestamps. Each has 300 decoded frames.
- [ ] V1b. Compare a gentler normalization curve and larger dynamic range separately
  from the accepted CPU ribbon-lut preset. Keep reflection, alpha and quiet motion.
  Full-episode visual acceptance remains necessary for a new production look.
- [x] D1. Duration/canvas/fps estimates for PCM WAVs, a temporary working copy,
  optional preview allowance and configurable free space for editing (10 GiB
  minimum). Tested a 49-minute header and simulated space refusal.
- [ ] D2. Verify actual long runs, per-style and future particle costs, MP3
  and non-PCM estimates. Compare storage savings without degrading or deleting
  masters. The 8 GiB fallback still applies when duration is unknown.
- [x] P1. Explain transparent MOV playback limitations in the GUI. Target
  Resolve Studio and recommend VLC for a quick look. Offer an optional
  composited MP4 preview alongside the transparent master as described below.
- [x] QA4. Supplied a local PL/EN checklist for native dialogs, queue recovery,
  profiles, previews and operator assessment of the two loud passages.
  At 2709ac7 local WSL passed Ruff, mypy (269 files), 3,078 unit/regression
  tests (53 skipped) and 271 integration tests (14 skipped). A Windows run
  produced three verified MOV/JSON pairs and three dark MP4 copies. The live
  browser run at e0643c4 predates the new MP4 and quiet-motion controls.
  G2d and Q4a are still open.
- [x] OPS3. Make the active task list discoverable from the status page and
  operator index. Distinguish the old CLI instructions from the current GUI.

### Later follow-up

- [ ] Q5. Learn ETA from several comparable completed runs. Distinguish estimates
  from observed progress. Add selectable 30/60 fps and filename suffix to
  speaker-profile mappings within a shared episode prefix.
- [ ] P2. Precompute small GIFs for every style and effect from representative
  owner-authorized Damian voice excerpts. Show the selected GIF beside its
  name in the accepted summary. Keep private recordings outside Git.
- [ ] V2. Support two offset peaks on a shared axis with independent colors
  from aligned mono inputs or mapped stereo channels. No speaker separation.
- [ ] QA2. Compare native Windows and local WSL throughput later during
  optimization. Hermes has no access to this workstation's WSL.
- [ ] OPS2. Qualify the current packaged GUI and Quick update on Windows.
  Plan a graphical installer, Apps & Features entry, repair, rollback,
  safe uninstall, hardening, PL/EN privacy and security reports and user
  guides. GitHub Pages follows public release.

## Refined-ribbon pass closed — 2026-11-15

- Complete/usable: saved stationary refined-ribbon mapping7 / filled-ribbon-v2,
  one-file CPU command and transparent MOV for Resolve Studio. The operator accepted
  native Windows import/display; keep editing with that asset without a closing rerender.
- Available: the [production launcher](../Instructions/runbook.md#recommended-saved-refined-ribbon-production-path)
  accepts multiple explicitly selected files in one command, with sequential
  execution and one independent asset per input. Input-local errors may continue;
  supervision, resource and evidence/storage failures stop further dispatch.
  The queue is not restricted to two inputs. Parallel multi-file CPU tests on the
  project VM and GPU tests on the operator's GPU workstation remain separate
  future experiments, as do throughput and CUDA context/setup amortization.
- Separate future work: other styles/settings/backends, including CUDA; no global
  defaults or experimental safeguards are changed by this scoped CPU choice.
- Remaining experimental gate: full native Resolve assessment of the retained
  full CUDA candidate (and applicable changed outputs before their promotion),
  not a blocker or new review request for the accepted CPU workflow.

See [completed full/short observations, identities and sampling limits](notes/refined-ribbon-cpu-selection-20261115.md).
No new benchmark campaign is required to close this pass.

## Current experiment direction — 0.6.0

The opt-in [portable experiment workflow](../EXPERIMENTS.md) compares installed
and selected-build CPU controls, a separate new finishing algorithm CPU oracle,
CUDA finishing and native Windows Vulkan where each actually qualifies. Ubuntu
is not mandatory; choose eventual execution from measured cold end-to-end cost,
compatibility and maintenance burden. Hardware/runtime and visual/Resolve
acceptance remain independent pending gates, not completed by implementation.

The experimental package predates the [browser GUI](26-local-gui.md).
Earlier MVP2-before-GPU ordering below is historical for this bounded
experiment scope. The current platform amendment is in chapter 02.

## Current navigation — 0.2.1 exact ribbon finishing

The internal MVP has been accepted; delivery is checkout + uv / Python
>=3.12,<3.13 / system FFmpeg, not a public release or qualified deployment image.
[Installation recipe](../Instructions/install.md) and
[future host QA](../Instructions/runbook.md#future-checkouthost-qa-checklist-not-a-qualification-result)
separate documented steps from completed host qualification.

Version 0.2.1 preserves opt-in refined ribbon mapping7, separate Moving mouth
revision4, selectable appearance/noise/idle controls, reflection/independent
horizon and dark/light-background foreground modes, with production appearance
regressions and alpha-aware output/viewing guidance. The ribbon-only row-support
guard preserves exact horizon arithmetic and lum interpolation while avoiding
coverage work on nonintersecting rows; production performance qualification is
separate. Legacy defaults are unchanged.
See [current scope and bounded operator feedback](../WORK_STATUS.md#current-implementation-and-next-work).
Intermediate pending/rejected ribbon prose below and in the development-chain
changelog is dated history, not the final selected mapping7 source.

Missing-foundation interpretations of the older MVP2/field checklist below are
superseded: AnalysisFrame, VisualField, canonical RGBA/raster paths and locked
style regression fixtures already exist. The field-center-out path has a process
pool for `jobs > 1` and >=1,800 expected frames; legacy CLI spectrum stays serial.
Ordinary preset/CLI delivery, measured optimization and separately deferred
features remain work, not grounds to rebuild these foundations. Historical
unchecked visual-review/research items below are not automatically marked done.
Earlier reported throughput remains historical; original measurements are not
available for a fresh performance comparison. Reuse the retained local visual
reference; this documentation update does not regenerate it or qualify new looks.

## Phase 0 — Specification
- [x] Scope/requirements/architecture.
- [x] CLI/config/results baseline.
- [x] ADR baseline.
- [x] Benchmark/continuity baseline.

## Phase 1 — FFmpeg research spike
- [x] waveform capability matrix (synthetic; see `docs/notes/ffmpeg-spike/capability-matrix.md`);
- [x] ProRes alpha (encode path; 10 vs 12-bit probe still open);
- [x] PNG alpha (CFR sequences);
- [x] style approximations (`filled` baseline; `classic`/`mirrored` limited; `segmented` experimental);
- [x] glow (split + `gblur` + overlay; medium σ=8);
- [x] particles feasibility (**unsupported** in FFmpeg);
- [x] timing/drift (CFR frame counts on 3/5/30 s synthetic);
- [x] resource baseline (30 s CPU sample only);
- [x] chunk behavior (frame count OK; visual warm-up seam — preroll required);
- [x] operator visual QA of noise renders (direction OK; noise too thick; chunk seam confirmed);
- [x] short speech cuts (s0e00 / s2e9) for style and glow comparison;
- [x] 30 vs 60 fps encode path on speech (appearance differs; DaVinci playback still operator);
- [x] operator visual QA of speech renders (fresh WSL VM; `s0e00.wav` full `iuris-default` ProRes: look on par with 8 s preview, no artifacts at operator glance; see `docs/notes/ffmpeg-spike/speech.md`);
- [x] operator visual QA of the four fixed-axis style candidates on Damian (`s0e00`, 8 s); accepted as the current smooth baseline;
- [ ] long-duration (full s2e9 ~50 min, later ~2.5 h) **after throughput is closer to usable** (~10× realtime still implies many hours);
- [ ] music/non-speech sample when available.

## Phase 2 — FFmpeg MVP
- [x] application API (doctor/inspect/dry-run/render/preview);
- [x] CLI (thin Typer; exit codes frozen);
- [x] config/preset/performance resolution;
- [x] discovery/grouping;
- [x] inspect/dry-run/render/preview/doctor/capabilities;
- [x] normalization baseline;
- [x] deterministic signature/SKIP/versioning;
- [x] output validation;
- [x] results;
- [x] chunk/checkpoint/resume;
- [x] benchmark runner;
- [x] operator installation/runbook.

## Benchmark TODO
- [ ] optimize the active scroll and fixed-axis pipelines against an adopted wall-time/real-time-factor target without changing the approved visual baselines;
- [ ] chunk 30/60/120/300 s;
- [x] scroll chunk encode uses `jobs` as a process pool (`balanced`=2, `maximum`=4);
- [x] jobs 1 vs 4 wall-time on `s0e00` (12604 s → 4010 s, ~3.1×, ~17% CPU);
- [ ] jobs 1/2/4/8/auto wall-time matrix (same identity);
- [ ] wall-time / real-time-factor target adopted from evidence (`FR-BENCH-016`, `NFR-PERF-005`);
- [ ] FFmpeg thread variants;
- [ ] PNG/ProRes/both;
- [ ] ~30/~60/~180 min inputs;
- [ ] boundary torture;
- [ ] resume;
- [ ] format fidelity;
- [ ] normalization/soft-clipping.

## MVP2 — Custom renderer
- [ ] choose raster/render stack;
- [ ] canonical RGBA;
- [ ] multi-pass waveform/effects;
- [ ] robust scaling;
- [ ] design for available CPU (threads/SIMD/processes); FFmpeg MVP may stay under-used (`NFR-PERF-006`);
- [ ] continuity strategy benchmark;
- [ ] absolute-time particles;
- [ ] full style/effect implementation;
- [ ] intermediate pass reuse/cache;
- [ ] throughput benchmark vs FFmpeg MVP on the same identity (`FR-BENCH-017`) before GPU.

## FFmpeg visual tuning (after MVP baseline)
- [x] operator-approved smooth fixed-axis baseline for `classic`, `mirrored`, `filled`, and centered `segmented` on Damian;
- [x] classic time-scroll alternating-bar opacity selected at 0.25;
- [x] commit small redistributable regression fixtures for the approved built-in style defaults;
- [ ] provide both smooth and more jagged variants of the four main style silhouettes, tuning the jagged variants toward `warianty wizualizacji.png`; ignore the three `układ przestrzenny` composition examples;
- [ ] add style opacity controls: mirrored horizontal center bar, filled lower half, and alternating classic bars;
- [ ] after built-in baselines are regression-locked and the active render pipeline is optimized, allow users to save named visual-preset variants of built-in geometries with custom color, opacity, glow, spacing, and related settings; never mutate built-in presets or style defaults;
- [ ] phrase-length **scroll** envelope window (boards: seconds of speech as one shape, not 33 ms PCM);
- [ ] mirrored line as vertical mirrored bars (FFmpeg `showwaves` / lp80 are the wrong geometry);
- [x] `lowpass=80` rejected as a default;
- [x] fixed-axis spectrum (`iuris-spectrum`): speech-centered Hz range, vertical-only motion;
- [x] spectrum contour vs column raster A/B (`draw_spectrum_frame`; contour kept, difference too small);
- [x] spectrum log-Hz Gaussian spatial scale A/B/C (operator: 3.5× contour is smooth enough);
- [x] spectrum mapping 32/64 log-RMS bands + tilt/compression (operator: B is the new baseline);
- [x] spectrum horizontal layout recenter + taper A/B/C (operator: B recentered 64-band is spectrum baseline);
- [x] centered temporal RMS envelope vs recentered spectrum (**rejected**: X must be stationary);
- [x] static center-out 64-band fold vs recentered spectrum (kept as regression);
- [ ] AnalysisFrame → VisualField (65-slot center-out) filled ribbon vs old fold (operator visual);
- [ ] playhead envelope (full-file + cursor) for optional viz and GUI scrubber;
- [ ] particle collision against the fixed-axis wave (custom renderer, especially music).

## Later
- [ ] GPU feasibility/RTX 3090 benchmark (after default-preset look stays locked, CPU `jobs` evidence is in, and custom-renderer CPU throughput is measured);
- [ ] low-resource profiles/minimum hardware;
- [ ] Windows/Apple Silicon;
- [x] local browser GUI, see the active backlog for outstanding acceptance;
- [ ] remaining operator functions;
- [ ] public release (internal betas until then; no release candidate until public release approaches);
- [ ] Docker (public release is immediately before the Docker image);
- [ ] auto-generated project manifest;
- [ ] WebM/additional formats;
- [ ] public plugin API;
- [ ] optional executable custom-geometry extension API, separate from configuration-only saved preset variants and unable to replace built-in geometry identifiers;
- [ ] richer preview templates;
- [ ] full operator Instructions;
- [ ] short in-repo example audio + default-preset visualizations for GUI/docs (CC BY-NC-SA excerpts; after renderer testing).

## Governance
- [x] source-available license adopted (EWP Waveform Community License 1.0).


## Maintained style collection

The four requested reference variants remain classic line, mirrored line, filled
ribbon (variant3), and segmented impulse. Moving mouth is an ADDITIONAL style,
not a replacement for any of those four. `iuris-moving-mouth` / `moving-mouth-v1`
preserves revision4 activity-driven behavior, positively accepted for the supplied
short look only; full-style/full-episode, Resolve/NLE and performance qualification
remain open for Moving mouth. `iuris-ribbon-refined` now selects mapping7; bounded
2026-11-11 feedback covers both full MP4 viewing copies and the transparent MOV
inspected in Resolve, not separate assessment of both masters or exhaustive
qualification. Historical revision6/revision7 pending prose preserves earlier
checkpoints; see current scope above. No plugin framework or duplicate
analysis/raster/encoder pipeline is introduced.


## Proposed styles and speaker annotations — future only

Propose a separately selectable **Mexican wave** style: stronger audio moves the
center then propagates smoothly outward. This is distinct from ribbon and Moving
mouth; it is not implemented or an existing control.

Propose **Monowave**: one dominant wave centered horizontally, with smaller waves
arranged symmetrically on both sides and a user-selectable number of side waves.
It may use an appearance similar to the current filled ribbon, including compatible
finishing effects. Implementation, visual trials and optimization are deferred.
Defaults, numerical limits, whether counts mean pairs/per-side/total, and detailed
motion mapping belong to the later design task. No public preset, CLI selector,
schema option or implementation is supplied by this proposal.

Propose optional visualization of speakers WITHIN ONE input track, with an initial
user speaker count1–3 and genuine speaker-timeline annotations. Two centers1/4,3/4;
proposed three1/6,1/2,5/6 are PENDING operator confirmation. Frequency/timbre is not
reliable speaker identity. A future external annotation interface should avoid
duplicating diarization. Identity ambiguity, overlapping speech, annotation
format/tooling, missing intervals and conflict handling remain design work. Default
one-track/one-asset behavior stays unchanged. No diarization model/dependency,
placeholder CLI or implemented multi-speaker capability is supplied.


## Output delivery and manuals — future only

- [x] The local GUI can generate dark opaque MP4 companions for new MOV masters.
- [ ] Offer GUI regeneration from an existing master without
  audio re-analysis or waveform rendering. The current [external FFmpeg workflow](
  08-output-formats.md#full-master-mov-to-mp4-viewing-copies-external-ffmpeg-workflow)
  is a separate manual conversion, not implementation of this backlog item.
- [ ] Develop full user manuals later as separate CLI and GUI versions. Do not
  interpret this item or the focused conversion recipe as an existing GUI or new
  CLI command/option.

Later profiling will compare local WSL and native Windows while preserving
the accepted look and retention holds. No Rust/native rewrite is selected.
