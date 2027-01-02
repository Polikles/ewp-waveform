"""Validated refined-ribbon appearance, shared by config, service and future UI."""

from __future__ import annotations

import math
import re
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ewp_waveform.config.models import VisualPreset

REFINED_RIBBON = "filled-ribbon-v2"
MOVING_MOUTH = "moving-mouth-v1"
MOTION_DEFAULTS = MappingProxyType(
    {"visual_noise": 0.0, "idle_activity": 0.0, "noise_rate": 0.8, "noise_seed": 0}
)
APPEARANCE_DEFAULTS = MappingProxyType(
    {
        "reflection_opacity": 0.45,
        "center_line_extent": 0.96,
        "center_line_opacity": 0.55,
    }
)
BACKGROUND_COLORS = MappingProxyType({"dark-background": "#C7E6EC", "light-background": "#2F474F"})
FOREGROUND_KEYS = {"background_mode", "color_mode"}
CONFIGURABLE_RIBBON_PROFILES = (REFINED_RIBBON, MOVING_MOUTH)
BRAND_COLORS = MappingProxyType(
    {
        "steel_blue": "#3D5D73",
        "periwinkle_blue": "#6E7BA7",
        "slate_teal": "#2F474F",
        "pale_cyan": "#C7E6EC",
        "soft_yellow": "#F2C558",
    }
)
# Fixed 64-band analysis for every detail. (band sigma, coarse mix, contrast, spatial scale).
DETAIL_SETTINGS = MappingProxyType(
    {
        "smooth": (2.6, 0.65, 1.15, 1.2),
        "balanced": (1.2, 0.30, 1.6, 0.45),
        "detailed": (0.45, 0.08, 1.95, 0.18),
    }
)


# Revision-4 preservation contract: independent of future refined-ribbon tuning.
MOVING_MOUTH_DETAIL_SETTINGS = MappingProxyType(
    {
        "smooth": (2.6, 0.65, 1.15, 1.2),
        "balanced": (1.2, 0.30, 1.6, 0.45),
        "detailed": (0.45, 0.08, 1.95, 0.18),
    }
)


def resolve_color(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("waveform_color must be a brand color name or #RRGGBB")
    resolved = BRAND_COLORS.get(value, value)
    if re.fullmatch(r"#[0-9A-Fa-f]{6}", resolved) is None:
        raise ValueError("waveform_color must be a brand color name or #RRGGBB")
    return resolved


def _number(value: object, key: str, minimum: float, maximum: float) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"{key} must be a finite number")
    result = float(value)
    if not math.isfinite(result) or not minimum <= result <= maximum:
        raise ValueError(f"{key} must be in [{minimum}, {maximum}]")
    return result


def _keys(value: object, allowed: set[str], path: str) -> None:
    if not isinstance(value, dict):
        raise ValueError(f"{path} must be a table")
    unknown = set(value) - allowed
    if unknown:
        raise ValueError(f"Unsupported {path} setting(s): {', '.join(sorted(unknown))}")


def validate_refined_data(data: Any) -> Any:
    """Strictness is opt-in: never change legacy preset parsing/defaults."""
    if not isinstance(data, dict):
        return data
    signal = data.get("signal", {})
    if not isinstance(signal, dict):
        return data
    profile = signal.get("fixed_axis_profile")
    wave = data.get("waveform", {})
    if isinstance(wave, dict):
        supplied = {k for k in FOREGROUND_KEYS if wave.get(k) is not None}
        if supplied and profile != REFINED_RIBBON:
            raise ValueError("background/color modes require filled-ribbon-v2")
        if profile == REFINED_RIBBON:
            wave = {**wave}
            # Old saved presets have explicit colors: preserve them without RGB inference.
            wave.setdefault("background_mode", "dark-background")
            wave.setdefault("color_mode", "custom")
            mode, policy = wave["background_mode"], wave["color_mode"]
            if not isinstance(mode, str) or mode not in BACKGROUND_COLORS:
                raise ValueError("background_mode must be dark-background or light-background")
            if not isinstance(policy, str) or policy not in ("auto", "custom"):
                raise ValueError("color_mode must be auto or custom")
            effects = data.get("effects", {})
            glow = effects.get("glow", {}) if isinstance(effects, dict) else {}
            # Do not hide an unsupported independent halo by resolving over it.
            if isinstance(glow, dict) and glow.get("color", wave.get("color")) != wave.get("color"):
                raise ValueError("independent glow color is unsupported; use waveform.color")
            if (
                not isinstance(wave.get("color"), str)
                or re.fullmatch(r"#[0-9A-Fa-f]{6}", wave["color"]) is None
            ):
                raise ValueError("waveform.color must be #RRGGBB")
            if policy == "auto":
                wave["color"] = BACKGROUND_COLORS[mode]
                if isinstance(glow, dict) and isinstance(effects, dict):
                    data = {
                        **data,
                        "effects": {**effects, "glow": {**glow, "color": wave["color"]}},
                    }
            data = {**data, "waveform": wave}
    if isinstance(wave, dict):
        supplied = {k for k in APPEARANCE_DEFAULTS if wave.get(k) is not None}
        if supplied and profile != REFINED_RIBBON:
            raise ValueError("reflection/horizon controls require filled-ribbon-v2")
        if profile == REFINED_RIBBON:
            wave = {
                **wave,
                **{
                    k: wave.get(k) if wave.get(k) is not None else v
                    for k, v in APPEARANCE_DEFAULTS.items()
                },
            }
            wave.setdefault("center_line", True)
            data = {**data, "waveform": wave}
            for key in APPEARANCE_DEFAULTS:
                _number(wave[key], "waveform." + key, 0.0, 1.0)
            if type(wave.get("center_line")) is not bool:
                raise ValueError("waveform.center_line must be boolean")
    motion = set(MOTION_DEFAULTS) & set(signal)
    if motion and profile != REFINED_RIBBON:
        raise ValueError("ribbon motion controls require filled-ribbon-v2")
    if profile == REFINED_RIBBON:
        signal = {**MOTION_DEFAULTS, **signal}
        data = {**data, "signal": signal}
        _number(signal["visual_noise"], "visual_noise", 0.0, 1.0)
        _number(signal["idle_activity"], "idle_activity", 0.0, 0.15)
        _number(signal["noise_rate"], "noise_rate", 0.1, 3.0)
        seed = signal["noise_seed"]
        if type(seed) is not int or not 0 <= seed <= 2147483647:
            raise ValueError("noise_seed must be an integer in [0, 2147483647]")
    if "detail_level" in signal and profile not in CONFIGURABLE_RIBBON_PROFILES:
        raise ValueError("signal.detail_level requires filled-ribbon-v2")
    normalization = signal.get("normalization")
    reference = isinstance(normalization, dict) and normalization.get("mode") == "reference"
    if "ribbon_surface" in signal and (
        signal["ribbon_surface"] != "aurora" or not reference
        or signal.get("center_weighted") is not True
    ):
        raise ValueError("ribbon_surface requires aurora with centered reference normalization")
    if "center_weighted" in signal and (
        not reference or not isinstance(signal["center_weighted"], bool)
    ):
        raise ValueError("center_weighted requires reference normalization and a boolean")
    if reference and (
        profile != REFINED_RIBBON or not isinstance(normalization, dict)
        or normalization.get("soft_clip") is not False
    ):
        raise ValueError("reference requires filled-ribbon-v2 and explicit soft_clip=false")
    if profile not in CONFIGURABLE_RIBBON_PROFILES:
        return data
    _keys(
        data,
        {
            "schema_version",
            "name",
            "description",
            "canvas",
            "waveform",
            "signal",
            "effects",
            "palette",
        },
        "preset",
    )
    _keys(data.get("canvas"), {"width", "height", "fps"}, "canvas")
    _keys(
        data.get("waveform"),
        {
            "style",
            "domain",
            "color",
            "amplitude",
            "stroke_width",
            "center_line",
            *APPEARANCE_DEFAULTS,
            *FOREGROUND_KEYS,
            "time_mode",
            "window_seconds",
        },
        "waveform",
    )
    _keys(
        signal,
        {
            "fixed_axis_profile",
            "detail_level",
            "scale",
            "smoothing",
            "normalization",
            "center_weighted",
            "ribbon_surface",
            "frequency",
            *MOTION_DEFAULTS,
        },
        "signal",
    )
    wave = data["waveform"]
    if wave.get("domain") != "frequency" or wave.get("style") != "filled":
        raise ValueError("filled-ribbon-v2 requires waveform.domain=frequency and style=filled")
    if wave.get("time_mode") is not None or wave.get("window_seconds", 5.0) != 5.0:
        raise ValueError("filled-ribbon-v2 does not support time/window controls")
    if (
        not isinstance(wave.get("color"), str)
        or re.fullmatch(r"#[0-9A-Fa-f]{6}", wave["color"]) is None
    ):
        raise ValueError("waveform.color must be #RRGGBB; service/CLI also resolve brand names")
    _number(wave.get("amplitude"), "waveform.amplitude", 0.01, 1.0)
    thickness = wave.get("stroke_width")
    if thickness is not None:
        _number(thickness, "waveform.stroke_width", 1.0, 12.0)
        if profile == MOVING_MOUTH and wave.get("center_line") is not True:
            raise ValueError("ribbon stroke_width requires center_line=true")
    detail = signal.get("detail_level", "balanced")
    if not isinstance(detail, str) or detail not in DETAIL_SETTINGS:
        raise ValueError("detail_level must be smooth, balanced or detailed")
    if signal.get("scale", "sqrt") not in ("linear", "sqrt", "cbrt", "log"):
        raise ValueError("Unsupported signal.scale")
    _number(signal.get("smoothing", 0.0), "signal.smoothing", 0.0, 0.5)
    norm = signal.get("normalization", {})
    _keys(norm, {"mode", "soft_clip"}, "signal.normalization")
    if norm.get("mode") not in ("auto", "none", "reference") or not isinstance(
        norm.get("soft_clip", False), bool
    ):
        raise ValueError("ribbon normalization supports auto/none/reference and boolean soft_clip")
    freq = signal.get("frequency", {})
    _keys(freq, {"range", "fmin_hz", "fmax_hz"}, "signal.frequency")
    if freq.get("range", "auto") != "auto":
        raise ValueError("refined ribbon supports frequency.range=auto or explicit Hz bounds")
    if ("fmin_hz" in freq) != ("fmax_hz" in freq):
        raise ValueError("signal.frequency requires both fmin_hz and fmax_hz or neither")
    for key in ("fmin_hz", "fmax_hz"):
        if key in freq:
            _number(freq[key], key, 0.01, 192000.0)
    if "fmin_hz" in freq and "fmax_hz" in freq and freq["fmin_hz"] >= freq["fmax_hz"]:
        raise ValueError("fmin_hz must be less than fmax_hz")
    effects = data.get("effects", {})
    _keys(effects, {"glow", "particles"}, "effects")
    glow = effects.get("glow", {})
    _keys(glow, {"enabled", "level", "color"}, "effects.glow")
    if glow.get("level") not in ("none", "low", "medium", "high"):
        raise ValueError("glow_level must be none, low, medium or high")
    if glow.get("enabled") is not (glow.get("level") != "none"):
        raise ValueError("glow.enabled must agree with glow.level")
    if glow.get("color", wave["color"]) != wave["color"]:
        raise ValueError("independent glow color is unsupported; use waveform.color")
    particles = effects.get("particles", {"enabled": False})
    _keys(particles, {"enabled"}, "effects.particles")
    if particles.get("enabled") is not False:
        raise ValueError("refined ribbon does not support particles")
    return data


def apply_public_appearance(
    preset: VisualPreset,
    *,
    detail_level: str | None = None,
    waveform_color: str | None = None,
    glow_level: str | None = None,
    amplitude: float | None = None,
    stroke_width: float | None = None,
    visual_noise: float | None = None,
    idle_activity: float | None = None,
    noise_rate: float | None = None,
    noise_seed: int | None = None,
    reflection_opacity: float | None = None,
    center_line: bool | None = None,
    center_line_extent: float | None = None,
    center_line_opacity: float | None = None,
    background_mode: str | None = None,
    color_mode: str | None = None,
) -> VisualPreset:
    """Explicit overrides beat preset defaults, on a fully validated private copy."""
    from ewp_waveform.config.models import VisualPreset

    appearance = dict(
        reflection_opacity=reflection_opacity,
        center_line=center_line,
        center_line_extent=center_line_extent,
        center_line_opacity=center_line_opacity,
        background_mode=background_mode,
        color_mode=color_mode,
    )
    if (
        any(v is not None for v in appearance.values())
        and preset.signal.get("fixed_axis_profile") != REFINED_RIBBON
    ):
        raise ValueError("reflection/horizon overrides require filled-ribbon-v2")
    motion = dict(
        visual_noise=visual_noise,
        idle_activity=idle_activity,
        noise_rate=noise_rate,
        noise_seed=noise_seed,
    )
    if (
        any(v is not None for v in motion.values())
        and preset.signal.get("fixed_axis_profile") != REFINED_RIBBON
    ):
        raise ValueError("ribbon motion controls require filled-ribbon-v2")
    refined = preset.signal.get("fixed_axis_profile") in CONFIGURABLE_RIBBON_PROFILES
    if not refined and any(x is not None for x in (detail_level, amplitude, stroke_width)):
        raise ValueError("New detail/height/thickness overrides require filled-ribbon-v2")
    if all(
        x is None
        for x in (
            detail_level,
            waveform_color,
            glow_level,
            amplitude,
            stroke_width,
            *motion.values(),
            *appearance.values(),
        )
    ):
        preset.validate_fixed_axis_profile()
        return preset
    if waveform_color is not None and color_mode == "auto":
        raise ValueError("waveform_color conflicts with color_mode=auto; omit color or use custom")
    data = preset.model_dump()
    if waveform_color is not None and preset.signal.get("fixed_axis_profile") == REFINED_RIBBON:
        data["waveform"]["color_mode"] = "custom"
    data["waveform"].update({k: v for k, v in appearance.items() if v is not None})
    data["signal"].update({k: v for k, v in motion.items() if v is not None})
    if detail_level is not None:
        data["signal"]["detail_level"] = detail_level
    if amplitude is not None:
        _number(amplitude, "amplitude", 0.01, 1.0)
        data["waveform"]["amplitude"] = amplitude
    if stroke_width is not None:
        _number(stroke_width, "stroke_width", 1.0, 12.0)
        data["waveform"]["stroke_width"] = stroke_width
    if waveform_color is not None:
        color = resolve_color(waveform_color)
        data["waveform"]["color"] = color
        glow = data["effects"].get("glow")
        if isinstance(glow, dict):
            glow["color"] = color
    if glow_level is not None:
        if glow_level not in ("none", "low", "medium", "high"):
            raise ValueError("glow_level must be none, low, medium or high")
        data["effects"]["glow"] = {
            **data["effects"].get("glow", {}),
            "level": glow_level,
            "enabled": glow_level != "none",
        }
    return VisualPreset.model_validate(data)


def ribbon_finish(
    preset: VisualPreset,
) -> tuple[float, bool, float, float, float] | None:
    """Validated post-glow alpha contract; stroke_width remains baseline thickness."""
    if preset.signal.get("fixed_axis_profile") != REFINED_RIBBON:
        return None
    wave = preset.waveform
    assert wave.reflection_opacity is not None
    assert wave.center_line_extent is not None and wave.center_line_opacity is not None
    return (
        wave.reflection_opacity,
        bool(wave.center_line),
        wave.stroke_width or 1.0,
        wave.center_line_extent,
        wave.center_line_opacity,
    )
