"""Vanilla Minecraft texture loading and color extraction (ADR-0010).

A texture input is a *texture resource name or relative path*, not a block ID:
``"block/stone"``, ``"block/grass_block_top"``, or an explicit path such as
``"assets/minecraft/textures/block/stone.png"``. Block IDs like
``"grass_block"`` are rejected with a hint; resolving a block to its model
textures/faces is out of scope (see ADR-0010).

Nothing is downloaded or bundled: callers supply their own local client jar,
resource pack, extracted resource pack, or PrismarineJS minecraft-assets
checkout. Errors:

- missing texture -> ``FileNotFoundError`` listing every candidate path tried;
- invalid name / bare Java block ID / path traversal / corrupt archive /
  ambiguous version -> ``ValueError``.
"""

from __future__ import annotations

import io
import os
import re
import zipfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, List, Optional, Sequence, Tuple, Union

from PIL import Image, UnidentifiedImageError

from . import colors as _colors
from .model import Color
from .sampling import image_color_counts

__all__ = [
    "TextureStats",
    "VanillaAssets",
    "extract_texture_colors",
    "texture_stats",
]

_SORT_MODES = ("frequency", "luminance")
_EDITIONS = ("java", "bedrock")
_NAMESPACE_RE = re.compile(r"[A-Za-z0-9_.-]+")
_DRIVE_RE = re.compile(r"^[A-Za-z]:(?:[\\/]|$)")

_BLOCK_ID_HINT = (
    "Block IDs are not resolved automatically to texture faces "
    "(multi-face/block-model resolution is out of scope); pass a texture "
    'resource name such as "block/stone" or "block/grass_block_top" '
    '(Bedrock: "blocks/dirt"), or an explicit path like '
    '"assets/minecraft/textures/block/stone.png".'
)

# First path components allowed after a single leading "/" so resource names
# like "/block/stone" normalize while absolute filesystem paths such as
# "/etc/passwd" are rejected.
_LEADING_SLASH_ROOTS = frozenset({
    "assets", "textures", "block", "blocks", "item", "items",
    "entity", "entities", "gui", "painting", "paintings",
    "particle", "particles", "environment", "font", "colormap",
    "misc", "map", "maps", "mob_effect", "effect", "effects",
    "models", "model", "trims", "trim", "armor", "equipment",
    "title", "titles", "hud", "icon", "icons", "sprite", "sprites",
    "custom", "ui", "text", "lang",
})

Source = Union[str, os.PathLike, Image.Image]


@dataclass(frozen=True)
class TextureStats:
    """Measurements for one texture image.

    ``colors`` and ``weights`` are parallel tuples. Weights are fractions of
    all qualifying pixels (``alpha >= alpha_min``), so with a complete palette
    (``n is None``) they sum to 1. ``opaque_pixels`` is the number of pixels
    passing ``alpha_min``. ``average`` is the count-weighted RGB average of
    qualifying pixels, with alpha 255, or ``None`` when none qualify.
    """

    colors: Tuple[Color, ...]
    weights: Tuple[float, ...]
    average: Optional[Color]
    opaque_pixels: int
    size: Tuple[int, int]


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------

def _prepare_texture(texture: Any) -> str:
    if isinstance(texture, os.PathLike):
        texture = os.fspath(texture)
    if not isinstance(texture, str):
        raise TypeError(
            f"texture must be a resource name string, got {type(texture).__name__}"
        )
    raw = texture.strip()
    if not raw:
        raise ValueError("texture resource name must not be empty")
    if "\x00" in raw:
        raise ValueError("texture resource name contains a NUL byte")
    return raw


def _validate_edition(edition: Any) -> str:
    if not isinstance(edition, str) or edition.lower() not in _EDITIONS:
        raise ValueError(
            f"unsupported edition {edition!r}; expected one of: "
            + ", ".join(repr(e) for e in _EDITIONS)
        )
    return edition.lower()


def _validate_namespace(namespace: Any) -> str:
    if (
        not isinstance(namespace, str)
        or namespace in (".", "..")
        or not _NAMESPACE_RE.fullmatch(namespace)
    ):
        raise ValueError(
            f"invalid resource namespace {namespace!r}; use letters, digits, "
            "'.', '_' or '-'"
        )
    return namespace


def _validate_version(version: Any) -> str:
    if isinstance(version, os.PathLike):
        version = os.fspath(version)
    if not isinstance(version, str):
        raise TypeError(f"version must be a string, got {type(version).__name__}")
    if (
        not version
        or version in (".", "..")
        or "/" in version
        or "\\" in version
        or ":" in version
        or "\x00" in version
    ):
        raise ValueError(f"invalid minecraft-assets version {version!r}")
    return version


def _block_id_error(texture: str) -> ValueError:
    return ValueError(
        f"{texture!r} looks like a block ID, not a texture resource name. "
        + _BLOCK_ID_HINT
    )


def _split_resource_location(
    raw: str,
    default_namespace: str,
) -> Tuple[str, str]:
    """Split ``[namespace:]path`` into ``(namespace, path)``."""
    if _DRIVE_RE.match(raw):
        raise ValueError(
            f"absolute or drive-qualified texture path is not allowed: {raw!r}"
        )
    if ":" in raw:
        prefix, rest = raw.split(":", 1)
        if (
            prefix in (".", "..")
            or not _NAMESPACE_RE.fullmatch(prefix)
        ):
            raise ValueError(f"invalid namespace in texture resource name: {raw!r}")
        if not rest:
            raise ValueError(f"texture resource name is missing a path: {raw!r}")
        return prefix, rest
    return default_namespace, raw


def _sanitize_rel_path(raw: str) -> Tuple[str, Tuple[str, ...]]:
    text = raw.replace("\\", "/")
    if "\x00" in text:
        raise ValueError(f"texture path contains a NUL byte: {raw!r}")
    if _DRIVE_RE.match(text):
        raise ValueError(
            f"absolute or drive-qualified texture path is not allowed: {raw!r}"
        )
    if text.startswith("//"):
        raise ValueError(f"absolute or UNC texture path is not allowed: {raw!r}")
    if text.startswith("/"):
        stripped = text.lstrip("/")
        first = stripped.split("/", 1)[0]
        if first not in _LEADING_SLASH_ROOTS:
            raise ValueError(f"absolute texture path is not allowed: {raw!r}")
        text = stripped
    parts: List[str] = []
    for part in text.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            raise ValueError(f"path traversal is not allowed in texture path: {raw!r}")
        if ":" in part:
            raise ValueError(f"invalid character ':' in texture path: {raw!r}")
        parts.append(part)
    if not parts:
        raise ValueError(f"texture path is empty: {raw!r}")
    return "/".join(parts), tuple(parts)


def _png_name(rel: str) -> str:
    return rel if rel.lower().endswith(".png") else rel + ".png"


# ---------------------------------------------------------------------------
# Layout candidate builders
# ---------------------------------------------------------------------------

def _java_candidates(texture: str, namespace: str) -> List[str]:
    raw = _prepare_texture(texture)
    effective_ns, rest = _split_resource_location(raw, namespace)
    rel, parts = _sanitize_rel_path(rest)
    # An explicit assets/... path is used as-is (relative to the pack root).
    if parts[0] == "assets":
        return [_png_name(rel)]
    # Optional "textures/" prefix before the category/name path.
    if parts[0] == "textures":
        parts = parts[1:]
        if not parts:
            raise ValueError(
                f"texture resource name {texture!r} has no path after 'textures/'"
            )
    # A bare name has no texture category and is treated as a block ID.
    if len(parts) == 1 and not parts[0].lower().endswith(".png"):
        raise _block_id_error(raw)
    candidate = f"assets/{effective_ns}/textures/{_png_name('/'.join(parts))}"
    return [candidate]


def _prismarine_candidates(texture: str, namespace: str) -> List[str]:
    raw = _prepare_texture(texture)
    _ns, rest = _split_resource_location(raw, namespace)
    _, parts = _sanitize_rel_path(rest)
    if len(parts) == 1:
        raise _block_id_error(raw)
    first = parts[0]
    if first == "block":
        mapped = ("blocks",) + parts[1:]
    elif first == "item":
        mapped = ("items",) + parts[1:]
    elif first in ("blocks", "items"):
        mapped = parts
    else:
        raise ValueError(
            f"unsupported minecraft-assets texture name {raw!r}; use "
            '"block/<name>", "item/<name>", "blocks/<name>", or '
            '"items/<name>"'
        )
    return [_png_name("/".join(mapped))]


def _bedrock_candidates(texture: str, namespace: str) -> List[str]:
    raw = _prepare_texture(texture)
    _ns, rest = _split_resource_location(raw, namespace)
    rel, parts = _sanitize_rel_path(rest)
    if parts[0] in ("block", "item"):
        raise ValueError(
            f"invalid Bedrock texture path {raw!r}: Bedrock uses 'blocks/' and "
            "'items/' (or an explicit 'textures/...' path), not Java 'block/' "
            "or 'item/' paths"
        )
    if parts[0] == "textures":
        return [_png_name(rel)]
    if parts[0] in ("blocks", "items"):
        return [_png_name(f"textures/{rel}")]
    if len(parts) == 1:
        name = _png_name(parts[0])
        # Without a category prefix try block textures before item textures.
        return [f"textures/blocks/{name}", f"textures/items/{name}"]
    return [_png_name(f"textures/{rel}")]


# ---------------------------------------------------------------------------
# Image measurement
# ---------------------------------------------------------------------------

def _clamp_byte(value: float) -> int:
    return max(0, min(255, round(value)))


def _luminance(rgb: Tuple[int, int, int]) -> float:
    """Oklab L when ``colors.rgb_to_oklab`` is available, else RGB luminance."""
    converter = getattr(_colors, "rgb_to_oklab", None)
    if converter is not None:
        lab = None
        for args in ((rgb,), ((*rgb, 255),), tuple(rgb)):
            try:
                lab = converter(*args)
                break
            except (TypeError, ValueError, IndexError, AssertionError):
                continue
        if lab is not None:
            if isinstance(lab, (tuple, list)):
                if lab:
                    return float(lab[0])
            else:
                try:
                    return float(lab)
                except (TypeError, ValueError):
                    pass
    r, g, b = rgb
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _ordered_counts(
    counts: Counter,
    sort: str,
) -> List[Tuple[Tuple[int, int, int], int]]:
    items = list(counts.most_common())
    if sort == "frequency":
        return items
    # Stable sort: dark -> light by perceptual luminance.
    return sorted(items, key=lambda item: _luminance(item[0]))


def _stats_from_image(
    img: Image.Image,
    *,
    quantize: bool = False,
    alpha_min: int = 128,
    sort: str = "frequency",
    n: Optional[int] = None,
) -> TextureStats:
    if sort not in _SORT_MODES:
        raise ValueError(
            f"sort must be one of {', '.join(repr(s) for s in _SORT_MODES)}, "
            f"got {sort!r}"
        )
    if n is not None and n < 0:
        raise ValueError(f"n must be >= 0, got {n}")

    rgba = img if img.mode == "RGBA" else img.convert("RGBA")
    size = (rgba.width, rgba.height)
    counts = image_color_counts(rgba, alpha_min=alpha_min)
    total = sum(counts.values())

    if total:
        avg_r = sum(rgb[0] * count for rgb, count in counts.items()) / total
        avg_g = sum(rgb[1] * count for rgb, count in counts.items()) / total
        avg_b = sum(rgb[2] * count for rgb, count in counts.items()) / total
        average: Optional[Color] = (
            _clamp_byte(avg_r), _clamp_byte(avg_g), _clamp_byte(avg_b), 255,
        )
    else:
        average = None

    if quantize:
        working: Counter = Counter()
        for (r, g, b), count in counts.items():
            working[(r // 16 * 16, g // 16 * 16, b // 16 * 16)] += count
    else:
        working = counts

    ordered = _ordered_counts(working, sort)
    if n is not None:
        ordered = ordered[:n]
    colors = tuple((*rgb, 255) for rgb, _ in ordered)
    weights = (
        tuple(count / total for _, count in ordered) if total else ()
    )
    return TextureStats(
        colors=colors,
        weights=weights,
        average=average,
        opaque_pixels=total,
        size=size,
    )


def _decode_rgba_bytes(data: bytes, label: str) -> Image.Image:
    try:
        with Image.open(io.BytesIO(data)) as img:
            rgba = img.convert("RGBA")
            return rgba.copy()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValueError(f"cannot decode texture {label!r}: {exc}") from exc


# ---------------------------------------------------------------------------
# Asset reader
# ---------------------------------------------------------------------------

def _resolve_prismarine_version(
    checkout_root: Path,
    version: Optional[str],
) -> Tuple[Path, str]:
    data_dir = checkout_root / "data"
    available = (
        sorted(p.name for p in data_dir.iterdir() if p.is_dir())
        if data_dir.is_dir() else []
    )
    if version is not None:
        version_dir = data_dir / version
        if not version_dir.is_dir():
            msg = (
                f"minecraft-assets version {version!r} not found under "
                f"{data_dir}"
            )
            if available:
                msg += f"; available versions: {', '.join(available)}"
            raise FileNotFoundError(msg)
        return version_dir.resolve(), version
    if len(available) == 1:
        return (data_dir / available[0]).resolve(), available[0]
    if not available:
        raise FileNotFoundError(
            f"no version directories found under minecraft-assets data "
            f"directory {data_dir}"
        )
    raise ValueError(
        f"multiple minecraft-assets versions found under {data_dir}; pass "
        f"version=... (available: {', '.join(available)})"
    )


class VanillaAssets:
    """Read textures from a local Java/Bedrock pack or minecraft-assets checkout.

    ``source`` may be a Java client jar/resource-pack zip, an extracted
    resource-pack root directory, a PrismarineJS minecraft-assets checkout root
    (optionally with ``version``) or a version directory directly, or a Bedrock
    resource-pack zip/directory when ``edition="bedrock"``.
    """

    def __init__(
        self,
        source: Union[str, os.PathLike],
        *,
        edition: str = "java",
        version: Optional[str] = None,
        namespace: str = "minecraft",
    ) -> None:
        if isinstance(source, Image.Image):
            raise ValueError(
                "in-memory images are supported by extract_texture_colors() / "
                "texture_stats() with texture=None; pass a file or directory "
                "path to VanillaAssets"
            )
        if not isinstance(source, (str, os.PathLike)):
            raise TypeError(
                f"source must be a path-like object, got {type(source).__name__}"
            )

        self.edition = _validate_edition(edition)
        self.namespace = _validate_namespace(namespace)
        self.version = _validate_version(version) if version is not None else None
        self._closed = False
        self._source_path = Path(source)
        if not self._source_path.exists():
            raise FileNotFoundError(
                f"asset source not found: {self._source_path}"
            )

        if self._source_path.is_dir():
            self._kind = "dir"
            self._source_path = self._source_path.resolve()
            self._root = self._source_path
            self._init_directory_layout()
        elif self._source_path.is_file():
            if self._source_path.suffix.lower() == ".png":
                raise ValueError(
                    f"{self._source_path} is a direct PNG image, not an asset "
                    "archive; use extract_texture_colors(path) with texture=None"
                )
            is_zip = (
                self._source_path.suffix.lower() in (".zip", ".jar")
                or zipfile.is_zipfile(self._source_path)
            )
            if not is_zip:
                raise ValueError(
                    f"unsupported asset source {self._source_path}: expected a "
                    ".zip/.jar archive or resource-pack directory (use "
                    "extract_texture_colors(png_path) for a direct PNG)"
                )
            self._kind = "zip"
            self._source_path = self._source_path.resolve()
            self._root = None
            self.layout = "bedrock" if self.edition == "bedrock" else "java"
            self._validate_zip()
        else:
            raise ValueError(f"unsupported asset source: {self._source_path}")

    @classmethod
    def open(
        cls,
        source: Union[str, os.PathLike],
        *,
        edition: str = "java",
        version: Optional[str] = None,
        namespace: str = "minecraft",
    ) -> "VanillaAssets":
        """Open an asset source (same arguments as the constructor)."""
        return cls(
            source, edition=edition, version=version, namespace=namespace
        )

    def _init_directory_layout(self) -> None:
        root = self._root
        assert root is not None
        if self.edition == "bedrock":
            self.layout = "bedrock"
            return

        data_dir = root / "data"
        if data_dir.is_dir() and (
            self.version is not None or not (root / "assets").is_dir()
        ):
            version_dir, chosen = _resolve_prismarine_version(
                root, self.version
            )
            self.layout = "prismarine"
            self._root = version_dir
            self.version = chosen
            return
        if (root / "blocks").is_dir() or (root / "items").is_dir():
            # A version directory passed directly (data/<version>).
            self.layout = "prismarine"
            return
        # Extracted Java resource-pack root (also covers a directory missing
        # its assets/ folder, so lookups fail with candidate paths).
        self.layout = "java"

    def _validate_zip(self) -> None:
        try:
            with zipfile.ZipFile(self._source_path) as zf:
                zf.namelist()
        except (zipfile.BadZipFile, OSError) as exc:
            raise ValueError(
                f"not a valid zip/jar archive {self._source_path}: {exc}"
            ) from exc

    def __enter__(self) -> "VanillaAssets":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        self.close()
        return False

    def close(self) -> None:
        """Close the reader (idempotent). Zip files are closed after each read."""
        self._closed = True

    def _ensure_open(self) -> None:
        if self._closed:
            raise ValueError("VanillaAssets is closed")

    def _candidates_for(self, texture: str) -> List[str]:
        if self.layout == "java":
            return _java_candidates(texture, self.namespace)
        if self.layout == "prismarine":
            return _prismarine_candidates(texture, self.namespace)
        if self.layout == "bedrock":
            return _bedrock_candidates(texture, self.namespace)
        raise AssertionError(f"unexpected layout {self.layout!r}")

    def _missing_error(
        self,
        texture: str,
        candidates: Sequence[str],
    ) -> FileNotFoundError:
        tried = ", ".join(repr(c) for c in candidates)
        location = (
            self._source_path if self._kind == "zip" else self._root
        )
        msg = (
            f"texture {texture!r} not found in {location} "
            f"(tried: {tried})"
        )
        raw = texture if isinstance(texture, str) else str(texture)
        raw = raw.strip()
        bare = (
            "/" not in raw
            and "\\" not in raw
            and ":" not in raw
            and not raw.lower().endswith(".png")
        )
        if bare:
            msg += f". {raw!r} may be a block ID. " + _BLOCK_ID_HINT
        return FileNotFoundError(msg)

    def _read_texture_bytes(self, texture: str) -> Tuple[bytes, str]:
        self._ensure_open()
        candidates = self._candidates_for(texture)
        if self._kind == "zip":
            try:
                with zipfile.ZipFile(self._source_path) as zf:
                    for candidate in candidates:
                        try:
                            data = zf.read(candidate)
                        except KeyError:
                            continue
                        return data, candidate
            except (zipfile.BadZipFile, OSError, RuntimeError) as exc:
                raise ValueError(
                    f"cannot read texture {texture!r} from archive "
                    f"{self._source_path}: {exc}"
                ) from exc
            raise self._missing_error(texture, candidates)

        root = self._root
        assert root is not None
        for candidate in candidates:
            candidate_path = root.joinpath(*candidate.split("/"))
            try:
                resolved = candidate_path.resolve(strict=False)
            except OSError as exc:
                raise ValueError(
                    f"invalid texture path {candidate!r}: {exc}"
                ) from exc
            if not resolved.is_relative_to(root):
                raise ValueError(
                    f"texture path {candidate!r} escapes asset root {root}"
                )
            if resolved.is_file():
                try:
                    return resolved.read_bytes(), candidate
                except OSError as exc:
                    raise OSError(
                        f"cannot read texture {candidate!r} from {root}: {exc}"
                    ) from exc
        raise self._missing_error(texture, candidates)

    def texture(self, texture: str) -> Image.Image:
        """Return the named texture as an independent RGBA PIL image copy."""
        data, candidate = self._read_texture_bytes(texture)
        return _decode_rgba_bytes(data, candidate)

    def stats(
        self,
        texture: str,
        n: Optional[int] = None,
        *,
        quantize: bool = False,
        alpha_min: int = 128,
        sort: str = "frequency",
    ) -> TextureStats:
        """Measure all (or the top ``n``) colors of one texture."""
        img = self.texture(texture)
        return _stats_from_image(
            img, quantize=quantize, alpha_min=alpha_min, sort=sort, n=n
        )

    def colors(
        self,
        texture: str,
        n: int = 8,
        *,
        quantize: bool = False,
        alpha_min: int = 128,
        sort: str = "frequency",
        weights: bool = False,
    ) -> Union[List[Color], List[Tuple[Color, float]]]:
        """Return up to ``n`` measured colors, optionally paired with weights."""
        st = self.stats(
            texture, n, quantize=quantize, alpha_min=alpha_min, sort=sort
        )
        if weights:
            return list(zip(st.colors, st.weights))
        return list(st.colors)


# ---------------------------------------------------------------------------
# One-shot convenience API
# ---------------------------------------------------------------------------

def _direct_png_path(source: Any) -> Optional[Path]:
    if isinstance(source, Image.Image):
        return None
    if not isinstance(source, (str, os.PathLike)):
        return None
    path = Path(source)
    if path.suffix.lower() == ".png" and not path.is_dir():
        return path
    return None


def _direct_image(source: Any, texture: Optional[str]) -> Optional[Image.Image]:
    if isinstance(source, Image.Image):
        if texture is not None:
            raise ValueError(
                "texture must be None when source is a PIL.Image; in-memory "
                "images are measured directly"
            )
        return source
    path = _direct_png_path(source)
    if path is None:
        return None
    if texture is not None:
        raise ValueError(
            f"source {path} is a direct PNG image; texture must be None for "
            "direct PNG paths (use VanillaAssets for jar/zip/resource-pack "
            "sources)"
        )
    try:
        with Image.open(path) as img:
            return img.convert("RGBA").copy()
    except FileNotFoundError:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValueError(f"cannot decode image {path}: {exc}") from exc


def _texture_required_error() -> ValueError:
    return ValueError(
        "texture is required for archive/directory sources; pass a texture "
        'resource name such as "block/stone" or "block/grass_block_top" '
        "(only direct PNG/PIL sources may omit texture)"
    )


def _stats_for_source(
    source: Source,
    texture: Optional[str],
    *,
    quantize: bool,
    alpha_min: int,
    sort: str,
    n: Optional[int],
    edition: str,
    version: Optional[str],
    namespace: str,
) -> TextureStats:
    direct = _direct_image(source, texture)
    if direct is not None:
        return _stats_from_image(
            direct, quantize=quantize, alpha_min=alpha_min, sort=sort, n=n
        )
    if isinstance(source, Image.Image):
        raise AssertionError("PIL.Image sources are handled by _direct_image")
    with VanillaAssets.open(
        source,
        edition=edition,
        version=version,
        namespace=namespace,
    ) as assets:
        if texture is None:
            raise _texture_required_error()
        return assets.stats(
            texture, n, quantize=quantize, alpha_min=alpha_min, sort=sort
        )


def extract_texture_colors(
    source: Source,
    texture: Optional[str] = None,
    n: int = 8,
    *,
    quantize: bool = False,
    alpha_min: int = 128,
    sort: str = "frequency",
    weights: bool = False,
    edition: str = "java",
    version: Optional[str] = None,
    namespace: str = "minecraft",
) -> Union[List[Color], List[Tuple[Color, float]]]:
    """Extract measured colors from a texture image or local asset source.

    ``source`` may be a direct PNG path, a ``PIL.Image``, or a local asset
    source understood by :class:`VanillaAssets`. ``texture`` must be None for
    direct PNG/PIL sources and a texture resource name for asset sources.
    Returns ``list[Color]`` or, with ``weights=True``,
    ``list[(Color, float)]``.
    """
    st = _stats_for_source(
        source,
        texture,
        quantize=quantize,
        alpha_min=alpha_min,
        sort=sort,
        n=n,
        edition=edition,
        version=version,
        namespace=namespace,
    )
    if weights:
        return list(zip(st.colors, st.weights))
    return list(st.colors)


def texture_stats(
    source: Source,
    texture: Optional[str] = None,
    n: Optional[int] = None,
    *,
    quantize: bool = False,
    alpha_min: int = 128,
    sort: str = "frequency",
    edition: str = "java",
    version: Optional[str] = None,
    namespace: str = "minecraft",
) -> TextureStats:
    """Return :class:`TextureStats` for a texture image or asset source."""
    return _stats_for_source(
        source,
        texture,
        quantize=quantize,
        alpha_min=alpha_min,
        sort=sort,
        n=n,
        edition=edition,
        version=version,
        namespace=namespace,
    )
