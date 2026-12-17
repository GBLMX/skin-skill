"""Tests for template composition, layering, and snapshot templates."""

import pytest
from skinlib import HAIR_COLORS, LAYERS, PARTS, Skin
from skinlib.colors import blend
from skinlib.templates import (
    SKIN_TEMPLATES, Template, apply_template, compose_templates,
    template_from_skin,
)


def _pixel_template(name, pixels, *, parts=("body",), layers=("base",),
                    params=()):
    def draw(skin, **kwargs):
        for part, layer, face_name, u, v, color in pixels:
            skin.pixel(part, layer, face_name, u, v, color)
        return skin

    return Template(
        name=name,
        kind="custom",
        description="test template",
        parts=parts,
        layers=layers,
        params=params,
        draw=draw,
    )


def test_compose_order_later_overwrites_only_drawn_pixels():
    red = (220, 30, 30, 255)
    blue = (30, 30, 220, 255)
    green = (30, 200, 60, 255)
    first = _pixel_template("first", [
        ("body", "base", "front", 0, 0, red),
        ("body", "base", "front", 1, 1, green),
    ])
    second = _pixel_template("second", [
        ("body", "base", "front", 0, 0, blue),
    ])
    result = compose_templates([first, second])
    assert result.get_pixel("body", "base", "front", 0, 0) == blue
    assert result.get_pixel("body", "base", "front", 1, 1) == green

    reversed_result = compose_templates([second, first])
    assert reversed_result.get_pixel("body", "base", "front", 0, 0) == red
    assert reversed_result.get_pixel("body", "base", "front", 1, 1) == green

    # Ordered iterables (including generators) are accepted.
    generated = compose_templates(iter([first, second]))
    assert generated.img.tobytes() == result.img.tobytes()


def test_compose_builtin_order_and_tuple_params():
    trim = (10, 20, 30, 255)
    belt_color = (200, 10, 10, 255)
    outfit_then_belt = compose_templates([
        ("outfit_tunic", {"trim": trim}),
        ("accessory_belt", {"color": belt_color}),
    ])
    belt_then_outfit = compose_templates([
        ("accessory_belt", {"color": belt_color}),
        ("outfit_tunic", {"trim": trim}),
    ])
    # Both draw body overlay row 8: the later spec wins that pixel.
    assert outfit_then_belt.get_pixel(
        "body", "overlay", "front", 0, 8) == belt_color
    assert belt_then_outfit.get_pixel(
        "body", "overlay", "front", 0, 8) == trim

    purple = (90, 30, 140, 255)
    haired = compose_templates([("hair_short", {"color": purple})])
    assert haired.get_pixel("head", "base", "front", 3, 0) == purple


def test_compose_specs_accept_str_template_and_params_tuple():
    yellow = (230, 210, 50, 255)
    fixed = _pixel_template("fixed", [
        ("body", "base", "front", 2, 2, (1, 2, 3, 255)),
    ])

    def draw_param(skin, **params):
        skin.pixel("body", "base", "front", 0, 0, params["color"])
        return skin

    paramed = Template(
        name="paramed",
        kind="custom",
        description="parameterized test template",
        parts=("body",),
        layers=("base",),
        params=("color",),
        draw=draw_param,
    )
    result = compose_templates([
        "hair_short",
        fixed,
        (paramed, {"color": yellow}),
    ])
    assert result.get_pixel("body", "base", "front", 0, 0) == yellow
    assert result.get_pixel("body", "base", "front", 2, 2) == (1, 2, 3, 255)
    assert result.get_pixel("head", "base", "front", 0, 0) == (
        HAIR_COLORS["brown"])
    assert result.get_pixel("head", "overlay", "front", 0, 0)[3] == 255


def test_compose_does_not_mutate_base_and_returns_new_skin():
    base = Skin(size=128, model="alex")
    base.pixel("body", "base", "front", 0, 0, (1, 2, 3, 255))
    base.pixel("head", "overlay", "front", 1, 1, (9, 8, 7, 255))
    before = base.img.tobytes()
    result = compose_templates(
        [("hair_long", {"color": (70, 45, 30, 255)})],
        base=base,
    )
    assert result is not base
    assert result.size == 128
    assert result.model == "alex"
    assert base.img.tobytes() == before
    assert result.get_pixel("body", "base", "front", 0, 0) == (1, 2, 3, 255)
    assert result.get_pixel("head", "overlay", "front", 1, 1) == (9, 8, 7, 255)

    result.pixel("body", "base", "front", 2, 2, (200, 200, 200, 255))
    assert base.get_pixel("body", "base", "front", 2, 2)[3] == 0


def test_compose_new_skin_defaults():
    empty = compose_templates([])
    assert isinstance(empty, Skin)
    assert empty.size == 64
    assert empty.model == "steve"
    big = compose_templates([], size=128, model="alex")
    assert big.size == 128
    assert big.model == "alex"


def test_compose_layers_are_independent_and_transparent_is_noop():
    base = Skin()
    blue = (11, 22, 33, 255)
    green = (44, 55, 66, 255)
    base.pixel("body", "base", "front", 0, 0, blue)
    base.pixel("body", "overlay", "front", 0, 0, green)
    layered = _pixel_template(
        "layered",
        [
            ("body", "overlay", "front", 0, 1, (1, 2, 3, 255)),
            ("body", "base", "front", 1, 0, (4, 5, 6, 255)),
        ],
        layers=("base", "overlay"),
    )
    result = compose_templates([layered], base=base)
    assert result.get_pixel("body", "overlay", "front", 0, 1) == (1, 2, 3, 255)
    assert result.get_pixel("body", "base", "front", 1, 0) == (4, 5, 6, 255)
    assert result.get_pixel("body", "base", "front", 0, 1)[3] == 0
    assert result.get_pixel("body", "overlay", "front", 1, 0)[3] == 0
    assert result.get_pixel("body", "base", "front", 0, 0) == blue
    assert result.get_pixel("body", "overlay", "front", 0, 0) == green

    erase = _pixel_template(
        "erase",
        [
            ("body", "base", "front", 0, 0, (0, 0, 0, 0)),
            ("body", "overlay", "front", 0, 0, (0, 0, 0, 0)),
        ],
        layers=("base", "overlay"),
    )
    transparent_result = compose_templates([erase], base=base)
    assert transparent_result.get_pixel("body", "base", "front", 0, 0) == blue
    assert transparent_result.get_pixel(
        "body", "overlay", "front", 0, 0) == green


def test_compose_semi_transparent_uses_colors_blend():
    base_color = (10, 20, 30, 255)
    semi = (200, 100, 50, 128)
    opaque = (180, 40, 40, 255)
    semi_template = _pixel_template("semi", [
        ("body", "base", "front", 0, 0, semi),
    ])
    base = Skin()
    base.pixel("body", "base", "front", 0, 0, base_color)
    result = compose_templates([semi_template], base=base)
    assert result.get_pixel("body", "base", "front", 0, 0) == blend(
        semi, base_color)

    stacked = compose_templates([
        _pixel_template("opaque", [
            ("body", "base", "front", 0, 0, opaque),
        ]),
        semi_template,
    ])
    assert stacked.get_pixel("body", "base", "front", 0, 0) == blend(
        semi, opaque)

    alone = compose_templates([semi_template])
    assert alone.get_pixel("body", "base", "front", 0, 0) == semi


def test_template_from_skin_roundtrip_partial_and_alpha():
    source = Skin()
    source.pixel("head", "base", "front", 1, 1, (100, 50, 25, 255))
    source.pixel("head", "overlay", "front", 3, 1, (200, 100, 50, 128))
    source.pixel("body", "base", "front", 0, 0, (1, 2, 3, 255))
    snapshot = template_from_skin(
        source,
        "head_snapshot",
        kind="custom",
        parts=("head",),
        layers=("base", "overlay"),
        faces=("front",),
        description="head front snapshot",
    )
    assert snapshot.name == "head_snapshot"
    assert snapshot.kind == "custom"
    assert snapshot.description == "head front snapshot"
    assert snapshot.parts == ("head",)
    assert snapshot.layers == ("base", "overlay")
    assert snapshot.params == ()

    target = Skin()
    target.paint_face("head", "base", "front", (9, 9, 9, 255))
    target.paint_face("head", "overlay", "front", (8, 8, 8, 255))
    target.pixel("body", "base", "front", 0, 0, (77, 77, 77, 255))
    result = apply_template(target, snapshot)
    assert result is target
    assert result.get_pixel("head", "base", "front", 1, 1) == (
        100, 50, 25, 255)
    assert result.get_pixel("head", "base", "front", 2, 2) == (9, 9, 9, 255)
    assert result.get_pixel("head", "overlay", "front", 3, 1) == blend(
        (200, 100, 50, 128), (8, 8, 8, 255))
    assert result.get_pixel("body", "base", "front", 0, 0) == (
        77, 77, 77, 255)

    full = template_from_skin(source, "full")
    assert full.parts == PARTS
    assert full.layers == LAYERS
    assert full.params == ()
    roundtrip = compose_templates([full])
    src_px = source.img.load()
    out_px = roundtrip.img.load()
    for y in range(64):
        for x in range(64):
            if src_px[x, y][3] != 0:
                assert out_px[x, y] == src_px[x, y], (x, y)
            else:
                assert out_px[x, y][3] == 0, (x, y)


def test_template_from_skin_preserves_hd_alex_pixels():
    source = Skin(size=128, model="alex")
    x, y, _, _ = source.region("head", "base", "front")
    source.img.putpixel((x + 1, y + 1), (12, 34, 56, 255))
    snapshot = template_from_skin(
        source, "hd_alex", parts=("head",), layers=("base",),
        faces=("front",),
    )
    result = compose_templates([snapshot], size=128, model="alex")
    assert result.size == 128
    assert result.model == "alex"
    assert result.img.getpixel((x + 1, y + 1)) == (12, 34, 56, 255)
    assert result.img.getpixel((x, y))[3] == 0


def test_template_from_skin_requires_matching_size_and_model():
    source = Skin(size=64, model="steve")
    source.pixel("head", "base", "front", 0, 0, (1, 2, 3, 255))
    snapshot = template_from_skin(
        source, "snap", parts=("head",), layers=("base",),
        faces=("front",),
    )
    with pytest.raises(ValueError):
        apply_template(Skin(size=128, model="steve"), snapshot)
    with pytest.raises(ValueError):
        apply_template(Skin(size=64, model="alex"), snapshot)
    with pytest.raises(ValueError):
        compose_templates([snapshot], size=128, model="steve")
    with pytest.raises(ValueError):
        compose_templates([snapshot], model="alex")
    with pytest.raises(ValueError):
        compose_templates([snapshot], base=Skin(size=128, model="steve"))
    with pytest.raises(ValueError):
        compose_templates([snapshot], base=Skin(size=64, model="alex"))

    ok = compose_templates([snapshot], size=64, model="steve")
    assert ok.get_pixel("head", "base", "front", 0, 0) == (1, 2, 3, 255)


def test_compose_invalid_template_name_lists_choices():
    with pytest.raises(ValueError) as excinfo:
        compose_templates(["not_a_template"])
    message = str(excinfo.value)
    assert "not_a_template" in message
    for name in SKIN_TEMPLATES:
        assert name in message
    with pytest.raises(ValueError):
        compose_templates([("not_a_template", {})])


def test_all_builtin_templates_compose_together():
    result = compose_templates(list(SKIN_TEMPLATES), size=128, model="alex")
    assert result.size == 128
    assert result.model == "alex"
    assert result.layer_image("base").getextrema()[3][1] > 0
    assert result.layer_image("overlay").getextrema()[3][1] > 0
