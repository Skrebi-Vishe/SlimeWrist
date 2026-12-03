# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Small immutable spatial colour field shared by desktop and VR materials."""

from dataclasses import dataclass
from math import exp

COLS, ROWS = 6, 4
STRENGTH = 0.14


@dataclass(frozen=True)
class ColorField:
    colors: tuple

    @property
    def average(self):
        return tuple(round(sum(v[c] for v in self.colors) / len(self.colors)) for c in range(3))


def uniform(rgb=None):
    return ColorField((tuple(rgb or (0, 0, 0)),) * (COLS * ROWS))


def field_from_samples(samples):
    """Diffuse overlapping Gaussian lights; retain their position and hue."""
    if not samples:
        return None
    colors = []
    for row in range(ROWS):
        v = row / (ROWS - 1)
        for col in range(COLS):
            u = col / (COLS - 1)
            total = [0.0, 0.0, 0.0]
            weight = 0.0
            for x, y, rgb in samples:
                w = exp(-((u - x) ** 2 + (v - y) ** 2) / (2 * 0.25**2))
                weight += w
                for c in range(3):
                    total[c] += rgb[c] * w
            colors.append(tuple(round(c / max(weight, 1e-12), 1) for c in total))
    return ColorField(tuple(colors))


def smooth(previous, current, factor=0.72):
    if current is None:
        return None
    if not isinstance(previous, ColorField):
        return current
    colors = tuple(
        tuple(b if abs(a - b) < 0.35 else round(a + (b - a) * factor, 1) for a, b in zip(old, new))
        for old, new in zip(previous.colors, current.colors)
    )
    return ColorField(colors)
