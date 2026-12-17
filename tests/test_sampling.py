"""Tests for reference-image color sampling."""

import pytest
from PIL import Image

from skinlib.sampling import image_color_counts, palette_of_image


def _img(colors, size=4):
    """A ``size`` x ``size`` RGBA image painted row by row from ``colors``."""
    im = Image.new("RGBA", (size, size))
    px = im.load()
    for y in range(size):
        for x in range(size):
            px[x, y] = colors[(y * size + x) % len(colors)]
    return im


def test_palette_merges_near_identical_colors_by_default():
    # Three hand-drawn reds are one color to a noisy reference image.
    reds = _img([(200, 10, 10, 255), (206, 12, 11, 255), (199, 9, 9, 255)])
    assert palette_of_image(reds, 8) == [(192, 0, 0, 255)]


def test_palette_keeps_exact_colors_when_asked():
    # Binning would darken both of these; matching wants the real values.
    im = _img([(253, 251, 154, 255), (200, 205, 180, 255)])
    assert sorted(palette_of_image(im, 8, quantize=False)) == sorted(
        [(253, 251, 154, 255), (200, 205, 180, 255)])


def test_palette_respects_a_mask():
    im = _img([(200, 0, 0, 255), (0, 0, 200, 255)])
    mask = Image.new("L", (4, 4), 0)
    mask.putpixel((0, 0), 255)
    assert palette_of_image(im, 8, mask, quantize=False) == [(200, 0, 0, 255)]


def test_transparent_pixels_never_count():
    im = _img([(200, 0, 0, 255), (0, 0, 200, 0)])
    assert palette_of_image(im, 8, quantize=False) == [(200, 0, 0, 255)]


def test_image_color_counts_inclusive_alpha_and_rgb_keys():
    im = Image.new("RGBA", (4, 1))
    im.putpixel((0, 0), (10, 20, 30, 128))
    im.putpixel((1, 0), (10, 20, 30, 255))
    im.putpixel((2, 0), (40, 50, 60, 127))
    im.putpixel((3, 0), (70, 80, 90, 200))

    # alpha_min is inclusive at 128 and keys ignore alpha.
    assert image_color_counts(im) == {
        (10, 20, 30): 2,
        (70, 80, 90): 1,
    }
    assert image_color_counts(im, alpha_min=129) == {
        (10, 20, 30): 1,
        (70, 80, 90): 1,
    }
    assert image_color_counts(im, alpha_min=256) == {}


def test_image_color_counts_respects_mask():
    im = Image.new("RGBA", (4, 1))
    for x, color in enumerate([(1, 2, 3, 255), (1, 2, 3, 255),
                               (4, 5, 6, 255), (4, 5, 6, 255)]):
        im.putpixel((x, 0), color)
    mask = Image.new("L", (4, 1), 0)
    mask.putpixel((0, 0), 128)   # > 127 counts
    mask.putpixel((1, 0), 127)   # <= 127 excluded
    mask.putpixel((2, 0), 255)
    mask.putpixel((3, 0), 200)
    assert image_color_counts(im, mask=mask) == {
        (1, 2, 3): 1,
        (4, 5, 6): 2,
    }


def test_image_color_counts_rejects_mismatched_mask():
    im = Image.new("RGBA", (2, 2))
    mask = Image.new("L", (3, 2))
    with pytest.raises(ValueError, match="mask"):
        image_color_counts(im, mask=mask)


def test_palette_of_image_preserves_strict_alpha_threshold():
    # Existing palette_of_image counts a > 128 (>= 129), unlike the inclusive
    # alpha_min default of image_color_counts.
    im = Image.new("RGBA", (2, 1))
    im.putpixel((0, 0), (200, 0, 0, 128))
    im.putpixel((1, 0), (0, 200, 0, 129))
    assert palette_of_image(im, 8, quantize=False) == [(0, 200, 0, 255)]
    assert palette_of_image(Image.new("RGBA", (1, 1), (200, 0, 0, 128)),
                            8, quantize=False) == []
