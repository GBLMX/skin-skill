"""Tests for pure color math."""

import math

import pytest

from skinlib import mix, shade, gray, blend, gradient
from skinlib.colors import (
    gradient_stops,
    hsl_to_rgb,
    oklab_to_rgb,
    palette,
    ramp,
    rgb_to_hsl,
    rgb_to_oklab,
)


def test_mix_endpoints_and_clamp():
    assert mix((0, 0, 0, 255), (255, 255, 255, 255), 0.0) == (0, 0, 0, 255)
    assert mix((0, 0, 0, 255), (255, 255, 255, 255), 1.0) == (255, 255, 255, 255)
    assert mix((0, 0, 0, 255), (100, 100, 100, 255), 0.5) == (50, 50, 50, 255)
    # out-of-range t is clamped
    assert mix((0, 0, 0, 255), (255, 255, 255, 255), 5.0) == (255, 255, 255, 255)


def test_shade():
    assert shade((100, 100, 100, 255), 0.5) == (50, 50, 50, 255)
    assert shade((100, 100, 100, 255), 2.0) == (200, 200, 200, 255)
    assert shade((255, 255, 255, 128), 3.0) == (255, 255, 255, 128)  # clamp + alpha kept


def test_gray():
    assert gray((255, 0, 0, 255))[:3] == (76, 76, 76)  # 0.299 * 255


def test_blend():
    assert blend((10, 20, 30, 255), (0, 0, 0, 0)) == (10, 20, 30, 255)
    assert blend((0, 0, 0, 0), (10, 20, 30, 255)) == (10, 20, 30, 255)


def test_gradient():
    g = gradient((0, 0, 0, 255), (255, 255, 255, 255), 3)
    assert g == [(0, 0, 0, 255), (128, 128, 128, 255), (255, 255, 255, 255)]


def test_palette_two_segments():
    p = palette((0, 0, 0, 255), (255, 255, 255, 255), (0, 0, 0, 255), 3)
    assert p[0] == (0, 0, 0, 255)
    assert p[-1] == (0, 0, 0, 255)


def test_mix_space_keyword_defaults_to_rgb():
    c1 = (10, 20, 30, 40)
    c2 = (250, 140, 60, 200)
    for t in (0.0, 0.25, 0.5, 1.0):
        assert mix(c1, c2, t) == mix(c1, c2, t, space="rgb")
    assert mix(c1, c2, 0.5, space="rgb") == (130, 80, 45, 120)


def test_mix_spaces_produce_expected_midpoints():
    black = (0, 0, 0, 255)
    white = (255, 255, 255, 255)
    red = (255, 0, 0, 255)
    blue = (0, 0, 255, 255)
    assert mix(black, white, 0.5, space="rgb") == (128, 128, 128, 255)
    assert mix(black, white, 0.5, space="oklab") == (99, 99, 99, 255)
    assert mix(black, white, 0.5, space="lab") == (119, 119, 119, 255)
    assert mix(red, blue, 0.5, space="rgb") == (128, 0, 128, 255)
    assert mix(red, blue, 0.5, space="hsl") == (255, 0, 255, 255)
    assert mix(red, blue, 0.5, space="oklab") == (140, 83, 162, 255)
    assert mix(red, blue, 0.5, space="lab") == (202, 0, 136, 255)


@pytest.mark.parametrize("space", ["rgb", "hsl", "oklab", "lab"])
def test_mix_endpoints_t_clamp_alpha_and_clamped_output(space):
    c1 = (10, 20, 30, 40)
    c2 = (200, 150, 100, 220)
    assert mix(c1, c2, 0.0, space=space) == c1
    assert mix(c1, c2, 1.0, space=space) == c2
    assert mix(c1, c2, -1.0, space=space) == c1
    assert mix(c1, c2, 2.0, space=space) == c2
    mid = mix(c1, c2, 0.5, space=space)
    assert isinstance(mid, tuple) and len(mid) == 4
    assert all(isinstance(v, int) and 0 <= v <= 255 for v in mid)
    assert mid[3] == 130
    # RGB legacy behavior still clamps output channels.
    assert mix((0, 0, 0, 0), (300, -20, 300, 300), 1.0) == (255, 0, 255, 255)


def test_mix_hsl_interpolates_saturation_and_lightness():
    assert mix((255, 0, 0, 255), (255, 255, 255, 255), 0.5,
               space="hsl") == (223, 159, 159, 255)


def test_mix_hsl_wraps_shortest_hue_arc():
    c350 = hsl_to_rgb((350, 1.0, 0.5, 255))
    c10 = hsl_to_rgb((10, 1.0, 0.5, 255))
    assert mix(c350, c10, 0.5, space="hsl") == (255, 0, 0, 255)
    assert mix(c10, c350, 0.5, space="hsl") == (255, 0, 0, 255)


def test_rgb_to_hsl_primaries_and_gray():
    for color, expected_hue in (
        ((255, 0, 0, 42), 0.0),
        ((0, 255, 0, 255), 120.0),
        ((0, 0, 255, 255), 240.0),
    ):
        h, s, l, a = rgb_to_hsl(color)
        assert h == pytest.approx(expected_hue, abs=1e-9)
        assert s == pytest.approx(1.0)
        assert l == pytest.approx(0.5)
        assert a == color[3]
    h, s, l, a = rgb_to_hsl((128, 128, 128, 7))
    assert h == 0.0
    assert s == 0.0
    assert l == pytest.approx(128 / 255.0)
    assert a == 7


@pytest.mark.parametrize("color", [
    (0, 0, 0, 255),
    (255, 255, 255, 255),
    (255, 0, 0, 255),
    (0, 255, 0, 255),
    (0, 0, 255, 255),
    (128, 64, 32, 77),
    (12, 34, 56, 90),
    (250, 123, 7, 1),
])
def test_oklab_and_hsl_roundtrips_preserve_alpha(color):
    hsl = hsl_to_rgb(rgb_to_hsl(color))
    oklab = oklab_to_rgb(rgb_to_oklab(color))
    assert len(hsl) == 4 and len(oklab) == 4
    assert hsl[3] == color[3] and oklab[3] == color[3]
    assert all(abs(x - y) <= 1 for x, y in zip(hsl[:3], color[:3]))
    assert all(abs(x - y) <= 1 for x, y in zip(oklab[:3], color[:3]))


def test_oklab_reference_values():
    L, a, b, alpha = rgb_to_oklab((255, 0, 0, 255))
    assert L == pytest.approx(0.6279553606, abs=1e-6)
    assert a == pytest.approx(0.2248630611, abs=1e-6)
    assert b == pytest.approx(0.1258462985, abs=1e-6)
    assert alpha == 255
    L, a, b, _ = rgb_to_oklab((255, 255, 255, 255))
    assert L == pytest.approx(1.0, abs=1e-6)
    assert a == pytest.approx(0.0, abs=1e-6)
    assert b == pytest.approx(0.0, abs=1e-6)
    assert oklab_to_rgb((0.5, 0.0, 0.0, 123)) == (99, 99, 99, 123)


def test_conversions_clamp_inputs_and_wrap_hue():
    assert rgb_to_oklab((300, -10, 0, 999)) == rgb_to_oklab((255, 0, 0, 255))
    assert rgb_to_hsl((300, -10, 0, 999)) == rgb_to_hsl((255, 0, 0, 255))
    assert oklab_to_rgb((1.5, 0.0, 0.0, 300)) == (255, 255, 255, 255)
    assert oklab_to_rgb((-1.0, 0.0, 0.0, -5)) == (0, 0, 0, 0)
    assert hsl_to_rgb((370, 0.5, 0.5, 300)) == (191, 85, 64, 255)
    assert hsl_to_rgb((0, 2.0, 1.0, -10)) == (255, 255, 255, 0)


def test_unknown_color_space_is_rejected():
    c1 = (0, 0, 0, 255)
    c2 = (255, 255, 255, 255)
    for call in (
        lambda: mix(c1, c2, 0.5, space="cmyk"),
        lambda: gradient(c1, c2, 3, space="cmyk"),
        lambda: palette(c1, c2, c1, 3, space="cmyk"),
        lambda: ramp(c1, c2, 3, space="cmyk"),
        lambda: gradient_stops([c1, c2], 3, space="cmyk"),
    ):
        with pytest.raises(ValueError, match="unknown color space"):
            call()


def test_ramp_steps_endpoints_and_alpha():
    c1 = (10, 20, 30, 40)
    c2 = (200, 150, 100, 220)
    assert ramp(c1, c2, 0) == [c1]
    assert ramp(c1, c2, 1) == [c1]
    assert ramp(c1, c2, 2) == [c1, c2]
    out = ramp(c1, c2, 5)
    assert len(out) == 5
    assert out[0] == c1 and out[-1] == c2
    assert [c[3] for c in out] == [40, 85, 130, 175, 220]


def test_ramp_defaults_to_oklab_and_honors_space():
    black = (0, 0, 0, 255)
    white = (255, 255, 255, 255)
    assert ramp(black, white, 3) == [
        (0, 0, 0, 255), (99, 99, 99, 255), (255, 255, 255, 255),
    ]
    assert ramp(black, white, 3, space="rgb")[1] == (128, 128, 128, 255)
    assert ramp(black, white, 3, space="hsl")[1] == (128, 128, 128, 255)
    assert ramp(black, white, 3, space="lab")[1] == (119, 119, 119, 255)
    assert ramp(black, white, 4, space="oklab") == gradient(
        black, white, 4, space="oklab"
    )


def test_ramp_hue_shift_sine_weight_and_endpoints():
    red = (255, 0, 0, 255)
    assert ramp(red, red, 3, space="rgb", hue_shift=120.0) == [
        (255, 0, 0, 255), (0, 255, 0, 255), (255, 0, 0, 255),
    ]
    assert ramp(red, red, 3, space="rgb", hue_shift=-120.0)[1] == (0, 0, 255, 255)
    out = ramp(red, red, 5, space="rgb", hue_shift=120.0)
    assert out[0] == red and out[-1] == red
    assert out[2] == (0, 255, 0, 255)
    h, _, _, _ = rgb_to_hsl(out[1])
    assert h == pytest.approx(120.0 * math.sin(math.pi / 4), abs=0.5)
    c1 = (200, 20, 30, 10)
    c2 = (20, 40, 200, 250)
    shifted = ramp(c1, c2, 5, space="oklab", hue_shift=60.0)
    assert shifted[0] == c1 and shifted[-1] == c2
    assert [c[3] for c in shifted] == [10, 70, 130, 190, 250]


def test_gradient_stops_validation():
    red = (255, 0, 0, 255)
    blue = (0, 0, 255, 255)
    with pytest.raises(ValueError, match="at least 2 color stops"):
        gradient_stops([red], 3)
    with pytest.raises(ValueError, match="at least 2 color stops"):
        gradient_stops([], 3)
    with pytest.raises(ValueError, match="RGBA 4-tuple"):
        gradient_stops([red, (0, 0, 255)], 3)
    with pytest.raises(ValueError, match="RGBA 4-tuple"):
        gradient_stops([red, ("bad", 0, 0, 255)], 3)
    with pytest.raises(ValueError, match="iterable of RGBA colors"):
        gradient_stops(None, 3)


def test_gradient_stops_steps_endpoints_and_spaces():
    red = (255, 0, 0, 255)
    green = (0, 255, 0, 255)
    blue = (0, 0, 255, 255)
    black = (0, 0, 0, 255)
    white = (255, 255, 255, 255)
    assert gradient_stops([red, blue], 0) == [red]
    assert gradient_stops([red, blue], 1) == [red]
    assert gradient_stops([red, blue], 2) == [red, blue]
    assert gradient_stops([red, green, blue], 3, space="rgb") == [
        red, green, blue,
    ]
    assert gradient_stops([red, green, blue], 5, space="rgb") == [
        red,
        (128, 128, 0, 255),
        green,
        (0, 128, 128, 255),
        blue,
    ]
    assert gradient_stops([black, white], 3) == ramp(black, white, 3)
    assert gradient_stops([red, blue], 4, space="rgb") == gradient(
        red, blue, 4, space="rgb"
    )


def test_gradient_stops_alpha_is_linear_across_segments():
    stops = [(255, 0, 0, 0), (0, 255, 0, 128), (0, 0, 255, 255)]
    out = gradient_stops(stops, 5, space="rgb")
    assert [c[3] for c in out] == [0, 64, 128, 192, 255]
    assert out[0] == stops[0] and out[-1] == stops[-1]


def test_gradient_and_palette_accept_space():
    black = (0, 0, 0, 255)
    white = (255, 255, 255, 255)
    red = (255, 0, 0, 255)
    assert gradient(black, white, 3) == gradient(black, white, 3, space="rgb")
    assert gradient(black, white, 3, space="oklab") == [
        (0, 0, 0, 255), (99, 99, 99, 255), (255, 255, 255, 255),
    ]
    assert gradient(black, white, 1, space="oklab") == [black]
    assert palette(red, white, black, 5) == palette(
        red, white, black, 5, space="rgb"
    )
    p = palette(red, white, black, 5, space="oklab")
    assert len(p) == 5
    assert p[0] == red and p[2] == white and p[-1] == black
    assert p != palette(red, white, black, 5)
