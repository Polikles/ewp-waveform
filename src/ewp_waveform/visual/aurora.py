"""Native-size, straight-alpha shading of the centered frequency field."""

from __future__ import annotations

import colorsys
import math
from collections.abc import Sequence

import numpy as np

from ewp_waveform.config.models import VisualPreset
from ewp_waveform.config.ribbon import ribbon_finish
from ewp_waveform.ffmpeg.draw import parse_rgb, peak_half_height


class Aurora:
    """One color family per render. Only the time and field change per frame."""

    def __init__(self, preset: VisualPreset, glow: float) -> None:
        width, height = preset.canvas.width, preset.canvas.height
        self.width, self.height = width, height
        self.half = height // 2
        self.peak = peak_half_height(height, glow, preset.waveform.amplitude)
        self.glow = glow
        self.x = np.linspace(-1, 1, width, dtype=np.float32)[None, :]
        self.y = np.arange(self.half, dtype=np.float32)[:, None] + 0.5
        finish = ribbon_finish(preset)
        if finish is None:
            raise ValueError("Aurora requires the reference ribbon controls")
        reflection, line, thickness, extent, opacity = finish
        self.reflection = reflection * np.exp(-self.y / 88)
        self.line = (np.abs(self.x) <= extent) * np.float32(opacity / .55 if line else 0)
        self.stroke = np.exp(-2 * np.maximum(self.y - (thickness - 1) / 2, 0) ** 2)

        # Rotate the study's blue-to-cyan highlights around the selected hue.
        # Desaturated inputs remain neutral. Hue never changes coverage.
        r, g, b = parse_rgb(preset.waveform.color)
        hue, saturation, value = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        anchor = colorsys.rgb_to_hsv(0, 174 / 255, 1)[0]

        def tint(red: float, green: float, blue: float) -> tuple[float, float, float]:
            h, s, v = colorsys.rgb_to_hsv(red, green, blue)
            # Keep warm hues between amber and lemon at both ends of the wave.
            shift = (h - anchor) * (1 if .35 <= hue <= .8 else -.65)
            return colorsys.hsv_to_rgb((hue + shift) % 1, s * saturation, v * value)

        self.outer = tint(.17, .45, 1.28)
        self.inner = tint(.02, .98, 1.28)
        self.rim = tint(.31, .72, .86)
        self.axis = tint(.27, .86, 1)
        self.value = value

    def frame(self, columns: Sequence[float], seconds: float) -> bytes:
        """Evaluate seven nested contours at absolute audio time, without history."""
        a = np.asarray(columns, dtype=np.float32)[None, :] * self.peak
        if a.shape[1] != self.width:
            raise ValueError("Aurora contour width does not match the canvas")
        # Outside the largest Gaussian and glow tails, alpha rounds to zero.
        depth = min(self.half, math.ceil(float(a.max()) + max(20, self.glow * 6)))
        x, y = self.x, self.y[:depth]
        d = a - y
        weight = np.clip(a * .135, 0, 1)
        w = np.minimum(y / (a + .15), 1)
        hue = .5 + .5 * np.cos(x * 4.4 + .24 * math.sin(1.04 * seconds))
        phase = x * 7.7 - seconds * .85
        rim = np.exp(-d * d * .64) * weight
        film = np.clip(d + .5, 0, 1) * (.18 + .46 * w * w)
        layers = np.zeros_like(d)
        bend = phase * 1.35 + .26 * np.sin(seconds + x * 14)
        for k in range(1, 8):
            f = k / 8
            layer = a * (f + .51 * f * (1 - f) * np.sin(bend + f * 2.18))
            layers += np.exp(-2.2 * (y - layer) ** 2) * (.15 + .31 * f)
        film += layers * np.minimum(a / 32, 1) * (.7 + .3 * np.sin(phase + w * 2.8) ** 2)
        beam = film.copy()
        if self.glow > 0:
            beam += .37 * weight * np.exp(-np.abs(d) * (1.2 / self.glow))
            beam += np.exp(-y * .26) * (.12 + .22 * weight) * self.line
        shine = self.stroke[:depth] * (.62 + .23 * hue) * self.line
        energy = .91 + .09 * np.cos(phase * 2.1)
        white = .34 * rim ** 2
        light = (1.28 * beam + .86 * rim + shine) * energy + white
        alpha = np.minimum(light * 240, 255)
        # Exactly clear the outermost rows, including the faint halo.
        alpha *= np.minimum((self.half - .5 - y) / 4, 1)
        rgba = np.zeros((self.height, self.width, 4), dtype=np.uint8)
        upper = rgba[self.half - depth:self.half][::-1]
        lower = rgba[self.height - self.half:self.height - self.half + depth]
        upper[:, :, 3] = np.rint(alpha)
        lower[:, :, 3] = np.rint(alpha * self.reflection[:depth])
        # Store straight RGB for Resolve. Only alpha fades in the reflection.
        scale = (255 * 240) / np.maximum(alpha, 1)
        for channel in range(3):
            tone = self.outer[channel] * (1 - hue) + self.inner[channel] * hue
            rgb = beam * tone + self.rim[channel] * rim + self.axis[channel] * shine
            rgb = rgb * energy + white * self.value
            upper[:, :, channel] = np.minimum(rgb * scale, 255)
        lower[:, :, :3] = upper[:, :, :3]
        return rgba.tobytes()
