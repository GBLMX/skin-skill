"""Preset character templates and composable partial skin templates."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Callable, Dict, Iterable, Optional, Tuple, Union

from PIL import ImageDraw

from . import colors
from .features import band, face, hair as _feature_hair
from .materials import apply_material
from .model import FACES, LAYERS, PARTS, Color, Face, Layer, Part
from .palette import CLOTHING, HAIR_COLORS, SKIN_TONES
from .shading import apply_shading, apply_style
from .skin import Skin


def knight() -> Skin:
    s = Skin(size=64)
    silver = (200, 200, 210, 255)
    dark = (80, 80, 90, 255)
    skin_tone = (240, 190, 150, 255)
    red = (160, 40, 40, 255)

    apply_shading(s, "head", skin_tone, "base", style="combined")
    apply_shading(s, "head", silver, "overlay", style="combined")
    apply_shading(s, "body", silver, "base", style="combined")
    apply_shading(s, "body", dark, "overlay", style="combined")
    apply_shading(s, "right_arm", silver, "base", style="cylindrical")
    apply_shading(s, "left_arm", silver, "base", style="cylindrical")
    apply_shading(s, "right_leg", dark, "base", style="cylindrical")
    apply_shading(s, "left_leg", dark, "base", style="cylindrical")
    apply_shading(s, "right_leg", red, "overlay", style="cylindrical")
    apply_shading(s, "left_leg", red, "overlay", style="cylindrical")
    return s


def villager() -> Skin:
    s = Skin(size=64)
    skin_tone = (220, 170, 130, 255)
    robe = (120, 80, 40, 255)
    robe_dark = (90, 60, 30, 255)
    hat = (140, 100, 60, 255)

    apply_shading(s, "head", skin_tone, "base", style="combined")
    apply_shading(s, "head", hat, "overlay", style="combined")
    apply_shading(s, "body", robe, "base", style="combined", noise=True)
    apply_shading(s, "body", robe_dark, "overlay", style="combined")
    apply_shading(s, "right_arm", robe, "base", style="cylindrical")
    apply_shading(s, "left_arm", robe, "base", style="cylindrical")
    apply_shading(s, "right_leg", robe_dark, "base", style="cylindrical")
    apply_shading(s, "left_leg", robe_dark, "base", style="cylindrical")
    return s


def astronaut() -> Skin:
    s = Skin(size=64)
    white = (240, 240, 245, 255)
    gray = (190, 190, 200, 255)

    apply_shading(s, "head", gray, "base", style="combined")
    apply_shading(s, "head", white, "overlay", style="combined")
    apply_shading(s, "body", white, "base", style="combined")
    apply_shading(s, "body", gray, "overlay", style="combined")
    for p in ("right_arm", "left_arm", "right_leg", "left_leg"):
        apply_shading(s, p, white, "base", style="cylindrical")
    return s


def noob() -> Skin:
    """The classic 'noob' skin: a fixed black/gray palette, minimal detail."""
    s = Skin(size=64)
    apply_shading(s, "head", SKIN_TONES["steve_classic"], "base", style="combined")
    apply_style(s, "body", CLOTHING["gray"], "minimal")
    apply_style(s, "right_arm", CLOTHING["gray"], "minimal")
    apply_style(s, "left_arm", CLOTHING["gray"], "minimal")
    apply_style(s, "right_leg", CLOTHING["black"], "minimal")
    apply_style(s, "left_leg", CLOTHING["black"], "minimal")
    apply_shading(s, "body", CLOTHING["dark_gray"], "overlay", style="combined")
    return s


def herobrine() -> Skin:
    """Herobrine: Steve's palette with glowing white eyes."""
    s = Skin(size=64)
    shirt = (0, 150, 160, 255)
    pants = (60, 40, 160, 255)
    apply_shading(s, "head", SKIN_TONES["steve_classic"], "base", style="combined")
    apply_style(s, "body", shirt, "clean")
    apply_style(s, "right_arm", shirt, "clean")
    apply_style(s, "left_arm", shirt, "clean")
    apply_style(s, "right_leg", pants, "clean")
    apply_style(s, "left_leg", pants, "clean")
    face(s, eye_color=(255, 255, 255, 255))
    return s


def medieval_knight() -> Skin:
    """Medieval knight: metal plate + red tunic + gold belt."""
    s = Skin(size=64)
    red = (160, 40, 40, 255)
    gold = (210, 170, 60, 255)
    apply_shading(s, "head", SKIN_TONES["tan"], "base", style="combined")
    apply_material(s, "head", "metal", layer="overlay")        # helmet
    apply_material(s, "body", "metal")                          # plate body
    apply_shading(s, "body", red, "overlay", style="artistic")  # tunic
    apply_material(s, "right_arm", "metal")
    apply_material(s, "left_arm", "metal")
    apply_material(s, "right_leg", "metal")
    apply_material(s, "left_leg", "metal")
    band(s, "body", 5, 6, gold, layer="overlay")                # gold belt
    return s


TEMPLATES = {
    "knight": knight,
    "villager": villager,
    "astronaut": astronaut,
    "noob": noob,
    "herobrine": herobrine,
    "medieval_knight": medieval_knight,
}


def build_template(name: str) -> Skin:
    if name not in TEMPLATES:
        raise ValueError(f"unknown template {name!r}; choices: {sorted(TEMPLATES)}")
    return TEMPLATES[name]()

# ---------------------------------------------------------------------------
# Composable partial templates (ADR-0008)
# ---------------------------------------------------------------------------
def _missing_draw(skin: Skin, **params) -> Skin:
    raise TypeError("Template.draw must be supplied")


@dataclass(frozen=True)
class Template:
    """A named partial-skin painter.

    ``draw(skin, **params)`` paints on ``skin`` in place and returns it.
    ``parts``/``layers`` describe the regions the painter writes, ``params``
    lists its supported keyword parameters, and ``description`` documents it.
    """

    name: str
    kind: str
    description: str
    parts: Tuple[Part, ...]
    layers: Tuple[Layer, ...]
    params: Tuple[str, ...] = ()
    draw: Callable[..., Skin] = _missing_draw


def _lighter(color: Color, d: int = 30) -> Color:
    return tuple(min(255, c + d) for c in color[:3]) + (color[3],)


def _darker(color: Color, d: int = 48) -> Color:
    return tuple(max(0, c - d) for c in color[:3]) + (color[3],)


def _logical_dims(skin: Skin, part: Part, layer: Layer,
                  face: Face) -> Tuple[int, int]:
    """Return a face's logical (64px-grid) width and height."""
    _, _, w, h = skin.region(part, layer, face)
    return w // skin.scale, h // skin.scale


def _fill_rect(skin: Skin, part: Part, layer: Layer, face: Face,
               u0: int, v0: int, u1: int, v1: int, color: Color) -> Skin:
    """Fill an inclusive logical-pixel rectangle on one face."""
    lw, lh = _logical_dims(skin, part, layer, face)
    for u in range(max(0, u0), min(lw - 1, u1) + 1):
        for v in range(max(0, v0), min(lh - 1, v1) + 1):
            skin.pixel(part, layer, face, u, v, color)
    return skin


def _ring_rows(skin: Skin, part: Part, layer: Layer,
               v0: int, v1: int, color: Color) -> Skin:
    """Paint inclusive logical rows across all four vertical faces."""
    for face_name in ("front", "back", "left", "right"):
        lw, lh = _logical_dims(skin, part, layer, face_name)
        for v in range(max(0, v0), min(lh - 1, v1) + 1):
            for u in range(lw):
                skin.pixel(part, layer, face_name, u, v, color)
    return skin


# -- Hair (head base + overlay) --------------------------------------------
def _hair_setup(color: Optional[Color], light: Optional[Color],
                dark: Optional[Color]) -> Tuple[Color, Color, Color]:
    main = HAIR_COLORS["brown"] if color is None else color
    lite = _lighter(main) if light is None else light
    dk = _darker(main) if dark is None else dark
    return main, lite, dk


def _draw_hair_short(skin: Skin, color: Optional[Color] = None,
                     light: Optional[Color] = None,
                     dark: Optional[Color] = None) -> Skin:
    main, lite, dk = _hair_setup(color, light, dark)
    _feature_hair(skin, main, light=lite, dark=dk)
    for u in (2, 5):
        skin.pixel("head", "base", "front", u, 0, lite)
    return skin


def _draw_hair_long(skin: Skin, color: Optional[Color] = None,
                    light: Optional[Color] = None,
                    dark: Optional[Color] = None) -> Skin:
    main, lite, dk = _hair_setup(color, light, dark)
    _feature_hair(skin, main, light=lite, dark=dk)
    for layer in ("base", "overlay"):
        _fill_rect(skin, "head", layer, "back", 0, 4, 7, 7, main)
    for side in ("left", "right"):
        _fill_rect(skin, "head", "base", side, 0, 4, 7, 6, main)
        _fill_rect(skin, "head", "overlay", side, 0, 4, 7, 5, main)
    for u in (0, 7):
        for v in range(2, 7):
            skin.pixel("head", "base", "front", u, v, main)
        for v in range(4, 7):
            skin.pixel("head", "overlay", "front", u, v, main)
    for u in (1, 4, 6):
        for v in range(4, 8):
            skin.pixel("head", "base", "back", u, v, lite)
    for u in range(8):
        skin.pixel("head", "overlay", "back", u, 7, dk)
    for u in (2, 5):
        for v in range(4, 7):
            skin.pixel("head", "overlay", "back", u, v, lite)
    for side in ("left", "right"):
        for v in range(4, 6):
            skin.pixel("head", "base", side, 3, v, lite)
            skin.pixel("head", "base", side, 6, v, dk)
            skin.pixel("head", "overlay", side, 3, v, lite)
            skin.pixel("head", "overlay", side, 6, v, dk)
    return skin


def _draw_hair_ponytail(skin: Skin, color: Optional[Color] = None,
                        light: Optional[Color] = None,
                        dark: Optional[Color] = None) -> Skin:
    main, lite, dk = _hair_setup(color, light, dark)
    _feature_hair(skin, main, light=lite, dark=dk)
    for layer in ("base", "overlay"):
        _fill_rect(skin, "head", layer, "back", 3, 4, 4, 7, main)
    _fill_rect(skin, "head", "overlay", "back", 2, 4, 5, 4, dk)
    for v in range(5, 8):
        skin.pixel("head", "base", "back", 3, v, lite)
        skin.pixel("head", "overlay", "back", 3, v, lite)
        skin.pixel("head", "overlay", "back", 4, v, dk if v == 7 else main)
    return skin


def _draw_hair_spiky(skin: Skin, color: Optional[Color] = None,
                     light: Optional[Color] = None,
                     dark: Optional[Color] = None) -> Skin:
    main, lite, dk = _hair_setup(color, light, dark)
    _feature_hair(skin, main, light=lite, dark=dk)
    for u in (2, 5):
        skin.pixel("head", "base", "front", u, 1, main)
        skin.pixel("head", "overlay", "front", u, 1, main)
    for u in (1, 2, 5, 6):
        skin.pixel("head", "overlay", "front", u, 2, main)
    for u in range(8):
        for v in range(8):
            if (u + v) % 4 == 0:
                skin.pixel("head", "overlay", "top", u, v, lite)
            elif (u + v) % 4 == 2:
                skin.pixel("head", "overlay", "top", u, v, dk)
    for side in ("left", "right"):
        for u in range(0, 8, 2):
            for v in range(4):
                skin.pixel("head", "overlay", side, u, v,
                           lite if u % 4 == 0 else dk)
    return skin


# -- Outfits (body + arms + legs, base + overlay) --------------------------
def _outfit_setup(color: Optional[Color], trim: Optional[Color],
                  default_color: Color,
                  default_trim: Color) -> Tuple[Color, Color]:
    return (default_color if color is None else color,
            default_trim if trim is None else trim)


def _draw_outfit_tunic(skin: Skin, color: Optional[Color] = None,
                       trim: Optional[Color] = None) -> Skin:
    main, trim_c = _outfit_setup(
        color, trim, CLOTHING["blue"], CLOTHING["gold"])
    pants = colors.shade(main, 0.45)
    trim_dark = colors.shade(trim_c, 0.75)
    skin.paint_part("body", main, layer="base")
    for arm in ("right_arm", "left_arm"):
        skin.paint_part(arm, main, layer="base")
    for leg in ("right_leg", "left_leg"):
        skin.paint_part(leg, pants, layer="base")
    _ring_rows(skin, "body", "overlay", 0, 0, trim_c)
    _ring_rows(skin, "body", "overlay", 8, 8, trim_c)
    _ring_rows(skin, "body", "overlay", 9, 9, trim_dark)
    for u in (3, 4):
        skin.pixel("body", "overlay", "front", u, 9, trim_c)
    _ring_rows(skin, "body", "overlay", 11, 11, trim_dark)
    for arm in ("right_arm", "left_arm"):
        _ring_rows(skin, arm, "overlay", 10, 10, trim_c)
        _ring_rows(skin, arm, "overlay", 11, 11, trim_dark)
    for leg in ("right_leg", "left_leg"):
        _ring_rows(skin, leg, "overlay", 11, 11, trim_dark)
    return skin


def _draw_outfit_robe(skin: Skin, color: Optional[Color] = None,
                      trim: Optional[Color] = None) -> Skin:
    main, trim_c = _outfit_setup(
        color, trim, CLOTHING["purple"], CLOTHING["gold"])
    trim_dark = colors.shade(trim_c, 0.75)
    skin.paint_part("body", main, layer="base")
    for arm in ("right_arm", "left_arm"):
        skin.paint_part(arm, main, layer="base")
    for leg in ("right_leg", "left_leg"):
        skin.paint_part(leg, main, layer="base")
    _ring_rows(skin, "body", "overlay", 0, 0, trim_c)
    for v in range(12):
        for u in (3, 4):
            skin.pixel("body", "overlay", "front", u, v, trim_c)
    _ring_rows(skin, "body", "overlay", 8, 9, trim_dark)
    _ring_rows(skin, "body", "overlay", 11, 11, trim_c)
    for arm in ("right_arm", "left_arm"):
        _ring_rows(skin, arm, "overlay", 9, 10, trim_c)
        _ring_rows(skin, arm, "overlay", 11, 11, trim_dark)
    for leg in ("right_leg", "left_leg"):
        _ring_rows(skin, leg, "overlay", 11, 11, trim_dark)
    return skin


def _draw_outfit_armor(skin: Skin, color: Optional[Color] = None,
                       trim: Optional[Color] = None) -> Skin:
    main, trim_c = _outfit_setup(
        color, trim, CLOTHING["silver"], CLOTHING["iron"])
    trim_dark = colors.shade(trim_c, 0.75)
    skin.paint_part("body", main, layer="base")
    for arm in ("right_arm", "left_arm"):
        skin.paint_part(arm, main, layer="base")
    for leg in ("right_leg", "left_leg"):
        skin.paint_part(leg, main, layer="base")
    for arm in ("right_arm", "left_arm"):
        skin.paint_face(arm, "overlay", "top", trim_c)
        _ring_rows(skin, arm, "overlay", 0, 1, trim_c)
        _ring_rows(skin, arm, "overlay", 2, 2, trim_dark)
        _ring_rows(skin, arm, "overlay", 10, 11, trim_dark)
    _ring_rows(skin, "body", "overlay", 0, 0, trim_c)
    _ring_rows(skin, "body", "overlay", 9, 9, trim_c)
    _ring_rows(skin, "body", "overlay", 10, 10, trim_dark)
    for u in (3, 4):
        for v in (4, 5):
            skin.pixel("body", "overlay", "front", u, v, trim_c)
    for leg in ("right_leg", "left_leg"):
        _ring_rows(skin, leg, "overlay", 5, 6, trim_c)
        _ring_rows(skin, leg, "overlay", 10, 11, trim_dark)
    return skin


def _draw_outfit_hoodie(skin: Skin, color: Optional[Color] = None,
                        trim: Optional[Color] = None) -> Skin:
    main, trim_c = _outfit_setup(
        color, trim, CLOTHING["red"], CLOTHING["white"])
    pants = colors.shade(main, 0.35)
    hood_dark = colors.shade(main, 0.72)
    skin.paint_part("body", main, layer="base")
    for arm in ("right_arm", "left_arm"):
        skin.paint_part(arm, main, layer="base")
    for leg in ("right_leg", "left_leg"):
        skin.paint_part(leg, pants, layer="base")
    _ring_rows(skin, "body", "overlay", 0, 1, trim_c)
    _fill_rect(skin, "body", "overlay", "back", 1, 0, 6, 3, hood_dark)
    for u in (2, 5):
        for v in range(1, 5):
            skin.pixel("body", "overlay", "front", u, v, trim_c)
    for u in range(1, 7):
        skin.pixel("body", "overlay", "front", u, 9, trim_c)
    for v in range(7, 10):
        skin.pixel("body", "overlay", "front", 1, v, trim_c)
        skin.pixel("body", "overlay", "front", 6, v, trim_c)
    _ring_rows(skin, "body", "overlay", 11, 11, hood_dark)
    for arm in ("right_arm", "left_arm"):
        _ring_rows(skin, arm, "overlay", 10, 11, trim_c)
    for leg in ("right_leg", "left_leg"):
        _ring_rows(skin, leg, "overlay", 11, 11, trim_c)
    return skin


# -- Accessories (overlay only) --------------------------------------------
def _draw_accessory_belt(skin: Skin, color: Optional[Color] = None,
                         accent: Optional[Color] = None) -> Skin:
    main = CLOTHING["brown"] if color is None else color
    accent_c = CLOTHING["gold"] if accent is None else accent
    dark = colors.shade(main, 0.7)
    _ring_rows(skin, "body", "overlay", 8, 8, main)
    _ring_rows(skin, "body", "overlay", 9, 9, dark)
    for u in (3, 4):
        skin.pixel("body", "overlay", "front", u, 8, accent_c)
        skin.pixel("body", "overlay", "front", u, 9, accent_c)
    return skin


def _draw_accessory_scarf(skin: Skin, color: Optional[Color] = None,
                          accent: Optional[Color] = None) -> Skin:
    main = CLOTHING["red"] if color is None else color
    accent_c = CLOTHING["white"] if accent is None else accent
    _ring_rows(skin, "body", "overlay", 0, 1, main)
    for u in (3, 4):
        skin.pixel("body", "overlay", "front", u, 1, accent_c)
    _fill_rect(skin, "body", "overlay", "front", 2, 2, 3, 4, main)
    for u in (2, 3):
        skin.pixel("body", "overlay", "front", u, 5, accent_c)
    _fill_rect(skin, "body", "overlay", "back", 3, 2, 4, 4, main)
    for u in (3, 4):
        skin.pixel("body", "overlay", "back", u, 5, accent_c)
    return skin


SKIN_TEMPLATES: Dict[str, Template] = {
    "hair_short": Template(
        name="hair_short",
        kind="hair",
        description=("Short two-layer hair on the head; keeps the face readable. "
                     "Default color HAIR_COLORS['brown']; light/dark derive "
                     "from color."),
        parts=("head",),
        layers=("base", "overlay"),
        params=("color", "light", "dark"),
        draw=_draw_hair_short,
    ),
    "hair_long": Template(
        name="hair_long",
        kind="hair",
        description=("Long two-layer hair covering the back and sides while "
                     "leaving the face clear. Default color "
                     "HAIR_COLORS['brown']; light/dark derive from color."),
        parts=("head",),
        layers=("base", "overlay"),
        params=("color", "light", "dark"),
        draw=_draw_hair_long,
    ),
    "hair_ponytail": Template(
        name="hair_ponytail",
        kind="hair",
        description=("Two-layer hair with a tied ponytail down the back of "
                     "the head. Default color HAIR_COLORS['brown']; "
                     "light/dark derive from color."),
        parts=("head",),
        layers=("base", "overlay"),
        params=("color", "light", "dark"),
        draw=_draw_hair_ponytail,
    ),
    "hair_spiky": Template(
        name="hair_spiky",
        kind="hair",
        description=("Spiky two-layer hair with jagged fringe and strand "
                     "highlights. Default color HAIR_COLORS['brown']; "
                     "light/dark derive from color."),
        parts=("head",),
        layers=("base", "overlay"),
        params=("color", "light", "dark"),
        draw=_draw_hair_spiky,
    ),
    "outfit_tunic": Template(
        name="outfit_tunic",
        kind="outfit",
        description=("Tunic outfit covering body, arms and legs with trim "
                     "collar, belt, cuffs and hems. Default color "
                     "CLOTHING['blue'], trim CLOTHING['gold']."),
        parts=("body", "right_arm", "left_arm", "right_leg", "left_leg"),
        layers=("base", "overlay"),
        params=("color", "trim"),
        draw=_draw_outfit_tunic,
    ),
    "outfit_robe": Template(
        name="outfit_robe",
        kind="outfit",
        description=("Long robe covering body, arms and legs with trim "
                     "collar, front stripe, sash and wide cuffs. Default "
                     "color CLOTHING['purple'], trim CLOTHING['gold']."),
        parts=("body", "right_arm", "left_arm", "right_leg", "left_leg"),
        layers=("base", "overlay"),
        params=("color", "trim"),
        draw=_draw_outfit_robe,
    ),
    "outfit_armor": Template(
        name="outfit_armor",
        kind="outfit",
        description=("Plate armor covering body, arms and legs with trim "
                     "pauldrons, breastplate emblem, belt and greaves. Default "
                     "color CLOTHING['silver'], trim CLOTHING['iron']."),
        parts=("body", "right_arm", "left_arm", "right_leg", "left_leg"),
        layers=("base", "overlay"),
        params=("color", "trim"),
        draw=_draw_outfit_armor,
    ),
    "outfit_hoodie": Template(
        name="outfit_hoodie",
        kind="outfit",
        description=("Hoodie outfit covering body, arms and legs with trim "
                     "hood lining, drawstrings, pocket, cuffs and hems. Default "
                     "color CLOTHING['red'], trim CLOTHING['white']."),
        parts=("body", "right_arm", "left_arm", "right_leg", "left_leg"),
        layers=("base", "overlay"),
        params=("color", "trim"),
        draw=_draw_outfit_hoodie,
    ),
    "accessory_belt": Template(
        name="accessory_belt",
        kind="accessory",
        description=("Overlay belt around the body with a front buckle. "
                     "Default color CLOTHING['brown'], accent "
                     "CLOTHING['gold']."),
        parts=("body",),
        layers=("overlay",),
        params=("color", "accent"),
        draw=_draw_accessory_belt,
    ),
    "accessory_scarf": Template(
        name="accessory_scarf",
        kind="accessory",
        description=("Overlay scarf around the neck with front/back tails. "
                     "Default color CLOTHING['red'], accent "
                     "CLOTHING['white']."),
        parts=("body",),
        layers=("overlay",),
        params=("color", "accent"),
        draw=_draw_accessory_scarf,
    ),
}


def _resolve_template(template: Union[str, Template]) -> Template:
    if isinstance(template, Template):
        return template
    if isinstance(template, str):
        if template not in SKIN_TEMPLATES:
            raise ValueError(
                f"unknown template {template!r}; "
                f"choices: {sorted(SKIN_TEMPLATES)}"
            )
        return SKIN_TEMPLATES[template]
    raise TypeError(
        f"template must be a name or Template, got {type(template).__name__}"
    )


def apply_template(skin: Skin, template: Union[str, Template], **params) -> Skin:
    """Apply a template to ``skin`` in place and return that same skin."""
    resolved = _resolve_template(template)
    resolved.draw(skin, **params)
    return skin


def _clone_skin(skin: Skin) -> Skin:
    clone = Skin(size=skin.size, model=skin.model)
    clone.img = skin.img.copy()
    clone.draw = ImageDraw.Draw(clone.img)
    return clone


def _composite_over(target: Skin, source: Skin) -> None:
    """Alpha-composite non-transparent pixels of ``source`` over ``target``."""
    width, height = source.img.size
    src = source.img.load()
    dst = target.img.load()
    for y in range(height):
        for x in range(width):
            sc = src[x, y]
            if sc[3] == 0:
                continue
            if sc[3] == 255:
                dst[x, y] = sc
            else:
                dst[x, y] = colors.blend(sc, dst[x, y])


def compose_templates(
    specs: Iterable[
        Union[str, Template, Tuple[Union[str, Template], Mapping]]
    ],
    *,
    base: Optional[Skin] = None,
    model: str = "steve",
    size: int = 64,
) -> Skin:
    """Compose templates in order on a fresh or cloned skin.

    Each spec is a template name, a :class:`Template`, or a
    ``(name_or_template, params_dict)`` tuple. Later templates overwrite only
    the pixels they draw; transparent pixels are no-ops and semi-transparent
    pixels are alpha-blended with :func:`skinlib.colors.blend`. A supplied
    ``base`` is cloned and never mutated.
    """
    result = _clone_skin(base) if base is not None else Skin(size=size, model=model)
    for spec in specs:
        if isinstance(spec, tuple):
            if len(spec) != 2:
                raise ValueError(
                    "template specs in tuple form must be "
                    "(name_or_template, params)"
                )
            template_spec, params = spec
            if not isinstance(params, Mapping):
                raise TypeError("template params must be a mapping")
            params = dict(params)
        else:
            template_spec = spec
            params = {}
        template = _resolve_template(template_spec)
        scratch = Skin(size=result.size, model=result.model)
        template.draw(scratch, **params)
        _composite_over(result, scratch)
    return result


def _normalize_selection(label: str, values: Iterable[str],
                         allowed: Tuple[str, ...]) -> Tuple[str, ...]:
    if isinstance(values, str):
        values = (values,)
    selected = tuple(dict.fromkeys(values))
    for value in selected:
        if value not in allowed:
            raise ValueError(f"unknown {label} {value!r}; choices: {allowed}")
    return selected


def template_from_skin(
    skin: Skin,
    name: str,
    *,
    kind: str = "custom",
    parts: Iterable[Part] = PARTS,
    layers: Iterable[Layer] = LAYERS,
    faces: Iterable[Face] = FACES,
    description: str = "",
) -> Template:
    """Capture selected pixels of ``skin`` as a snapshot :class:`Template`.

    Transparent pixels are not captured. Applying the template requires the
    target's ``size`` and ``model`` to match the source skin; opaque pixels
    overwrite and semi-transparent pixels alpha-blend over the target.
    """
    selected_parts = _normalize_selection("part", parts, PARTS)
    selected_layers = _normalize_selection("layer", layers, LAYERS)
    selected_faces = _normalize_selection("face", faces, FACES)
    source_size = skin.size
    source_model = skin.model
    captured = []
    for part in selected_parts:
        for layer in selected_layers:
            for face_name in selected_faces:
                x, y, w, h = skin.region(part, layer, face_name)
                for j in range(h):
                    for i in range(w):
                        pos = (x + i, y + j)
                        color = skin.img.getpixel(pos)
                        if color[3] != 0:
                            captured.append((pos, color))
    snapshot = tuple(captured)

    def draw(target: Skin, **params) -> Skin:
        if params:
            raise TypeError(
                f"snapshot template {name!r} takes no parameters; "
                f"got {sorted(params)}"
            )
        if target.size != source_size or target.model != source_model:
            raise ValueError(
                f"snapshot template {name!r} requires size={source_size} and "
                f"model={source_model!r}; got size={target.size} and "
                f"model={target.model!r}"
            )
        for (x, y), color in snapshot:
            if color[3] == 255:
                target.img.putpixel((x, y), color)
            else:
                dst = target.img.getpixel((x, y))
                target.img.putpixel((x, y), colors.blend(color, dst))
        return target

    return Template(
        name=name,
        kind=kind,
        description=description,
        parts=selected_parts,
        layers=selected_layers,
        params=(),
        draw=draw,
    )
