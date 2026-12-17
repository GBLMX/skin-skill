"""Rendering: flat, isometric, and orthographic 3D previews.

Uses a proper orthographic projection of the actual body-part cubes, so the
previews reflect the real 3D structure (head/body/arms/legs) rather than a
flat approximation.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Tuple, Union

from PIL import Image, ImageDraw

from .model import FACES
from .poses import PartPose, get_pose
from .skin import Skin

# ---------------------------------------------------------------------------
# Body-part dimensions in voxel units (Steve proportions).
# (width_x, height_y, depth_z)
# ---------------------------------------------------------------------------
PART_DIMS: Dict[str, Tuple[int, int, int]] = {
    "head": (8, 8, 8),
    "body": (8, 12, 4),
    "right_arm": (4, 12, 4),
    "left_arm": (4, 12, 4),
    "right_leg": (4, 12, 4),
    "left_leg": (4, 12, 4),
}


def _part_dims(model: str) -> Dict[str, Tuple[int, int, int]]:
    """Return body-part dimensions for the model (Alex arms are 3px slim)."""
    dims = dict(PART_DIMS)
    if model == "alex":
        dims["right_arm"] = (3, 12, 4)
        dims["left_arm"] = (3, 12, 4)
    return dims


# Part positions (center, in voxel units) relative to body center at (0,0,0).
PART_ORIGIN: Dict[str, Tuple[int, int, int]] = {
    "head": (0, 28, 0),
    "body": (0, 18, 0),
    "right_arm": (-6, 18, 0),
    "left_arm": (6, 18, 0),
    "right_leg": (-2, 6, 0),
    "left_leg": (2, 6, 0),
}


# ---------------------------------------------------------------------------
# 3D coordinate contract
# ---------------------------------------------------------------------------
# +X is the player's left, +Y is up, +Z is the front. The default camera sits
# on +Z looking at the origin, so yaw=0/pitch=0 shows the front face and
# yaw=90 shows the right side. Face corners are (top-left, top-right,
# bottom-left, bottom-right) in texture space; all quads use outward normals.
_FACE_NORMALS: Dict[str, Tuple[int, int, int]] = {
    "front": (0, 0, 1),
    "back": (0, 0, -1),
    "left": (1, 0, 0),
    "right": (-1, 0, 0),
    "top": (0, 1, 0),
    "bottom": (0, -1, 0),
}


def _face_corners(face: str, w: float, h: float, d: float):
    """Return (tl, tr, bl, br) local corners for one outward-facing face."""
    hx, hy, hz = w / 2.0, h / 2.0, d / 2.0
    if face == "front":
        return ((-hx, hy, hz), (hx, hy, hz),
                (-hx, -hy, hz), (hx, -hy, hz))
    if face == "back":
        return ((hx, hy, -hz), (-hx, hy, -hz),
                (hx, -hy, -hz), (-hx, -hy, -hz))
    if face == "left":
        return ((hx, hy, hz), (hx, hy, -hz),
                (hx, -hy, hz), (hx, -hy, -hz))
    if face == "right":
        return ((-hx, hy, -hz), (-hx, hy, hz),
                (-hx, -hy, -hz), (-hx, -hy, hz))
    if face == "top":
        return ((-hx, hy, -hz), (hx, hy, -hz),
                (-hx, hy, hz), (hx, hy, hz))
    if face == "bottom":
        return ((-hx, -hy, hz), (hx, -hy, hz),
                (-hx, -hy, -hz), (hx, -hy, -hz))
    raise ValueError(f"unknown face {face!r}")


def _has_visible_pixels(tex: Image.Image) -> bool:
    return tex.getchannel("A").getbbox() is not None


# ---------------------------------------------------------------------------
# View framing: fixed orthographic turnaround angles (for agent inspection)
# ---------------------------------------------------------------------------
# Each entry is (name, yaw, pitch) in degrees. Side views use a slight positive
# pitch so the top face reads; the four 3/4 views use a steeper pitch. The
# names describe the visible pair at that yaw under the coordinate contract.
TURNAROUND_VIEWS: Tuple[Tuple[str, float, float], ...] = (
    ("front", 0.0, 10.0),
    ("right", 90.0, 10.0),
    ("back", 180.0, 10.0),
    ("left", 270.0, 10.0),
    ("front_right", 45.0, 25.0),
    ("back_right", 135.0, 25.0),
    ("back_left", 225.0, 25.0),
    ("front_left", 315.0, 25.0),
)

TURNAROUND_TILE_SIZE: Tuple[int, int] = (160, 200)
TURNAROUND_SCALE = 5
TURNAROUND_COLUMNS = 4
TURNAROUND_BG = (24, 24, 28, 255)
_TURNAROUND_CAPTION = 16
_TURNAROUND_PAD = 8


def _composite_face(skin: Skin, part, face):
    base = skin.face_image(part, "base", face)
    over = skin.face_image(part, "overlay", face)
    return Image.alpha_composite(base, over)


def render_flat(skin: Skin, scale: int = 4) -> Image.Image:
    """Raw texture sheet upscaled (nearest-neighbor)."""
    return skin.img.resize((skin.size * scale, skin.size * scale), Image.NEAREST)


def render_isometric(skin: Skin, view: str = "front",
                     scale: int = 4, size: Tuple[int, int] = (320, 400)) -> Image.Image:
    """Front or back body layout using the actual face textures."""
    face = "front" if view == "front" else "back"
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    cx, cy = size[0] // 2, size[1] // 2
    s = scale * 2

    layout = [
        ("head", (0, -30)),
        ("body", (0, -2)),
        ("right_arm", (-13, -2)),
        ("left_arm", (13, -2)),
        ("right_leg", (-5, 26)),
        ("left_leg", (5, 26)),
    ]
    dims = _part_dims(skin.model)
    for part, (dx, dy) in layout:
        tex = _composite_face(skin, part, face)
        w, h = dims[part][0], dims[part][1]
        tex = tex.resize((w * s, h * s), Image.NEAREST)
        px = cx + int(dx * scale) - tex.width // 2
        py = cy + int(dy * scale) - tex.height // 2
        img.paste(tex, (px, py), tex)
    return img


def _render_3d_scene(skin: Skin, yaw: float, pitch: float, scale: int,
                     size: Tuple[int, int], pose: str):
    """Render one orthographic view and return ``(image, drawn_faces)``.

    ``drawn_faces`` lists the ``part/layer/face`` quads that passed culling and
    had non-transparent texture pixels, sorted for a deterministic manifest.
    """
    part_pose = get_pose(pose)

    cy, sy = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    cx, sx = math.cos(math.radians(pitch)), math.sin(math.radians(pitch))

    def view_rot(x, y, z):
        # yaw around Y, then pitch around X
        x1 = x * cy + z * sy
        z1 = -x * sy + z * cy
        y1 = y * cx - z1 * sx
        z2 = y * sx + z1 * cx
        return x1, y1, z2

    order = ["right_leg", "left_leg", "right_arm", "left_arm", "body", "head"]
    dims = _part_dims(skin.model)
    quads = []  # (depth, texture, [(tl, tr, bl, br) view points])
    drawn: List[str] = []
    min_x = min_y = float("inf")
    max_x = max_y = float("-inf")

    for part in order:
        w, h, d = dims[part]
        ox, oy, oz = PART_ORIGIN[part]
        pp = part_pose.get(part, PartPose())

        rx, ry, rz = math.radians(pp.rx), math.radians(pp.ry), math.radians(pp.rz)

        def part_vec(dx, dy, dz):
            # local part rotations, no translation (used for points and normals)
            x, y, z = dx, dy, dz
            if pp.rx:
                y, z = y * math.cos(rx) - z * math.sin(rx), y * math.sin(rx) + z * math.cos(rx)
            if pp.ry:
                x, z = x * math.cos(ry) + z * math.sin(ry), -x * math.sin(ry) + z * math.cos(ry)
            if pp.rz:
                x, y = x * math.cos(rz) - y * math.sin(rz), x * math.sin(rz) + y * math.cos(rz)
            return x, y, z

        def part_point(dx, dy, dz):
            x, y, z = part_vec(dx, dy, dz)
            return ox + x + pp.dx, oy + y + pp.dy, oz + z + pp.dz

        # Java hat layer: overlay floats outside base (head +0.5, other parts
        # +0.25 voxel). Render both layers' geometry so the framing is stable.
        inflate = 0.5 if part == "head" else 0.25
        for layer, f in (("base", 0.0), ("overlay", inflate)):
            ww, hh, dd = w + 2 * f, h + 2 * f, d + 2 * f
            for dx in (-ww / 2, ww / 2):
                for dy in (-hh / 2, hh / 2):
                    for dz in (-dd / 2, dd / 2):
                        vx, vy, _ = view_rot(*part_point(dx, dy, dz))
                        if vx < min_x:
                            min_x = vx
                        if vx > max_x:
                            max_x = vx
                        if vy < min_y:
                            min_y = vy
                        if vy > max_y:
                            max_y = vy

            for face in FACES:
                tex = skin.face_image(part, layer, face)
                if not _has_visible_pixels(tex):
                    continue
                corners = _face_corners(face, ww, hh, dd)
                view_pts = [view_rot(*part_point(*c)) for c in corners]

                nx, ny, nz = _FACE_NORMALS[face]
                nx, ny, nz = part_vec(nx, ny, nz)
                _, _, nz = view_rot(nx, ny, nz)
                if nz <= 1e-9:
                    continue  # backface: camera is at +Z looking toward -Z

                depth = sum(p[2] for p in view_pts) / 4.0
                quads.append((depth, tex, view_pts))
                drawn.append(f"{part}/{layer}/{face}")

    img = Image.new("RGBA", size, (0, 0, 0, 0))
    if min_x == float("inf"):
        return img, []

    center_x = (min_x + max_x) / 2.0
    center_y = (min_y + max_y) / 2.0

    def project(p):
        return (size[0] / 2.0 + (p[0] - center_x) * scale,
                size[1] / 2.0 - (p[1] - center_y) * scale,
                p[2])

    # Painter's algorithm: draw farthest faces first (camera at +Z).
    quads.sort(key=lambda q: q[0])
    for _, tex, view_pts in quads:
        pts = [project(p) for p in view_pts]
        _paste_affine(img, tex, pts[0], pts[1], pts[2], pts[3])

    return img, sorted(drawn)


def render_3d(skin: Skin, yaw: float = 45.0, pitch: float = 25.0,
              scale: int = 8, size: Tuple[int, int] = (400, 500),
              pose: str = "natural") -> Image.Image:
    """Orthographic 3D render of all body-part cubes.

    yaw/pitch in degrees, pose in ('natural','walking','sitting','crouching',
    'jumping','aiming'). Coordinates: +X is the player's left, +Y up, +Z
    front; yaw=0/pitch=0 shows the front face, positive pitch looks from
    above. The projected model is centered in ``size`` and overlay geometry is
    inflated per the Java second-layer rule.
    """
    img, _ = _render_3d_scene(skin, yaw, pitch, scale, size, pose)
    return img


def _paste_affine(img: Image.Image, tex: Image.Image,
                  p_tl, p_tr, p_bl, p_br):
    """Affine-map a rectangular texture onto a projected parallelogram.

    p_tl, p_tr, p_bl, p_br are (x, y, z) screen points for the texture's
    top-left, top-right, bottom-left and bottom-right corners. Orthographic
    projection keeps a face planar, so a single affine transform maps the
    texture exactly (no bounding-box distortion).
    """
    x0, y0 = p_tl[0], p_tl[1]
    x1, y1 = p_tr[0], p_tr[1]
    x2, y2 = p_bl[0], p_bl[1]
    x3, y3 = p_br[0], p_br[1]
    w, h = tex.size

    denom = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
    if abs(denom) < 1e-9:
        return

    # Inverse affine (screen -> texture): u = a*x + b*y + c, v = d*x + e*y + f
    a = w * (y2 - y0) / denom
    b = -w * (x2 - x0) / denom
    c = -a * x0 - b * y0
    d = -h * (y1 - y0) / denom
    e = h * (x1 - x0) / denom
    f = -d * x0 - e * y0

    minx = math.floor(min(x0, x1, x2, x3))
    maxx = math.ceil(max(x0, x1, x2, x3))
    miny = math.floor(min(y0, y1, y2, y3))
    maxy = math.ceil(max(y0, y1, y2, y3))
    out_w, out_h = maxx - minx, maxy - miny
    if out_w <= 0 or out_h <= 0:
        return

    A, B, C = a, b, a * minx + b * miny + c
    D, E, F = d, e, d * minx + e * miny + f
    mapped = tex.transform((out_w, out_h), Image.AFFINE,
                           (A, B, C, D, E, F), Image.NEAREST)
    img.paste(mapped, (minx, miny), mapped)


# ---------------------------------------------------------------------------
# Turnaround sheet + manifest
# ---------------------------------------------------------------------------
def _image_stats(img: Image.Image) -> Dict[str, Any]:
    alpha = img.getchannel("A")
    opaque = sum(alpha.histogram()[1:])
    bbox = alpha.getbbox()
    w, h = img.size
    clipped = bool(bbox and (bbox[0] <= 0 or bbox[1] <= 0
                             or bbox[2] >= w or bbox[3] >= h))
    return {
        "opaque_pixels": opaque,
        "bbox": [int(v) for v in bbox] if bbox else None,
        "clipped": clipped,
        "pixels_sha256": hashlib.sha256(img.tobytes()).hexdigest(),
    }


def _layer_pixels(skin: Skin) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for layer in ("base", "overlay"):
        alpha = skin.layer_image(layer).getchannel("A")
        counts[layer] = sum(alpha.histogram()[1:])
    return counts


def _compose_turnaround(views, tile_size: Tuple[int, int],
                        columns: int) -> Image.Image:
    if columns < 1:
        raise ValueError("columns must be >= 1")
    if not views:
        raise ValueError("a turnaround needs at least one view")
    tw, th = tile_size
    if tw < 1 or th < 1:
        raise ValueError("tile_size must be positive")
    cols = min(columns, len(views))
    rows = (len(views) + cols - 1) // cols
    pad = _TURNAROUND_PAD
    cap = _TURNAROUND_CAPTION
    sheet = Image.new(
        "RGBA", (pad + cols * (tw + pad), pad + rows * (th + cap + pad)),
        TURNAROUND_BG)
    draw = ImageDraw.Draw(sheet)
    for i, (name, yaw, pitch, img) in enumerate(views):
        x = pad + (i % cols) * (tw + pad)
        y = pad + (i // cols) * (th + cap + pad)
        tile = Image.new("RGBA", (tw, th), TURNAROUND_BG)
        tile = Image.alpha_composite(tile, img)
        sheet.paste(tile, (x, y))
        draw.text((x + 2, y + th + 3),
                  f"{name}  yaw={yaw:g} pitch={pitch:g}",
                  fill=(210, 210, 220, 255))
    return sheet


def _turnaround_bundle(skin: Skin, scale: int, tile_size: Tuple[int, int],
                       columns: int, pose: str):
    view_images = []
    views = []
    for name, yaw, pitch in TURNAROUND_VIEWS:
        img, drawn = _render_3d_scene(skin, yaw, pitch, scale, tile_size, pose)
        stats = _image_stats(img)
        view_images.append((name, yaw, pitch, img))
        views.append({
            "name": name,
            "yaw": yaw,
            "pitch": pitch,
            "pose": pose,
            "file": None,
            "size": [img.width, img.height],
            "opaque_pixels": stats["opaque_pixels"],
            "bbox": stats["bbox"],
            "clipped": stats["clipped"],
            "pixels_sha256": stats["pixels_sha256"],
            "drawn_faces": drawn,
        })

    sheet = _compose_turnaround(view_images, tile_size, columns)
    cols = min(columns, len(TURNAROUND_VIEWS))
    rows = (len(TURNAROUND_VIEWS) + cols - 1) // cols
    manifest = {
        "schema": 1,
        "skin": {
            "size": skin.size,
            "model": skin.model,
            "pose": pose,
            "layers": {layer: {"opaque_pixels": count}
                       for layer, count in _layer_pixels(skin).items()},
        },
        "render": {
            "scale": scale,
            "tile_size": [tile_size[0], tile_size[1]],
            "columns": cols,
            "rows": rows,
        },
        "sheet": {
            "file": None,
            "size": [sheet.width, sheet.height],
            "pixels_sha256": hashlib.sha256(sheet.tobytes()).hexdigest(),
        },
        "views": views,
    }
    return sheet, manifest, view_images


def render_turnaround(skin: Skin, *, scale: int = TURNAROUND_SCALE,
                      tile_size: Tuple[int, int] = TURNAROUND_TILE_SIZE,
                      columns: int = TURNAROUND_COLUMNS,
                      pose: str = "natural") -> Image.Image:
    """Render the fixed-angle turnaround contact sheet (turnaround.png)."""
    return _turnaround_bundle(skin, scale, tile_size, columns, pose)[0]


def turnaround_manifest(skin: Skin, *, scale: int = TURNAROUND_SCALE,
                        tile_size: Tuple[int, int] = TURNAROUND_TILE_SIZE,
                        columns: int = TURNAROUND_COLUMNS,
                        pose: str = "natural") -> Dict[str, Any]:
    """Return the JSON-serializable manifest describing the turnaround."""
    return _turnaround_bundle(skin, scale, tile_size, columns, pose)[1]


def save_turnaround(skin: Skin, outdir: Union[str, Path],
                    *, scale: int = TURNAROUND_SCALE,
                    tile_size: Tuple[int, int] = TURNAROUND_TILE_SIZE,
                    columns: int = TURNAROUND_COLUMNS,
                    pose: str = "natural",
                    split: bool = False) -> Dict[str, Any]:
    """Write ``turnaround.png`` + ``views.json`` into ``outdir``.

    With ``split=True``, also write each view to ``views/<name>.png`` and
    record its relative path in the manifest. Returns the manifest.
    """
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    sheet, manifest, view_images = _turnaround_bundle(
        skin, scale, tile_size, columns, pose)
    sheet.save(out / "turnaround.png")
    manifest["sheet"]["file"] = "turnaround.png"
    if split:
        vdir = out / "views"
        vdir.mkdir(parents=True, exist_ok=True)
        for name, _, _, img in view_images:
            rel = f"views/{name}.png"
            img.save(out / rel)
            for view in manifest["views"]:
                if view["name"] == name:
                    view["file"] = rel
                    break
    (out / "views.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def save_previews(skin: Skin, outdir: Union[str, Path], scale: int = 4):
    """Generate flat, isometric front/back, 3D, and turnaround previews."""
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    render_flat(skin, scale).save(out / "flat.png")
    render_isometric(skin, "front", scale).save(out / "iso_front.png")
    render_isometric(skin, "back", scale).save(out / "iso_back.png")
    render_3d(skin, scale=6).save(out / "render_3d.png")
    save_turnaround(skin, out)
    return out
