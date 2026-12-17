"""Tests for vanilla Minecraft texture extraction (ADR-0010).

All fixtures are synthetic local files; no network or Mojang assets.
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest
from PIL import Image

from skinlib import colors as colors_mod
from skinlib import vanilla
from skinlib.vanilla import (
    TextureStats,
    VanillaAssets,
    extract_texture_colors,
    texture_stats,
)


def _img(pixels):
    """A one-row RGBA image from ``pixels`` (each an RGBA tuple)."""
    im = Image.new("RGBA", (len(pixels), 1), (0, 0, 0, 0))
    for x, pixel in enumerate(pixels):
        im.putpixel((x, 0), pixel)
    return im


def _save_png(path, image, mode=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    img = image if mode is None else image.convert(mode)
    img.save(path, format="PNG")
    return path


def _png_bytes(image, mode=None):
    buf = io.BytesIO()
    img = image if mode is None else image.convert(mode)
    img.save(buf, format="PNG")
    return buf.getvalue()


def _write_zip(path, files):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return path


# ---------------------------------------------------------------------------
# Direct images and measurement semantics
# ---------------------------------------------------------------------------

def test_direct_png_and_pil(tmp_path):
    img = Image.new("RGBA", (2, 2))
    img.putpixel((0, 0), (255, 0, 0, 255))
    img.putpixel((1, 0), (255, 0, 0, 255))
    img.putpixel((0, 1), (0, 0, 255, 255))
    img.putpixel((1, 1), (0, 0, 0, 0))
    png = _save_png(tmp_path / "reference.png", img)

    expected = [(255, 0, 0, 255), (0, 0, 255, 255)]
    assert extract_texture_colors(png) == expected
    assert extract_texture_colors(img) == expected

    weighted = extract_texture_colors(png, weights=True)
    assert [color for color, _ in weighted] == expected
    assert [weight for _, weight in weighted] == pytest.approx([2 / 3, 1 / 3])

    st = texture_stats(png)
    assert isinstance(st, TextureStats)
    assert st.colors == tuple(expected)
    assert st.weights == pytest.approx((2 / 3, 1 / 3))
    assert st.average == (170, 0, 85, 255)
    assert st.opaque_pixels == 3
    assert st.size == (2, 2)

    with pytest.raises(ValueError, match="direct PNG"):
        extract_texture_colors(png, texture="block/stone")
    with pytest.raises(ValueError, match="PIL.Image"):
        extract_texture_colors(img, texture="block/stone")
    with pytest.raises(ValueError, match="direct PNG"):
        texture_stats(png, texture="block/stone")


def test_alpha_cutoff_empty_and_average():
    transparent = Image.new("RGBA", (2, 2), (0, 0, 0, 0))
    assert extract_texture_colors(transparent) == []
    assert extract_texture_colors(transparent, weights=True) == []
    assert texture_stats(transparent) == TextureStats(
        colors=(), weights=(), average=None, opaque_pixels=0, size=(2, 2)
    )

    img = Image.new("RGBA", (3, 1))
    img.putpixel((0, 0), (100, 100, 100, 200))
    img.putpixel((1, 0), (200, 200, 200, 255))
    img.putpixel((2, 0), (10, 10, 10, 127))  # below default cutoff
    st = texture_stats(img)
    assert st.size == (3, 1)
    assert st.opaque_pixels == 2
    assert st.average == (150, 150, 150, 255)
    assert sum(st.weights) == pytest.approx(1.0)
    assert set(st.colors) == {(100, 100, 100, 255), (200, 200, 200, 255)}

    # alpha_min is inclusive: default 128 includes 128 and excludes 127.
    edge = _img([(10, 20, 30, 128), (40, 50, 60, 127)])
    assert extract_texture_colors(edge) == [(10, 20, 30, 255)]
    assert extract_texture_colors(edge, alpha_min=129) == []
    assert extract_texture_colors(edge, alpha_min=127) == [
        (10, 20, 30, 255),
        (40, 50, 60, 255),
    ]


def test_exact_vs_quantized_and_weights():
    img = _img([(200, 10, 10, 255), (206, 12, 11, 255), (199, 9, 9, 255)])
    exact = extract_texture_colors(img, quantize=False)
    assert sorted(exact) == sorted([
        (200, 10, 10, 255),
        (206, 12, 11, 255),
        (199, 9, 9, 255),
    ])
    weighted = extract_texture_colors(img, quantize=False, weights=True)
    assert [weight for _, weight in weighted] == pytest.approx(
        [1 / 3, 1 / 3, 1 / 3]
    )

    assert extract_texture_colors(img, quantize=True) == [(192, 0, 0, 255)]
    qweighted = extract_texture_colors(img, quantize=True, weights=True)
    assert [color for color, _ in qweighted] == [(192, 0, 0, 255)]
    assert [weight for _, weight in qweighted] == pytest.approx([1.0])


def test_n_limit_and_weights_use_all_qualifying_pixels():
    img = _img([(10, 0, 0, 255)] * 3 + [(50, 0, 0, 255)])
    st = texture_stats(img)
    assert st.colors == ((10, 0, 0, 255), (50, 0, 0, 255))
    assert st.weights == pytest.approx((0.75, 0.25))
    assert st.average == (20, 0, 0, 255)
    assert st.opaque_pixels == 4
    assert st.size == (4, 1)

    assert extract_texture_colors(img, n=1) == [(10, 0, 0, 255)]
    weighted = extract_texture_colors(img, n=1, weights=True)
    assert [color for color, _ in weighted] == [(10, 0, 0, 255)]
    assert [weight for _, weight in weighted] == pytest.approx([0.75])


def test_luminance_sort_dark_to_light():
    img = _img([(230, 230, 230, 255)] * 3 + [(30, 30, 30, 255)])
    assert extract_texture_colors(img, sort="frequency") == [
        (230, 230, 230, 255),
        (30, 30, 30, 255),
    ]
    assert extract_texture_colors(img, sort="luminance") == [
        (30, 30, 30, 255),
        (230, 230, 230, 255),
    ]
    assert texture_stats(img, sort="luminance").colors[0] == (30, 30, 30, 255)
    with pytest.raises(ValueError, match="sort"):
        extract_texture_colors(img, sort="alphabetical")


def test_luminance_falls_back_without_rgb_to_oklab(monkeypatch):
    monkeypatch.delattr(colors_mod, "rgb_to_oklab", raising=False)
    img = _img([(0, 255, 0, 255), (255, 0, 0, 255)])
    # Perceived luminance: red (54) is darker than green (182).
    assert extract_texture_colors(img, sort="luminance") == [
        (255, 0, 0, 255),
        (0, 255, 0, 255),
    ]


def test_luminance_uses_rgb_to_oklab_l_when_present(monkeypatch):
    calls = []

    def fake_rgb_to_oklab(color):
        r, _g, _b = color[:3]
        calls.append(tuple(color[:3]))
        return (r / 255.0, 0.0, 0.0)

    monkeypatch.setattr(colors_mod, "rgb_to_oklab", fake_rgb_to_oklab, raising=False)
    img = _img([(0, 255, 0, 255), (255, 0, 0, 255)])
    # Fake Oklab L: green=0.0, red=1.0 -> green first (fallback would put red).
    assert extract_texture_colors(img, sort="luminance") == [
        (0, 255, 0, 255),
        (255, 0, 0, 255),
    ]
    assert calls


# ---------------------------------------------------------------------------
# Java layout sources
# ---------------------------------------------------------------------------

def test_java_zip_source_and_name_normalization(tmp_path):
    stone = Image.new("RGBA", (2, 1))
    stone.putpixel((0, 0), (125, 125, 125, 255))
    stone.putpixel((1, 0), (150, 150, 150, 255))
    # Store as RGB so texture() proves the RGBA conversion.
    archive = _write_zip(tmp_path / "client.zip", {
        "assets/minecraft/textures/block/stone.png": _png_bytes(stone, mode="RGB"),
    })
    variants = [
        "block/stone",
        "/block/stone",
        "minecraft:block/stone",
        "textures/block/stone",
        "textures/block/stone.png",
        "block/stone.png",
        "assets/minecraft/textures/block/stone.png",
        "assets/minecraft/textures/block/stone",
    ]
    with VanillaAssets.open(archive) as assets:
        for variant in variants:
            img = assets.texture(variant)
            assert img.mode == "RGBA"
            assert img.size == (2, 1)
            assert img.getpixel((0, 0)) == (125, 125, 125, 255)
        # Each call returns an independent copy.
        img = assets.texture("block/stone")
        img.putpixel((0, 0), (0, 0, 0, 255))
        assert assets.texture("block/stone").getpixel((0, 0)) == (
            125, 125, 125, 255
        )
        assert assets.colors("block/stone") == [
            (125, 125, 125, 255),
            (150, 150, 150, 255),
        ]
        st = assets.stats("block/stone")
        assert st == texture_stats(archive, texture="block/stone")

    jar = tmp_path / "client.jar"
    jar.write_bytes(archive.read_bytes())
    with VanillaAssets.open(jar) as assets:
        assert assets.texture("block/stone").getpixel((0, 0)) == (
            125, 125, 125, 255
        )


def test_extracted_resource_pack_directory_and_namespace(tmp_path):
    pack = tmp_path / "pack"
    _save_png(
        pack / "assets/minecraft/textures/block/stone.png",
        _img([(1, 2, 3, 255)]),
    )
    _save_png(
        pack / "assets/custom/textures/block/stone.png",
        _img([(9, 8, 7, 255)]),
    )
    with VanillaAssets.open(pack) as assets:
        assert assets.layout == "java"
        assert assets.texture("block/stone").getpixel((0, 0)) == (1, 2, 3, 255)
        assert assets.texture("custom:block/stone").getpixel((0, 0)) == (
            9, 8, 7, 255
        )
    with VanillaAssets.open(pack, namespace="custom") as assets:
        assert assets.texture("block/stone").getpixel((0, 0)) == (9, 8, 7, 255)
    with VanillaAssets.open(pack, namespace="other") as assets:
        with pytest.raises(FileNotFoundError) as exc:
            assets.texture("block/stone")
        assert "assets/other/textures/block/stone.png" in str(exc.value)


def test_java_block_id_and_missing_errors(tmp_path):
    archive = _write_zip(tmp_path / "pack.zip", {
        "assets/minecraft/textures/block/stone.png": _png_bytes(
            _img([(1, 2, 3, 255)])
        ),
    })
    with VanillaAssets.open(archive) as assets:
        with pytest.raises(ValueError) as exc:
            assets.texture("grass_block")
        msg = str(exc.value)
        assert "block ID" in msg
        assert "not resolved automatically" in msg
        assert "block/stone" in msg
        assert "block/grass_block_top" in msg

        with pytest.raises(FileNotFoundError) as exc:
            assets.texture("block/missing")
        msg = str(exc.value)
        assert "assets/minecraft/textures/block/missing.png" in msg

    with pytest.raises(ValueError) as exc:
        extract_texture_colors(archive, texture="grass_block")
    assert "block ID" in str(exc.value)
    with pytest.raises(FileNotFoundError):
        VanillaAssets.open(tmp_path / "missing.zip")


@pytest.mark.parametrize("bad", [
    "../secret",
    "block/../../secret",
    "../assets/minecraft/textures/block/stone",
    "assets/../../secret",
    "/etc/passwd",
    "//server/share/secret",
    "C:/Windows/win.ini",
    "block\\..\\..\\secret",
    "..\\secret",
])
def test_path_traversal_rejected(tmp_path, bad):
    archive = _write_zip(tmp_path / "pack.zip", {
        "assets/minecraft/textures/block/stone.png": _png_bytes(
            _img([(1, 2, 3, 255)])
        ),
        "secret.png": _png_bytes(_img([(9, 9, 9, 255)])),
    })
    with VanillaAssets.open(archive) as assets:
        with pytest.raises(ValueError):
            assets.texture(bad)


def test_directory_symlink_escape_rejected(tmp_path):
    outside = _save_png(tmp_path / "outside.png", _img([(9, 9, 9, 255)]))
    pack = tmp_path / "pack"
    link = pack / "assets/minecraft/textures/block"
    link.mkdir(parents=True)
    (link / "stone.png").symlink_to(outside)
    with VanillaAssets.open(pack) as assets:
        with pytest.raises(ValueError, match="escape"):
            assets.texture("block/stone")


def test_version_and_namespace_traversal_rejected(tmp_path):
    checkout = tmp_path / "assets"
    (checkout / "data" / "1.21.6" / "blocks").mkdir(parents=True)
    with pytest.raises(ValueError):
        VanillaAssets.open(checkout, version="../1.21.6")
    with pytest.raises(ValueError):
        VanillaAssets.open(checkout, version="..")
    with pytest.raises(ValueError):
        VanillaAssets.open(checkout, namespace="..")
    with pytest.raises(ValueError):
        VanillaAssets.open(checkout, namespace="a/b")


def test_zip_handles_closed_and_context_manager(tmp_path, monkeypatch):
    archive = _write_zip(tmp_path / "pack.zip", {
        "assets/minecraft/textures/block/stone.png": _png_bytes(
            _img([(10, 20, 30, 255)])
        ),
        "assets/minecraft/textures/block/broken.png": b"not a png",
    })

    opened = []
    real_zip_file = zipfile.ZipFile

    class TrackingZipFile(real_zip_file):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            opened.append(self)

    monkeypatch.setattr(vanilla.zipfile, "ZipFile", TrackingZipFile)

    assets = VanillaAssets.open(archive)
    assert opened and all(z.fp is None for z in opened)
    assert assets.texture("block/stone").getpixel((0, 0)) == (10, 20, 30, 255)
    assert all(z.fp is None for z in opened)

    with pytest.raises(FileNotFoundError):
        assets.texture("block/missing")
    assert all(z.fp is None for z in opened)

    with pytest.raises(ValueError, match="decode"):
        assets.texture("block/broken")
    assert all(z.fp is None for z in opened)

    assets.close()
    assets.close()  # idempotent
    with pytest.raises(ValueError, match="closed"):
        assets.texture("block/stone")
    assert all(z.fp is None for z in opened)

    with VanillaAssets.open(archive) as ctx_assets:
        assert ctx_assets.texture("block/stone").getpixel((0, 0)) == (
            10, 20, 30, 255
        )
        assert all(z.fp is None for z in opened)
    assert all(z.fp is None for z in opened)
    with pytest.raises(ValueError, match="closed"):
        ctx_assets.colors("block/stone")


def test_source_and_edition_errors(tmp_path):
    bad_zip = tmp_path / "bad.zip"
    bad_zip.write_bytes(b"not a zip archive")
    with pytest.raises(ValueError, match="zip"):
        VanillaAssets.open(bad_zip)

    png = _save_png(tmp_path / "reference.png", _img([(1, 2, 3, 255)]))
    with pytest.raises(ValueError, match="direct PNG"):
        VanillaAssets.open(png)

    pack = tmp_path / "pack"
    pack.mkdir()
    with pytest.raises(ValueError, match="edition"):
        VanillaAssets.open(pack, edition="legacy")
    with pytest.raises(ValueError, match="texture is required"):
        extract_texture_colors(pack)
    with pytest.raises(ValueError, match="texture is required"):
        texture_stats(pack)
    with pytest.raises(FileNotFoundError):
        extract_texture_colors(tmp_path / "missing.png")


# ---------------------------------------------------------------------------
# PrismarineJS minecraft-assets layout
# ---------------------------------------------------------------------------

def test_minecraft_assets_checkout_layout(tmp_path):
    checkout = tmp_path / "minecraft-assets"
    version_dir = checkout / "data" / "1.21.6"
    _save_png(
        version_dir / "blocks" / "stone.png",
        _img([(10, 10, 10, 255)]),
    )
    _save_png(
        version_dir / "items" / "apple.png",
        _img([(200, 20, 20, 255)]),
    )

    # Checkout root + explicit version; first segment block/item is mapped.
    with VanillaAssets.open(checkout, version="1.21.6") as assets:
        assert assets.layout == "prismarine"
        assert assets.version == "1.21.6"
        assert assets.texture("block/stone").getpixel((0, 0)) == (
            10, 10, 10, 255
        )
        assert assets.texture("blocks/stone.png").getpixel((0, 0)) == (
            10, 10, 10, 255
        )
        assert assets.texture("item/apple").getpixel((0, 0)) == (
            200, 20, 20, 255
        )
        assert assets.texture("items/apple").getpixel((0, 0)) == (
            200, 20, 20, 255
        )
        with pytest.raises(ValueError) as exc:
            assets.texture("grass_block")
        assert "block ID" in str(exc.value)
        with pytest.raises(FileNotFoundError) as exc:
            assets.texture("block/missing")
        assert "blocks/missing.png" in str(exc.value)

    # Checkout root without version deterministically picks the single version.
    with VanillaAssets.open(checkout) as assets:
        assert assets.version == "1.21.6"
        assert assets.texture("block/stone").getpixel((0, 0)) == (
            10, 10, 10, 255
        )

    # Version directory passed directly.
    with VanillaAssets.open(version_dir) as assets:
        assert assets.layout == "prismarine"
        assert assets.texture("block/stone").getpixel((0, 0)) == (
            10, 10, 10, 255
        )

    # Multiple versions require an explicit version.
    _save_png(
        checkout / "data" / "1.20.4" / "blocks" / "stone.png",
        _img([(5, 5, 5, 255)]),
    )
    with pytest.raises(ValueError, match="version"):
        VanillaAssets.open(checkout)
    with pytest.raises(FileNotFoundError, match="available versions"):
        VanillaAssets.open(checkout, version="0.0.0")


# ---------------------------------------------------------------------------
# Bedrock layout
# ---------------------------------------------------------------------------

def test_bedrock_layout_and_no_java_confusion(tmp_path):
    pack = tmp_path / "bedrock"
    _save_png(
        pack / "textures" / "blocks" / "dirt.png",
        _img([(120, 80, 40, 255)]),
    )
    _save_png(
        pack / "textures" / "items" / "stick.png",
        _img([(150, 110, 60, 255)]),
    )
    # A Java-style asset in the same directory must never be read as Bedrock.
    _save_png(
        pack / "assets" / "minecraft" / "textures" / "block" / "stone.png",
        _img([(1, 1, 1, 255)]),
    )

    with VanillaAssets.open(pack, edition="bedrock") as assets:
        assert assets.layout == "bedrock"
        assert assets.texture("blocks/dirt").getpixel((0, 0)) == (
            120, 80, 40, 255
        )
        assert assets.texture("dirt").getpixel((0, 0)) == (120, 80, 40, 255)
        assert assets.texture("textures/blocks/dirt.png").getpixel((0, 0)) == (
            120, 80, 40, 255
        )
        assert assets.texture("items/stick").getpixel((0, 0)) == (
            150, 110, 60, 255
        )
        with pytest.raises(ValueError, match="Bedrock"):
            assets.texture("block/stone")
        with pytest.raises(FileNotFoundError) as exc:
            assets.texture("assets/minecraft/textures/block/stone.png")
        assert "textures/assets/minecraft/textures/block/stone.png" in str(
            exc.value
        )
        with pytest.raises(FileNotFoundError) as exc:
            assets.texture("grass_block")
        msg = str(exc.value)
        assert "textures/blocks/grass_block.png" in msg
        assert "textures/items/grass_block.png" in msg
        assert "block ID" in msg

    # Java layout cannot silently read Bedrock paths either.
    with VanillaAssets.open(pack) as assets:
        with pytest.raises(FileNotFoundError) as exc:
            assets.texture("blocks/dirt")
        assert "assets/minecraft/textures/blocks/dirt.png" in str(exc.value)

    archive = _write_zip(tmp_path / "bedrock.zip", {
        "textures/blocks/dirt.png": _png_bytes(_img([(7, 8, 9, 255)])),
    })
    with VanillaAssets.open(archive, edition="bedrock") as assets:
        assert assets.texture("blocks/dirt").getpixel((0, 0)) == (7, 8, 9, 255)
