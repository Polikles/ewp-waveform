# AGENTS.md

This file defines implementation rules for coding agents working on **ewp-waveform**.

## 1. Goal

`ewp-waveform` generates deterministic transparent waveform assets for later composition. Files under `docs/`, `schemas/`, `examples/`, `presets/`, and `performance/` are the contract source of truth.

## 2. Scope discipline

Permanent non-goals:

- audio editing/mastering;
- denoising/repair;
- transcription/subtitles/translation;
- diarization/source separation;
- final podcast-video composition;
- publishing/upload.

Deferred features include public plugin loading, production-default GPU rendering,
Docker deployment, Apple Silicon validation, project manifests, and extra output formats.
Opt-in bounded CUDA/Vulkan experiments and native Windows development/testing/execution
are in scope under `EXPERIMENTS.md`; qualification and operator acceptance remain distinct.
Ubuntu is a reference environment, not a permanent deployment restriction. The
authorized GUI is a loopback-only sequential CPU queue with individual style
and color choices and optional silent MP4 viewing copies derived from verified MOVs,
see `docs/26-local-gui.md`. Native Windows GUI packaging/acceptance, final branding,
GPU GUI work and public release remain deferred. The separately authorized first
internal Windows per-user install/check/launch slice is defined in
`docs/28-windows-installer.md`; native acceptance and redistribution remain gates.
Do not expand the GUI as part of
performance experiments.

Do not introduce speculative infrastructure.

## 3. Architectural rule

The project is a modular monolith.

```text
CLI or browser GUI
        |
        v
application API
        |
        v
domain/job models + orchestration
        |
        +--> discovery/input
        +--> analysis/normalization
        +--> renderers
        +--> style/effect registries
        +--> workdirs/recovery
        +--> storage/results
```

Mandatory boundaries:

1. CLI is an adapter and contains no rendering/grouping/hash/storage/FFmpeg logic.
2. The application API is shared by CLI, future GUI, tests, and automation.
3. Domain models do not import Typer or renderer-specific libraries.
4. FFmpeg command/filter construction lives only in the FFmpeg adapter.
5. Use `subprocess` argument lists; never `shell=True`.
6. Source files are immutable.
7. Intermediate artifacts belong in workdirs, never final output directories.
8. Publish only validated outputs plus schema-valid results.
9. Keep renderer/style/effect/encoder registries extensible.
10. MVP is plugin-ready but does not execute arbitrary external plugin code.
11. Visual presets, performance profiles, application config, preview templates, and benchmark manifests are separate.
12. Performance settings must not intentionally alter appearance.
    This separates execution settings from visual algorithms, not a universal
    cross-version pixel-identity mandate. Read `docs/23-visual-development-and-retention.md`
    before style/optimization/acceptance work; it governs deliberate visual
    evolution, complete per-style acceptance renders and baseline/download holds.
13. Chunk partitioning and resume must preserve canonical continuity.

## 4. Coding standards

Use the sole author's first-person singular voice for recommendations and
personal descriptions in Polish and English (e.g. “polecam” and “I recommend”).
Use direct labels for controls. Keep speaker-specific guidance out of the UI.
Provide operator checklists as plain text or Markdown lists without forms.
Keep GUI buttons in place when clicked. Reserve space above the relevant
control for status or error messages. Omit unnecessary hints.

- Python `>=3.12,<3.13`.
- `src/` layout.
- Type annotations for public and non-trivial internal functions.
- Prefer typed models over unstructured dictionaries.
- Use `pathlib.Path`.
- Avoid global mutable state and hidden network access.
- Keep expensive/optional imports lazy where practical.
- Do not vendor FFmpeg, codecs, GPU runtimes, fonts, or media binaries.
- Do not commit private/generated media, caches, workdirs, or benchmark bundles.

## 5. Change strategy

Work in vertical slices. Before implementation:

0. record new requests and operator feedback in the [active backlog](docs/99-roadmap.md#active-queue-and-windows-backlog) before starting work, then update the same entries with verified outcomes and remaining checks;
1. read this file and use `docs/README.md` as the specification index;
2. locate the smallest relevant specification/test/code surface for the task;
3. read only the relevant requirements, architecture sections, ADRs, schemas, and tests;
4. identify acceptance criteria and requirement IDs where applicable;
5. add/update tests first when practical;
6. implement the smallest coherent complete change;
7. run the relevant quality gate;
8. update documentation and changelog when public contracts change.

Do not create empty speculative modules.

Follow the standing [integration and recovery workflow](Instructions/runbook.md#standing-task-integration-and-recoverability-workflow):
regular non-force working-branch pushes; promptly integrate and push accepted,
verified tasks to main after independent review and required visual assessment,
without waiting for the whole roadmap. Base future tasks on freshly fetched
integrated main; preserve newer/dirty work and historical holds. Packaging and
tagging remain separately authorized. Master instructions may bound an author
role to a local commit only; the designated integrator performs publication.

### Context discipline

Use these as starting points, then follow references only as needed:

- CLI: `docs/05-cli-specification.md`, `docs/09-state-errors-and-logging.md`, CLI tests.
- Discovery/grouping: `docs/04-input-discovery-and-grouping.md`, ADR-0009, discovery/grouping tests.
- Configuration/presets: `docs/06-configuration.md`, ADR-0003, relevant schemas, config tests.
- Visual styles/effects: `docs/10-rendering-and-effects.md`, `docs/11-normalization.md`, visual/analysis tests, relevant render integration tests.
- Render/output/publication: `docs/08-output-formats.md`, `docs/10-rendering-and-effects.md`, ADR-0002/0004/0007, render/publish tests.
- Chunking/resume/recovery: `docs/18-recovery-and-workdirs.md`, `docs/22-chunking-and-continuity.md`, ADR-0006, checkpoint/chunk/render integration tests.
- Performance/benchmarking: `docs/13-benchmarking.md`, performance profiles, benchmark tests.

## 6. Commits

Use Conventional Commits:

- `feat`
- `fix`
- `docs`
- `test`
- `refactor`
- `chore`

Examples:

```text
feat(render): add deterministic render signatures
fix(resume): reject stale chunk checkpoints
docs(adr): define chunk continuity contract
```

Keep commits small, coherent, auditable, and traceable. Do not split mechanically by file.

Where applicable include:

```text
Refs: FR-RENDER-012
ADR: ADR-0004
```

If a change implements or depends materially on an ADR, identify it in the title and/or body. Update `CHANGELOG.md` for user-visible or architectural-contract changes.

## 7. Testing

Follow `docs/TESTING_STRATEGY.md` and `docs/12-testing-and-acceptance.md`.

During iteration, run the narrowest relevant test module or test selection first. Do not repeatedly run the full integration suite after small local edits. Before completing a substantial change, run the required full quality gate (`make check` when available).

FFmpeg/filesystem/output/chunk/resume/process-orchestration changes require integration coverage; run `make test-integration` (or the equivalent pytest command) before completion when those areas are affected.

## 8. Definition of done

A change is done only when documented behavior, tests, static checks, data hygiene, source immutability, schema compatibility, and scope discipline are satisfied.
