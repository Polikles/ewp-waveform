"""One whole-track gain, silence exclusion and symmetric center emphasis."""

import pytest

from ewp_waveform.analysis.frames import AnalysisFrame, AnalysisSequence
from ewp_waveform.application import render
from ewp_waveform.application.appearance import resolve_fixed_axis_appearance
from ewp_waveform.application.render_fixed import _field_rows
from ewp_waveform.config.load import load_preset
from ewp_waveform.visual.mapping import ReferenceRibbonMapping, RefinedRibbonMapping


def test_linear_reference_matches_speech_and_preserves_every_crest() -> None:
    heights = [0.0] * 100 + [0.1, 0.1, 0.1, 0.15, 0.19]
    gain = ReferenceRibbonMapping.gain(heights)
    louder = ReferenceRibbonMapping.gain([4 * a for a in heights])
    assert gain == pytest.approx(4 * louder)
    assert gain * 0.15 == pytest.approx(0.46)
    assert 0.19 * gain <= 0.99
    assert ReferenceRibbonMapping.gain([0.0]) == 1
    assert ReferenceRibbonMapping.gain([0.2] * 50 + [1]) == 0.99


def test_center_emphasis_and_serial_pool_shape() -> None:
    regular = ReferenceRibbonMapping()
    centered = ReferenceRibbonMapping(center_weighted=True)
    assert regular.carrier == RefinedRibbonMapping().carrier
    assert centered.carrier[64] == regular.carrier[64]
    assert 0.15 < centered.carrier[10] / regular.carrier[10] < 0.35
    assert centered.carrier == tuple(reversed(centered.carrier))
    seq = AnalysisSequence(tuple(AnalysisFrame.from_bands([v] * 64) for v in [0, .1, .2, 1]))
    args = (render, seq, centered, 4, 192, 3.15, "gaussian", .25)
    rows = list(_field_rows(*args, None, False))
    gain = centered.gain([max(row) for row in rows])
    scaled = list(_field_rows(*args, 1 / gain, False))
    for row, output in zip(rows, scaled, strict=True):
        assert output == pytest.approx([v * gain for v in row])
        assert max(output) < 1
    ids = [resolve_fixed_axis_appearance(load_preset(name)).identity()
           for name in ("ribbon-scaled", "ribbon-centered")]
    assert ids[0] != ids[1]
