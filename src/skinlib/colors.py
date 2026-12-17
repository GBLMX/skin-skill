"""Color utilities for Minecraft skins (pure functions, no state)."""

from __future__ import annotations

import colorsys
import math
from typing import List, Optional, Sequence, Tuple

Color = Tuple[int, int, int, int]
_SPACES = ("rgb", "hsl", "oklab", "lab")


def _clamp(v: float) -> int:
    return max(0, min(255, round(v)))


def parse_color(s: str) -> Color:
    """Parse 'R,G,B', 'R,G,B,A', '#RRGGBB', or '#RRGGBBAA' into RGBA."""
    s = s.strip()
    if s.startswith("#"):
        h = s[1:]
        if len(h) == 6:
            return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (255,)
        if len(h) == 8:
            return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4, 6))
        raise ValueError(f"bad hex color {s!r}")
    parts = [p.strip() for p in s.split(",")]
    if len(parts) == 3:
        parts.append("255")
    if len(parts) != 4:
        raise ValueError(f"color must be R,G,B[,A] or hex: {s!r}")
    return tuple(int(p) for p in parts)


def _clamped_rgba(color: Sequence[float]) -> Color:
    """Normalize an RGB or RGBA sequence to clamped 8-bit RGBA."""
    vals = tuple(color)
    if len(vals) == 3:
        vals = vals + (255,)
    if len(vals) != 4:
        raise ValueError(f"color must be RGB or RGBA, got {color!r}")
    r, g, b, a = vals
    return (_clamp(r), _clamp(g), _clamp(b), _clamp(a))


def _unpack_space_color(color: Sequence[float],
                        alpha: Optional[float]) -> Tuple[float, float, float, float]:
    vals = tuple(color)
    if len(vals) == 3:
        return (vals[0], vals[1], vals[2], 255 if alpha is None else alpha)
    if len(vals) == 4:
        return (vals[0], vals[1], vals[2], vals[3] if alpha is None else alpha)
    raise ValueError(f"expected 3 or 4 color components, got {color!r}")


def _validate_space(space: str) -> None:
    if space not in _SPACES:
        raise ValueError(
            f"unknown color space {space!r}; expected one of {', '.join(_SPACES)}"
        )


def _srgb_to_linear(v: float) -> float:
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def _linear_to_srgb(v: float) -> float:
    v = max(0.0, min(1.0, v))
    return v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1.0 / 2.4) - 0.055


def rgb_to_oklab(color: Sequence[float]) -> Tuple[float, float, float, int]:
    """Convert an sRGB(A) color to Oklab ``(L, a, b, alpha)`` under D65.

    Uses Björn Ottosson's Oklab matrices. Input channels and alpha are
    clamped to 8-bit sRGB; alpha is preserved.
    """
    r8, g8, b8, alpha = _clamped_rgba(color)
    r = _srgb_to_linear(r8 / 255.0)
    g = _srgb_to_linear(g8 / 255.0)
    b = _srgb_to_linear(b8 / 255.0)
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_ = l ** (1.0 / 3.0)
    m_ = m ** (1.0 / 3.0)
    s_ = s ** (1.0 / 3.0)
    return (
        0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
        1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
        0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_,
        alpha,
    )


def oklab_to_rgb(oklab: Sequence[float], alpha: Optional[float] = None) -> Color:
    """Convert Oklab ``(L, a, b[, alpha])`` to clamped 8-bit sRGB RGBA."""
    lightness, a_ok, b_ok, a = _unpack_space_color(oklab, alpha)
    lightness = max(0.0, min(1.0, float(lightness)))
    l_ = lightness + 0.3963377774 * a_ok + 0.2158037573 * b_ok
    m_ = lightness - 0.1055613458 * a_ok - 0.0638541728 * b_ok
    s_ = lightness - 0.0894841775 * a_ok - 1.2914855480 * b_ok
    l = l_ * l_ * l_
    m = m_ * m_ * m_
    s = s_ * s_ * s_
    r = +4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s
    g = -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s
    b = -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s
    return (
        _clamp(_linear_to_srgb(r) * 255.0),
        _clamp(_linear_to_srgb(g) * 255.0),
        _clamp(_linear_to_srgb(b) * 255.0),
        _clamp(a),
    )


def rgb_to_hsl(color: Sequence[float]) -> Tuple[float, float, float, int]:
    """Convert an sRGB(A) color to HSL ``(hue_degrees, saturation, lightness, alpha)``.

    Hue is in ``[0, 360)`` degrees; saturation and lightness are ``[0, 1]``.
    Input channels and alpha are clamped to 8-bit sRGB; alpha is preserved.
    """
    r8, g8, b8, alpha = _clamped_rgba(color)
    h, l, s = colorsys.rgb_to_hls(r8 / 255.0, g8 / 255.0, b8 / 255.0)
    return ((h * 360.0) % 360.0, s, l, alpha)


def hsl_to_rgb(hsl: Sequence[float], alpha: Optional[float] = None) -> Color:
    """Convert HSL ``(hue_degrees, saturation, lightness[, alpha])`` to sRGB RGBA."""
    h, s, l, a = _unpack_space_color(hsl, alpha)
    h = float(h) % 360.0
    s = max(0.0, min(1.0, float(s)))
    l = max(0.0, min(1.0, float(l)))
    r, g, b = colorsys.hls_to_rgb(h / 360.0, l, s)
    return (_clamp(r * 255.0), _clamp(g * 255.0), _clamp(b * 255.0), _clamp(a))


def _mix_hsl(c1: Color, c2: Color, t: float) -> Color:
    h1, s1, l1, a1 = rgb_to_hsl(c1)
    h2, s2, l2, a2 = rgb_to_hsl(c2)
    dh = ((h2 - h1 + 180.0) % 360.0) - 180.0
    h = (h1 + dh * t) % 360.0
    return hsl_to_rgb((
        h,
        s1 + (s2 - s1) * t,
        l1 + (l2 - l1) * t,
        a1 + (a2 - a1) * t,
    ))


def _mix_oklab(c1: Color, c2: Color, t: float) -> Color:
    L1, A1, B1, a1 = rgb_to_oklab(c1)
    L2, A2, B2, a2 = rgb_to_oklab(c2)
    return oklab_to_rgb((
        L1 + (L2 - L1) * t,
        A1 + (A2 - A1) * t,
        B1 + (B2 - B1) * t,
        a1 + (a2 - a1) * t,
    ))


def _mix_lab(c1: Color, c2: Color, t: float) -> Color:
    # Lazy import: harmonize is a higher-level module and must not form a cycle.
    from .harmonize import lab_to_rgb, rgb_to_lab
    L1, A1, B1 = rgb_to_lab(c1)
    L2, A2, B2 = rgb_to_lab(c2)
    alpha = _clamp(c1[3] + (c2[3] - c1[3]) * t)
    r, g, b, _ = lab_to_rgb((
        L1 + (L2 - L1) * t,
        A1 + (A2 - A1) * t,
        B1 + (B2 - B1) * t,
    ), alpha=alpha)
    return (_clamp(r), _clamp(g), _clamp(b), alpha)


def mix(c1: Color, c2: Color, t: float, *, space: str = "rgb") -> Color:
    """Linear interpolation between two RGBA colors (t in [0,1]).

    ``space`` is one of ``"rgb"`` (default, legacy behavior), ``"hsl"``
    (shortest hue arc), ``"oklab"`` or ``"lab"``. Alpha is always
    interpolated linearly; the result is a clamped 4-tuple.
    """
    t = max(0.0, min(1.0, t))
    if space == "rgb":
        if len(c1) == 4 and len(c2) == 4:
            return tuple(_clamp(a + (b - a) * t) for a, b in zip(c1, c2))
        c1n = _clamped_rgba(c1)
        c2n = _clamped_rgba(c2)
        return tuple(_clamp(a + (b - a) * t) for a, b in zip(c1n, c2n))
    _validate_space(space)
    c1n = _clamped_rgba(c1)
    c2n = _clamped_rgba(c2)
    if t <= 0.0:
        return c1n
    if t >= 1.0:
        return c2n
    if space == "hsl":
        return _mix_hsl(c1n, c2n, t)
    if space == "oklab":
        return _mix_oklab(c1n, c2n, t)
    return _mix_lab(c1n, c2n, t)


def shade(color: Color, factor: float) -> Color:
    """Scale RGB by factor (darken <1, lighten >1); alpha unchanged."""
    r, g, b, a = color
    return (_clamp(r * factor), _clamp(g * factor), _clamp(b * factor), a)


def add_rgb(color: Color, d: int) -> Color:
    """Add ``d`` to each RGB channel (clamped); alpha unchanged."""
    r, g, b, a = color
    return (_clamp(r + d), _clamp(g + d), _clamp(b + d), a)


def gray(color: Color) -> Color:
    """Luminance-based grayscale, alpha unchanged."""
    r, g, b, a = color
    v = _clamp(0.299 * r + 0.587 * g + 0.114 * b)
    return (v, v, v, a)


def blend(src: Color, dst: Color) -> Color:
    """Alpha-composite src over dst (both RGBA)."""
    sa = src[3] / 255.0
    da = dst[3] / 255.0
    out_a = sa + da * (1 - sa)
    if out_a == 0:
        return (0, 0, 0, 0)
    out = tuple(_clamp((sc * sa + dc * da * (1 - sa)) / out_a)
                for sc, dc in zip(src[:3], dst[:3]))
    return (*out, _clamp(out_a * 255))


def gradient(c1: Color, c2: Color, steps: int, *,
             space: str = "rgb") -> List[Color]:
    """Return `steps` colors interpolating c1 -> c2 (inclusive).

    ``space`` selects the interpolation space (default ``"rgb"``).
    """
    _validate_space(space)
    if steps <= 1:
        return [c1]
    return [mix(c1, c2, i / (steps - 1), space=space) for i in range(steps)]


def palette(c1: Color, c2: Color, c3: Color, steps: int, *,
            space: str = "rgb") -> List[Color]:
    """Two-segment gradient c1 -> c2 -> c3 (legacy RGB by default)."""
    _validate_space(space)
    half = steps // 2
    return (gradient(c1, c2, half + 1, space=space)[:-1]
            + gradient(c2, c3, steps - half, space=space))


def ramp(c1: Color, c2: Color, steps: int, *, space: str = "oklab",
         hue_shift: float = 0.0) -> List[Color]:
    """Automatic two-color gradient in ``space`` (default ``"oklab"``).

    ``steps <= 1`` returns ``[c1]``; for ``steps >= 2`` the endpoints are
    exactly ``c1`` and ``c2``. ``hue_shift`` (degrees) rotates intermediate
    colors' HSL hue by ``hue_shift * sin(pi * u)`` so endpoints stay
    unchanged. Alpha is interpolated linearly; there is no randomness.
    """
    _validate_space(space)
    if steps <= 1:
        return [c1]
    out: List[Color] = []
    last = steps - 1
    for i in range(steps):
        if i == 0:
            out.append(c1)
            continue
        if i == last:
            out.append(c2)
            continue
        u = i / last
        color = mix(c1, c2, u, space=space)
        if hue_shift:
            h, s, l, a = rgb_to_hsl(color)
            color = hsl_to_rgb((h + hue_shift * math.sin(math.pi * u), s, l, a))
        out.append(color)
    return out


def gradient_stops(stops: Sequence[Color], steps: int, *,
                   space: str = "oklab") -> List[Color]:
    """Multi-stop gradient with evenly spaced stops in ``space``.

    Requires at least two RGBA color stops; stops are validated (4-tuples).
    ``steps <= 1`` returns ``[stops[0]]``, matching :func:`gradient`.
    Endpoints are preserved exactly; intermediate colors interpolate between
    adjacent stops.
    """
    _validate_space(space)
    try:
        stop_list = [tuple(stop) for stop in stops]
    except TypeError as exc:
        raise ValueError("stops must be an iterable of RGBA colors") from exc
    if len(stop_list) < 2:
        raise ValueError("gradient_stops requires at least 2 color stops")
    for stop in stop_list:
        if len(stop) != 4 or not all(
            isinstance(v, (int, float)) for v in stop
        ):
            raise ValueError(
                f"each color stop must be an RGBA 4-tuple, got {stop!r}"
            )
    if steps <= 1:
        return [stop_list[0]]
    out: List[Color] = []
    last = steps - 1
    count = len(stop_list)
    for i in range(steps):
        if i == 0:
            out.append(stop_list[0])
            continue
        if i == last:
            out.append(stop_list[-1])
            continue
        u = i / last
        scaled = u * (count - 1)
        idx = int(math.floor(scaled))
        if idx >= count - 1:
            idx = count - 2
            local = 1.0
        else:
            local = scaled - idx
        out.append(mix(stop_list[idx], stop_list[idx + 1], local, space=space))
    return out
