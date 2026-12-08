# Testing Strategy

## Intended gates

```bash
make check
make test-integration
```

Implementation must make these operational.

## Layout

```text
tests/unit
tests/integration
tests/regression
tests/fixtures
```

Committed fixtures must be redistributable and non-private.

## Unit
Config resolution, signatures, grouping, frame calculations, capabilities, diagnostics, schema/domain models.

## Integration
ffprobe/FFmpeg, media validation, source immutability, workdirs/atomic publication, interruption/recovery.

## Regression
Small visual/timing fixtures. Use documented tolerances when byte identity is inappropriate.

## Benchmarks are not acceptance tests

Correctness tests determine whether contracts are satisfied. Benchmarks measure quality/performance tradeoffs and may justify explicit default changes later.

## Sequential mixed-style queue

`tests/integration/test_production_mixed_styles.py` invokes the normal
`render_refined_ribbon.py` entry point with repeated explicit `--job AUDIO PRESET`
pairs. Two synthetic mono inputs select existing refined-ribbon and Moving mouth
presets, publish distinct schema-valid results and transparent ProRes 4444 MOVs,
and have non-overlapping ordinary-CLI intervals. A valid/bad/valid variant checks
input-local continuation. Sources and collision-refused earlier publications
remain unchanged. Existing single-file/repeated-`--audio` tests retain the saved
production appearance and CPU `ribbon-lut` checks; safety tests retain global
supervision/resource/storage/evidence dispatch fencing.
`tests/integration/test_production_helper_failures.py` injects child-side EIO and
ENOSPC at the real settings and publication-readback subprocess boundaries, after
a prior real publication. Both faults must fence further dispatch and preserve
the earlier output/log tree's hashes and mtimes. Missing/malformed visual
selections remain recoverable entry-local refusals. These are short Linux
CPU correctness checks, not new style, NLE, Windows or performance acceptance.

## Independent CPU jobs: concurrency smoke

`tests/integration/test_production_queue_cpu_concurrency.py` exercises two tiny
synthetic recordings through ordinary prepared-runtime CPU launchers, first
sequentially and then as separate externally concurrent processes. Run it from
an existing locked Python environment with FFmpeg/ffprobe and an explicit fresh
outside-Git pytest `--basetemp`; no dependency acquisition is required.

The contract is independent output/work/log destinations, immutable inputs and
completed outputs, validated results, exact decoded RGBA/alpha and frame timing
equivalence. A bad input must not invalidate its valid sibling. Supervision or
resource/evidence failures remain global refusals, not input-local successes.
Each launcher overrides any inherited analysis-cache selector with its own fresh
`media/analysis-cache`; successful jobs must observe a cache miss. These caches
are included in both launcher-local and aggregate accounting, never shared across
sequential/concurrent phases or left in a caller's cache directory.

Recorded short-run elapsed times and overlapping service invocation envelopes
are diagnostic observations, not an asserted speedup or a long-media throughput
qualification. The production repeated-`--audio` queue remains sequential; this
test does not add a concurrent scheduler or change encoder/thread defaults.
Native Windows and GPU tests require the operator's separately authorized target
session; Linux CPU results do not substitute for either target gate.
