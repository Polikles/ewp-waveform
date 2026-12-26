# Refined Ribbon peak comparison · R7 and R8

The operator reported broad flat crests in both transparent masters even
with empty space above the wave. The reference is the saved production
mapping 7 with CPU ProRes 4444 and the qualified ribbon LUT. Keep the
reference and its evidence. No default, preset or renderer was changed
for this diagnostic.

## What was measured

The current fixed-axis implementation samples the field at intervals and
uses the 95th percentile of active columns. Each column above the knee
is compressed toward a common ceiling before temporal smoothing. Several
adjacent columns can therefore reach nearly the same height inside the
canvas. Simply disabling soft clipping still caps values at the old scale.

For comparison I used the retained full-input analysis from the same
two renders. For each recording I evaluated the same mapping at all
23,741 frame times, including its original noise seed, spatial filter and
overscan. I applied the existing 0.06 s exponential smoothing to unscaled
columns. I multiplied every smoothed column by the same recording-wide
factor, 0.99 divided by the largest smoothed value. I retained the original
foreground, amplitude, reflection, glow, frame rate and LUT finish. There
was no frame-dependent gain. Neither source audio track was changed.

Only the selected five-second spans were rasterized into diagnostic MOVs.
The viewing copies place the existing render above the scaled alternative
on the same dark background. Each comparison has 300 frames at 60 fps.

| Sample | Source time | Reference peak height | Scaled peak height | Reference crest width | Scaled crest width |
|---|---:|---:|---:|---:|---:|
| R7 | 157.5 s | 73 px | 55 px | 96 px | 11 px |
| R8 | 271.0 s | 72 px | 72 px | 72 px | 10 px |

These are individual frame measurements from the MOV alpha planes. For
each column I counted pixels with alpha at least 245 above the centre.
The crest width is the longest adjacent run within one pixel of that
frame's maximum height. All four frames had alpha values from 0 to 255.

## Acceptance still open

Both alternatives recover visible crest curvature. Lower-level speech can
also become smaller, especially in R7. Review both samples before selecting
a look. A production change needs a distinct visual recipe and signature,
silence and isolated transient coverage, a cost check for a full-field scan,
and full-episode assessment under [the retention policy](../23-visual-development-and-retention.md).
These short diagnostics carry no throughput or whole-episode acceptance claim.
