# 11 — Visualization Normalization

## Principle

Never modify source/publication audio. Normalization applies only to decoded analysis data or temporary visualization representations.

## Goals

1. Comparable perceived loudness among tracks in one project should produce comparable visual response.
2. Typical speech across episodes should map to a stable visual range.
3. One isolated transient must not flatten the rest of a long waveform.

## Scopes

### Within-project
Compare related tracks and compensate only when a meaningful perceived-loudness difference exists.

### Across-project reference
Map typical speech to a stable visual target across episodes.

## Candidate metrics

- integrated loudness;
- short-term loudness;
- RMS/envelope statistics;
- percentile amplitude;
- peak;
- optional true peak;
- noise floor;
- silence proportion.

LUFS/EBU-R128-compatible analysis is a baseline candidate, but final visual mapping is project-specific and benchmark-driven.

## Robust scaling

Avoid `single max sample -> global 100% scale`.

Prefer:

```text
audio
 -> envelope
 -> silence-aware robust statistics
 -> percentile/reference
 -> project/reference compensation
 -> soft knee / soft clipping
 -> visual amplitude
```

## Soft clipping

Preserve the saved auto curve for existing presets. The two opt-in reference
ribbons require explicit `soft_clip = false` so crest ratios stay intact.

### Reference ribbons

`ribbon-scaled` and `ribbon-centered` use the same project-independent target.
I measure each full requested interval after spatial filtering and temporal
smoothing at the actual overscanned width. I exclude frames below 5% of the
track's maximum from the nearest-rank 75th percentile of frame maxima. One
gain applies to every speech column and frame. It is the smaller of 0.46
divided by that percentile and 0.99 divided by the maximum. Silence retains
unity gain. An optional idle floor is added after calibration. No source audio
is changed. The result records the gain, target, measured maximum and reciprocal
gain as the normalization divisor (`peak`).

This matches ordinary active heights across speakers without depending on
queue order, other episodes or the success of another render. An unusually
large crest can reduce one track's typical level. There is no joint analysis
or loudness measurement in LUFS. A future project pass could lower the target
for all siblings when one track needs additional headroom.

`center_weighted = true` multiplies the original carrier by a symmetric
Gaussian envelope with a 23% floor and a standard deviation of 20 slots.
Both trials use medium glow and full usable amplitude. At 1400 × 280 the
core limit is 114 px from the axis with 26 px on each side for glow. The
saved production preset remains at 74 px with 66 px per side.

## Modes

Schema target:

```text
none
auto
project
reference
```

`auto` is the intended initial user-facing default.

All relevant measured metrics/resolved decisions should be recorded in results.
