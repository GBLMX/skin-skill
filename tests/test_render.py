"""Tests for the preview renderers (flat, isometric, 3D, turnaround)."""

import json

import pytest
from PIL import Image

from skinlib import (
    PARTS,
    POSES,
    TURNAROUND_VIEWS,
    Skin,
    render_3d,
    render_flat,
    render_isometric,
    render_turnaround,
    save_turnaround,
    turnaround_manifest,
)
from skinlib.render import save_previews


def _painted(model="steve", size=64):
    """Fresh skin with every part's base layer painted opaque."""
    s = Skin(size=size, model=model)
    for i, part in enumerate(PARTS):
        s.paint_part(part, (20 + i * 35, 90, 160, 255))
    return s


def _visible_colors(img):
    return {color[:3] for _, color in img.getcolors(maxcolors=1_000_000)
            if color[3] > 0}


def test_render_flat_scales_canvas():
    s = _painted()
    img = render_flat(s, scale=4)
    assert isinstance(img, Image.Image)
    assert img.mode == "RGBA"
    assert img.size == (256, 256)
    big = render_flat(s, scale=8)
    assert big.size == (512, 512)  # scale enlarges the output


def test_render_flat_deterministic():
    s = _painted()
    assert render_flat(s).tobytes() == render_flat(s).tobytes()


def test_render_flat_painted_skin_has_opaque_pixels():
    s = _painted()
    assert render_flat(s, scale=2).getchannel("A").getbbox() is not None


def test_render_isometric_front_and_back():
    s = _painted()
    for view in ("front", "back"):
        img = render_isometric(s, view=view)
        assert isinstance(img, Image.Image)
        assert img.mode == "RGBA"
        assert img.size == (320, 400)


def test_render_isometric_deterministic():
    s = _painted()
    assert render_isometric(s).tobytes() == render_isometric(s).tobytes()


def test_render_3d_canvas():
    s = _painted()
    img = render_3d(s)
    assert isinstance(img, Image.Image)
    assert img.mode == "RGBA"
    assert img.size == (400, 500)


def test_render_3d_scale_keeps_canvas_size():
    # render_3d's `scale` magnifies the projected body inside a fixed canvas.
    s = _painted()
    small = render_3d(s, scale=4)
    large = render_3d(s, scale=16)
    assert small.size == large.size == (400, 500)


def test_render_3d_deterministic():
    s = _painted()
    assert render_3d(s).tobytes() == render_3d(s).tobytes()


@pytest.mark.parametrize(
    "model,size", [("steve", 64), ("alex", 64), ("steve", 128), ("alex", 128)]
)
def test_renderers_support_every_skin(model, size):
    s = _painted(model=model, size=size)
    for img in (render_flat(s), render_isometric(s), render_3d(s)):
        assert img.mode == "RGBA"
    # flat enlarges the texture sheet; canvas renderers keep their size
    assert render_flat(s).size == (size * 4, size * 4)
    assert render_isometric(s).size == (320, 400)
    assert render_3d(s).size == (400, 500)


def test_render_3d_face_visibility_follows_yaw_and_pitch():
    s = Skin(64)
    palette = {
        "front": (0, 0, 255, 255),
        "back": (255, 255, 0, 255),
        "right": (255, 0, 255, 255),
        "left": (0, 255, 255, 255),
        "top": (255, 0, 0, 255),
        "bottom": (0, 255, 0, 255),
    }
    for face, color in palette.items():
        s.paint_face("head", "base", face, color)
    names = {color[:3]: face for face, color in palette.items()}
    expected = {
        (0, 0): {"front"},
        (90, 0): {"right"},
        (180, 0): {"back"},
        (270, 0): {"left"},
        (45, 25): {"front", "right", "top"},
        (135, 25): {"back", "right", "top"},
        (225, 25): {"back", "left", "top"},
        (315, 25): {"front", "left", "top"},
        (0, 25): {"front", "top"},
        (0, -25): {"front", "bottom"},
    }
    for (yaw, pitch), want in expected.items():
        img = render_3d(s, yaw=yaw, pitch=pitch, scale=12, size=(600, 600))
        got = {names[c] for c in _visible_colors(img)}
        assert got == want, f"yaw={yaw} pitch={pitch}: got {got}, want {want}"


@pytest.mark.parametrize(
    "face,yaw,pitch",
    [
        ("front", 0, 0),
        ("right", 90, 0),
        ("back", 180, 0),
        ("left", 270, 0),
        ("top", 0, 90),
        ("bottom", 0, -90),
    ],
)
def test_render_3d_face_uv_orientation(face, yaw, pitch):
    s = Skin(64)
    for v in range(8):
        for u in range(8):
            if u < 4 and v < 4:
                color = (255, 0, 0, 255)
            elif u >= 4 and v < 4:
                color = (0, 255, 0, 255)
            elif u < 4:
                color = (0, 0, 255, 255)
            else:
                color = (255, 255, 0, 255)
            s.pixel("head", "base", face, u, v, color)

    img = render_3d(s, yaw=yaw, pitch=pitch, scale=12, size=(600, 600))
    bbox = img.getchannel("A").getbbox()
    assert bbox is not None
    x0, y0, x1, y1 = bbox
    samples = {
        (0.25, 0.25): (255, 0, 0),
        (0.75, 0.25): (0, 255, 0),
        (0.25, 0.75): (0, 0, 255),
        (0.75, 0.75): (255, 255, 0),
    }
    for (fx, fy), want in samples.items():
        px = img.getpixel((int(x0 + (x1 - x0) * fx),
                           int(y0 + (y1 - y0) * fy)))
        assert px[:3] == want


def test_render_3d_default_view_is_centered_and_unclipped():
    img = render_3d(_painted())
    bbox = img.getchannel("A").getbbox()
    assert bbox is not None
    x0, y0, x1, y1 = bbox
    w, h = img.size
    assert x0 > 0 and y0 > 0 and x1 < w and y1 < h
    assert abs((x0 + x1) / 2 - w / 2) <= 2
    assert abs((y0 + y1) / 2 - h / 2) <= 2


def test_render_3d_overlay_is_inflated_over_base():
    s = Skin(64)
    s.paint_part("head", (255, 0, 0, 255))
    s.paint_part("head", (0, 0, 255, 255), layer="overlay")
    img = render_3d(s, yaw=0, pitch=0, scale=12, size=(600, 600))
    assert _visible_colors(img) == {(0, 0, 255)}


def test_turnaround_views_and_sheet_layout():
    s = _painted()
    sheet = render_turnaround(s)
    assert sheet.mode == "RGBA"
    assert sheet.size == (680, 456)
    assert tuple(name for name, _, _ in TURNAROUND_VIEWS) == (
        "front", "right", "back", "left",
        "front_right", "back_right", "back_left", "front_left",
    )
    assert render_turnaround(s).tobytes() == sheet.tobytes()


def test_turnaround_manifest_is_complete_and_deterministic():
    s = _painted()
    manifest = turnaround_manifest(s)
    assert manifest == turnaround_manifest(s)
    assert manifest["schema"] == 1
    assert manifest["skin"]["size"] == 64
    assert manifest["skin"]["model"] == "steve"
    assert manifest["skin"]["pose"] == "natural"
    assert manifest["skin"]["layers"]["base"]["opaque_pixels"] > 0
    assert manifest["skin"]["layers"]["overlay"]["opaque_pixels"] == 0

    with_overlay = _painted()
    with_overlay.pixel("head", "overlay", "front", 0, 0, (1, 2, 3, 255))
    assert turnaround_manifest(with_overlay)["skin"]["layers"]["overlay"][
        "opaque_pixels"] == 1

    assert manifest["sheet"]["size"] == [680, 456]
    assert len(manifest["sheet"]["pixels_sha256"]) == 64
    assert manifest["render"]["columns"] == 4
    assert manifest["render"]["rows"] == 2
    assert len(manifest["views"]) == len(TURNAROUND_VIEWS)

    by_name = {}
    for view in manifest["views"]:
        by_name[view["name"]] = view
        assert view["pose"] == "natural"
        assert view["file"] is None
        assert view["size"] == [160, 200]
        assert view["opaque_pixels"] > 0
        assert len(view["bbox"]) == 4
        assert view["clipped"] is False
        assert len(view["pixels_sha256"]) == 64

    assert "head/base/front" in by_name["front"]["drawn_faces"]
    assert "head/base/back" not in by_name["front"]["drawn_faces"]
    assert "head/base/right" in by_name["right"]["drawn_faces"]
    assert "head/base/left" not in by_name["right"]["drawn_faces"]
    assert "head/base/back" in by_name["back"]["drawn_faces"]
    assert "head/base/left" in by_name["left"]["drawn_faces"]


@pytest.mark.parametrize("pose", sorted(POSES))
def test_turnaround_fits_every_pose(pose):
    manifest = turnaround_manifest(_painted(), pose=pose)
    assert manifest["skin"]["pose"] == pose
    assert all(not view["clipped"] for view in manifest["views"])


def test_save_previews_writes_turnaround_and_manifest(tmp_path):
    out = tmp_path / "previews"
    save_previews(_painted(), str(out))
    for name in ("flat.png", "iso_front.png", "iso_back.png",
                 "render_3d.png", "turnaround.png", "views.json"):
        assert (out / name).exists(), name
    manifest = json.loads((out / "views.json").read_text(encoding="utf-8"))
    assert manifest["sheet"]["file"] == "turnaround.png"
    assert len(manifest["views"]) == len(TURNAROUND_VIEWS)
    assert all(view["file"] is None for view in manifest["views"])
    with Image.open(out / "turnaround.png") as img:
        assert list(img.size) == manifest["sheet"]["size"]


def test_save_turnaround_split_writes_slices(tmp_path):
    manifest = save_turnaround(_painted(), str(tmp_path), split=True)
    assert manifest["sheet"]["file"] == "turnaround.png"
    assert (tmp_path / "turnaround.png").exists()
    assert (tmp_path / "views.json").exists()
    for view in manifest["views"]:
        rel = f"views/{view['name']}.png"
        assert view["file"] == rel
        assert (tmp_path / rel).exists()
        with Image.open(tmp_path / rel) as img:
            assert img.size == tuple(view["size"]) == (160, 200)


@pytest.mark.parametrize(
    "model,size", [("steve", 64), ("alex", 64), ("steve", 128), ("alex", 128)]
)
def test_turnaround_supports_every_skin(model, size):
    manifest = turnaround_manifest(_painted(model=model, size=size))
    assert manifest["skin"]["model"] == model
    assert manifest["skin"]["size"] == size
    assert all(not view["clipped"] for view in manifest["views"])
