"""The multicolor surface shares the centered field but owns its RGBA finish."""

import numpy as np
import pytest

from ewp_waveform.application.appearance import resolve_fixed_axis_appearance
from ewp_waveform.config.load import load_preset
from ewp_waveform.config.models import VisualPreset
from ewp_waveform.config.ribbon import apply_public_appearance
from ewp_waveform.visual.aurora import Aurora


def test_aurora_plan_and_identity() -> None:
    preset = load_preset("ribbon-aurora")
    look = resolve_fixed_axis_appearance(preset)
    assert look.reference_centered
    assert look.field_plan and look.field_plan.pix_fmt == "rgba"
    assert look.field_plan.supersample == 1
    assert look.identity()["aurora_revision"] == 1
    assert "aurora_revision" not in resolve_fixed_axis_appearance(
        load_preset("ribbon-centered")
    ).identity()
    for bad in ({"center_weighted": False}, {"ribbon_surface": "unknown"}):
        data = preset.model_dump()
        data["signal"].update(bad)
        with pytest.raises(ValueError, match="ribbon_surface"):
            VisualPreset.model_validate(data)


def test_aurora_color_motion_straight_alpha_and_reflection() -> None:
    preset = load_preset("ribbon-aurora")
    cols = [0.7] * preset.canvas.width
    blue = Aurora(preset, 8)
    gold = Aurora(apply_public_appearance(preset, waveform_color="#F2C55B"), 8)
    b = blue.frame(cols, 1.0)
    assert b == blue.frame(cols, 1.0) and b != blue.frame(cols, 1.2)
    first, second = [np.frombuffer(raw, np.uint8).reshape(280, 1400, 4)
                     for raw in (b, gold.frame(cols, 1.0))]
    assert np.array_equal(first[:, :, 3], second[:, :, 3])
    assert first[0, :, 3].max() == first[-1, :, 3].max() == 0
    assert first[:140, :, 3].max() == 255 and 0 < first[140:, :, 3].max() <= 115
    assert first[100, 700, 2] > first[100, 700, 0]
    assert second[100, 700, 0] > second[100, 700, 2]
    assert first[100, 700, 2] > first[100, 700, 3]
    silent = np.frombuffer(blue.frame([0.0] * 1400, 0.0), np.uint8).reshape(280, 1400, 4)
    assert silent[139, :, 3].max() > 0
