"""Tests for style profiles, preset templates, and composable templates."""

from dataclasses import FrozenInstanceError

import pytest

from skinlib import (
    Skin, build_template, TEMPLATES, apply_style, STYLE_PROFILES, CLOTHING,
    FACES, HAIR_COLORS, LAYERS, PARTS, face,
)
from skinlib.templates import (
    SKIN_TEMPLATES, Template, apply_template,
)


HAIR_TEMPLATES = {
    "hair_short", "hair_long", "hair_ponytail", "hair_spiky",
}
OUTFIT_TEMPLATES = {
    "outfit_tunic", "outfit_robe", "outfit_armor", "outfit_hoodie",
}
ACCESSORY_TEMPLATES = {"accessory_belt", "accessory_scarf"}


def _has_layer_pixels(skin, layer):
    return skin.layer_image(layer).getextrema()[3][1] > 0


def _colors_in(skin, layer=None, parts=PARTS):
    found = set()
    layers = (layer,) if layer is not None else LAYERS
    for part in parts:
        for lay in layers:
            for face_name in FACES:
                x, y, w, h = skin.region(part, lay, face_name)
                lw, lh = w // skin.scale, h // skin.scale
                for u in range(lw):
                    for v in range(lh):
                        color = skin.get_pixel(part, lay, face_name, u, v)
                        if color[3] != 0:
                            found.add(color)
    return found


def _allowed_positions(skin, template):
    allowed = set()
    for part in template.parts:
        for layer in template.layers:
            for face_name in FACES:
                x, y, w, h = skin.region(part, layer, face_name)
                for xx in range(x, x + w):
                    for yy in range(y, y + h):
                        allowed.add((xx, yy))
    return allowed


def _nonzero_positions(skin):
    px = skin.img.load()
    return {
        (x, y)
        for y in range(skin.img.height)
        for x in range(skin.img.width)
        if px[x, y][3] != 0
    }


def test_templates_registry():
    assert {"knight", "villager", "astronaut",
            "noob", "herobrine", "medieval_knight"} <= set(TEMPLATES)


def test_all_templates_build():
    for name in TEMPLATES:
        assert isinstance(build_template(name), Skin)


def test_style_profiles_registry():
    assert {"minimal", "clean", "metal", "mottled", "leathery"} <= set(STYLE_PROFILES)


def test_apply_style_all_profiles():
    for profile in STYLE_PROFILES:
        s = Skin()
        apply_style(s, "body", (100, 100, 100, 255), profile)
        x, y, w, h = s.region("body", "base", "front")
        assert s.img.getpixel((x, y))[3] > 0


def test_apply_style_minimal_is_flat():
    s = Skin()
    apply_style(s, "body", (100, 100, 100, 255), "minimal")
    x, y, w, h = s.region("body", "base", "front")
    for i in range(w):
        for j in range(h):
            assert s.img.getpixel((x + i, y + j)) == (100, 100, 100, 255)


def test_apply_style_mottled_differs_from_minimal():
    base = (100, 100, 100, 255)
    s1 = Skin(); apply_style(s1, "body", base, "minimal")
    s2 = Skin(); apply_style(s2, "body", base, "mottled")
    assert s1.img.tobytes() != s2.img.tobytes()


def test_apply_style_unknown():
    with pytest.raises(ValueError):
        apply_style(Skin(), "body", (1, 2, 3, 255), "nope")


def test_noob_gray_body():
    s = build_template("noob")
    assert s.get_pixel("body", "base", "front", 0, 0) == CLOTHING["gray"]


def test_herobrine_white_eyes():
    s = build_template("herobrine")
    assert s.get_pixel("head", "base", "front", 1, 4) == (255, 255, 255, 255)


def test_skin_templates_registry_metadata():
    expected = HAIR_TEMPLATES | OUTFIT_TEMPLATES | ACCESSORY_TEMPLATES
    assert expected <= set(SKIN_TEMPLATES)
    for name, template in SKIN_TEMPLATES.items():
        assert isinstance(template, Template)
        assert template.name == name
        assert template.description
        assert template.params
        assert template.parts and set(template.parts) <= set(PARTS)
        assert template.layers and set(template.layers) <= set(LAYERS)
        if name in HAIR_TEMPLATES:
            assert template.kind == "hair"
            assert template.parts == ("head",)
            assert set(template.layers) == {"base", "overlay"}
            assert set(template.params) == {"color", "light", "dark"}
        elif name in OUTFIT_TEMPLATES:
            assert template.kind == "outfit"
            assert set(template.parts) == set(PARTS) - {"head"}
            assert set(template.layers) == {"base", "overlay"}
            assert set(template.params) == {"color", "trim"}
        elif name in ACCESSORY_TEMPLATES:
            assert template.kind == "accessory"
            assert template.parts == ("body",)
            assert template.layers == ("overlay",)
            assert set(template.params) == {"color", "accent"}


def test_template_is_frozen():
    with pytest.raises(FrozenInstanceError):
        SKIN_TEMPLATES["hair_short"].name = "renamed"


def test_builtin_templates_build_on_sizes_and_models():
    for name, template in SKIN_TEMPLATES.items():
        for size in (64, 128):
            for model in ("steve", "alex"):
                skin = Skin(size=size, model=model)
                result = apply_template(skin, template)
                assert result is skin
                used = _nonzero_positions(skin)
                assert used, (name, size, model)
                assert used <= _allowed_positions(skin, template), (
                    name, size, model,
                )
                if template.kind in ("hair", "outfit"):
                    assert _has_layer_pixels(skin, "base"), (name, size, model)
                    assert _has_layer_pixels(skin, "overlay"), (name, size, model)
                else:
                    assert not _has_layer_pixels(skin, "base"), (name, size, model)
                    assert _has_layer_pixels(skin, "overlay"), (name, size, model)


def test_hair_templates_keep_face_readable_and_use_params():
    main = (123, 45, 67, 255)
    light = (250, 240, 230, 255)
    dark = (12, 11, 10, 255)
    skin_tone = (220, 180, 150, 255)
    for name in sorted(HAIR_TEMPLATES):
        skin = Skin()
        skin.paint_part("head", skin_tone)
        face(skin)
        before = {
            (u, v): skin.get_pixel("head", "base", "front", u, v)
            for u in range(1, 7)
            for v in range(3, 8)
        }
        apply_template(skin, name, color=main, light=light, dark=dark)
        for (u, v), color in before.items():
            assert skin.get_pixel("head", "base", "front", u, v) == color, (
                name, u, v,
            )
        head_colors = _colors_in(skin, parts=("head",))
        assert {main, light, dark} <= head_colors, name
        assert _has_layer_pixels(skin, "base")
        assert _has_layer_pixels(skin, "overlay")


def test_hair_templates_default_color_is_palette_hair():
    for name in sorted(HAIR_TEMPLATES):
        skin = Skin()
        apply_template(skin, name)
        assert HAIR_COLORS["brown"] in _colors_in(skin, parts=("head",)), name


def test_outfits_cover_body_arms_legs_and_use_params():
    main = (12, 34, 56, 255)
    trim = (220, 210, 200, 255)
    for name in sorted(OUTFIT_TEMPLATES):
        skin = Skin()
        apply_template(skin, name, color=main, trim=trim)
        for part in ("body", "right_arm", "left_arm", "right_leg", "left_leg"):
            assert _colors_in(skin, layer="base", parts=(part,)), (name, part)
            assert _colors_in(skin, layer="overlay", parts=(part,)), (name, part)
        assert main in _colors_in(skin, layer="base"), name
        assert trim in _colors_in(skin, layer="overlay"), name


def test_outfit_uses_alex_logical_arm_width():
    skin = Skin(model="alex")
    trim = (1, 2, 3, 255)
    template = SKIN_TEMPLATES["outfit_armor"]
    apply_template(skin, "outfit_armor",
                   color=(90, 90, 100, 255), trim=trim)
    x, y, w, h = skin.region("right_arm", "base", "front")
    assert w // skin.scale == 3
    for u in range(3):
        assert skin.get_pixel("right_arm", "overlay", "front", u, 0) == trim
    assert _nonzero_positions(skin) <= _allowed_positions(skin, template)


def test_accessories_are_overlay_only_and_use_params():
    main = (11, 22, 33, 255)
    accent = (200, 100, 50, 255)
    for name in sorted(ACCESSORY_TEMPLATES):
        skin = Skin()
        apply_template(skin, name, color=main, accent=accent)
        assert not _has_layer_pixels(skin, "base"), name
        overlay_colors = _colors_in(skin, layer="overlay")
        assert main in overlay_colors, name
        assert accent in overlay_colors, name
        assert _nonzero_positions(skin) <= _allowed_positions(
            skin, SKIN_TEMPLATES[name])


def test_invalid_template_name_lists_choices():
    with pytest.raises(ValueError) as excinfo:
        apply_template(Skin(), "not_a_template")
    message = str(excinfo.value)
    assert "not_a_template" in message
    for name in SKIN_TEMPLATES:
        assert name in message
