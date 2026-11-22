"""WCAG relative-luminance contrast. Ratios are computed, not estimated."""

from __future__ import annotations


def _channel(value: float) -> float:
    if value <= 0.04045:
        return value / 12.92
    return ((value + 0.055) / 1.055) ** 2.4


def relative_luminance(hex_color: str) -> float:
    text = hex_color.strip().lstrip("#")
    if len(text) != 6:
        raise ValueError(f"expected RRGGBB, got {hex_color!r}")
    red, green, blue = (int(text[i : i + 2], 16) / 255 for i in (0, 2, 4))
    return (
        0.2126 * _channel(red)
        + 0.7152 * _channel(green)
        + 0.0722 * _channel(blue)
    )


def contrast_ratio(foreground: str, background: str) -> float:
    lighter = max(relative_luminance(foreground), relative_luminance(background))
    darker = min(relative_luminance(foreground), relative_luminance(background))
    return (lighter + 0.05) / (darker + 0.05)


def aa_text(ratio: float, *, large: bool = False) -> bool:
    return ratio >= (3.0 if large else 4.5)


def aa_ui(ratio: float) -> bool:
    return ratio >= 3.0
