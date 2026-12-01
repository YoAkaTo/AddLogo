"""Local image watermark rendering for AddLogo.

The module has no network dependencies.  It loads an image from disk, renders a
text watermark on a copy of it, and saves the result locally.
"""

from __future__ import annotations

import math
import os
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Iterable

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageMath, ImageOps


SUPPORTED_OPEN_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".gif")
SUPPORTED_SAVE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp", ".bmp")

# Display name -> (Windows font file, collection index).  The fonts are part of
# standard Windows installations, so the portable application does not need to
# ship copyrighted font files.
FONT_OPTIONS: tuple[tuple[str, str], ...] = (
    ("微软雅黑", "msyh.ttc"),
    ("微软雅黑 粗体", "msyhbd.ttc"),
    ("微软雅黑 Light", "msyhl.ttc"),
    ("黑体", "simhei.ttf"),
    ("宋体", "simsun.ttc"),
    ("楷体", "simkai.ttf"),
    ("仿宋", "simfang.ttf"),
    ("Segoe UI", "segoeui.ttf"),
    ("Segoe UI Semibold", "seguisb.ttf"),
    ("Arial", "arial.ttf"),
    ("Georgia", "georgia.ttf"),
    ("Times New Roman", "times.ttf"),
)
FONT_FILES = dict(FONT_OPTIONS)

POSITION_KEYS = (
    "top-left",
    "top-center",
    "top-right",
    "middle-left",
    "center",
    "middle-right",
    "bottom-left",
    "bottom-center",
    "bottom-right",
)
POSITION_LABELS = {
    "top-left": "左上",
    "top-center": "上方居中",
    "top-right": "右上",
    "middle-left": "左侧居中",
    "center": "正中",
    "middle-right": "右侧居中",
    "bottom-left": "左下",
    "bottom-center": "下方居中",
    "bottom-right": "右下",
}


@dataclass(frozen=True)
class WatermarkSettings:
    """All user-facing text watermark properties."""

    text: str = "© AddLogo"
    font_key: str = "微软雅黑"
    size_percent: float = 6.0
    color: str = "#FFFFFF"
    opacity: int = 86
    rotation: int = -18
    position: str = "bottom-right"
    tile: bool = False
    shadow: bool = True
    margin_percent: float = 5.0


@dataclass(frozen=True)
class ImageWatermarkSettings:
    """Appearance and placement for an RGBA PNG watermark layer."""

    size_percent: float = 24.0
    opacity: int = 100
    rotation: int = 0
    position: str = "bottom-right"
    margin_percent: float = 5.0


def _font_dir() -> Path:
    return Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"


@lru_cache(maxsize=64)
def resolve_font_path(font_key: str) -> Path:
    """Return an installed font file for *font_key*, with a safe fallback."""
    filename = FONT_FILES.get(font_key)
    candidates: list[Path] = []
    if filename:
        candidates.append(_font_dir() / filename)
    candidates.extend(
        [
            _font_dir() / "msyh.ttc",
            _font_dir() / "msyhbd.ttc",
            _font_dir() / "simhei.ttf",
            _font_dir() / "arial.ttf",
        ]
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError("未找到可用字体，请确认 Windows 字体目录完整。")


@lru_cache(maxsize=128)
def load_font(font_key: str, pixel_size: int) -> ImageFont.FreeTypeFont:
    path = resolve_font_path(font_key)
    # All current options point at the first face in their file.  Pillow can
    # still open .ttc collections by index safely.
    return ImageFont.truetype(str(path), size=max(6, int(pixel_size)), index=0)


def normalize_image(image: Image.Image) -> Image.Image:
    """Return a drawable RGB/RGBA copy, preserving useful transparency."""
    if image.mode == "P":
        image = image.convert("RGBA" if "transparency" in image.info else "RGB")
    elif image.mode in ("CMYK", "YCbCr", "LAB", "HSV"):
        image = image.convert("RGB")
    elif image.mode == "LA":
        image = image.convert("RGBA")
    elif image.mode not in ("RGB", "RGBA"):
        image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
    return image.copy()


def load_local_image(path: str | os.PathLike[str]) -> tuple[Image.Image, bytes | None]:
    """Load an image, apply EXIF orientation, and keep its ICC profile."""
    with Image.open(path) as source:
        source.load()
        icc_profile = source.info.get("icc_profile")
        oriented = ImageOps.exif_transpose(source)
        image = normalize_image(oriented)
    return image, icc_profile


def load_png_watermark(path: str | os.PathLike[str]) -> Image.Image:
    """Load a PNG watermark as RGBA and preserve its alpha channel.

    Palette PNGs with transparency are expanded to RGBA as well.  A PNG
    without an alpha channel is accepted but naturally behaves as fully
    opaque; callers that require a transparent source can inspect the alpha
    extrema of the returned image.
    """
    with Image.open(path) as source:
        if (source.format or "").upper() != "PNG":
            raise ValueError("请选择 PNG 格式的水印图片。")
        source.load()
        oriented = ImageOps.exif_transpose(source)
        image = oriented.convert("RGBA")
    return image.copy()


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    value = color.strip().lstrip("#")
    if len(value) == 3:
        value = "".join(character * 2 for character in value)
    if len(value) != 6:
        return (255, 255, 255)
    try:
        return tuple(int(value[index : index + 2], 16) for index in (0, 2, 4))  # type: ignore[return-value]
    except ValueError:
        return (255, 255, 255)


def _measure_text(text: str, font: ImageFont.FreeTypeFont) -> tuple[int, int, int, int]:
    scratch = Image.new("L", (4, 4), 0)
    draw = ImageDraw.Draw(scratch)
    return draw.textbbox((0, 0), text, font=font)


def _make_text_stamp(
    text: str,
    font_key: str,
    font_size: int,
    color: tuple[int, int, int],
    opacity: int,
    rotation: int,
    shadow: bool,
) -> Image.Image:
    font = load_font(font_key, font_size)
    left, top, right, bottom = _measure_text(text, font)
    text_width = max(1, right - left)
    text_height = max(1, bottom - top)

    shadow_offset = max(1, round(font_size * 0.045)) if shadow else 0
    blur_radius = max(1.0, font_size * 0.035) if shadow else 0.0
    padding = max(3, math.ceil(font_size * 0.2)) + shadow_offset + math.ceil(blur_radius * 2)

    stamp_width = text_width + padding * 2
    stamp_height = text_height + padding * 2
    stamp = Image.new("RGBA", (stamp_width, stamp_height), (0, 0, 0, 0))

    if shadow:
        shadow_mask = Image.new("L", (stamp_width, stamp_height), 0)
        shadow_draw = ImageDraw.Draw(shadow_mask)
        shadow_draw.text(
            (padding - left + shadow_offset, padding - top + shadow_offset),
            text,
            font=font,
            fill=255,
        )
        shadow_mask = shadow_mask.filter(ImageFilter.GaussianBlur(blur_radius))
        shadow_layer = Image.new("RGBA", stamp.size, (0, 0, 0, 0))
        shadow_layer.putalpha(shadow_mask.point(lambda value: int(value * 0.52)))
        stamp = Image.alpha_composite(stamp, shadow_layer)

    text_layer = Image.new("RGBA", stamp.size, (0, 0, 0, 0))
    text_draw = ImageDraw.Draw(text_layer)
    text_draw.text(
        (padding - left, padding - top),
        text,
        font=font,
        fill=(*color, 255),
    )
    stamp = Image.alpha_composite(stamp, text_layer)

    if rotation:
        stamp = stamp.rotate(
            float(rotation),
            resample=Image.Resampling.BICUBIC,
            expand=True,
        )

    if opacity < 100:
        alpha = stamp.getchannel("A").point(lambda value: int(value * opacity / 100.0))
        stamp.putalpha(alpha)
    return stamp


def _fit_font_size(
    text: str,
    font_key: str,
    start_size: int,
    max_width: int,
) -> int:
    """Reduce the size until the text fits the target width (within reason)."""
    size = max(6, start_size)
    while size > 6:
        left, _, right, _ = _measure_text(text, load_font(font_key, size))
        if (right - left) <= max_width:
            break
        size = max(6, int(size * 0.88))
    return size


def _stamp_position(width: int, height: int, stamp: Image.Image, position: str, margin: int) -> tuple[int, int]:
    if position not in POSITION_KEYS:
        position = "bottom-right"
    if position == "center":
        x = (width - stamp.width) // 2
        y = (height - stamp.height) // 2
        return max(0, x), max(0, y)
    vertical, horizontal = position.split("-", 1)
    if horizontal == "left":
        x = margin
    elif horizontal == "right":
        x = width - margin - stamp.width
    else:
        x = (width - stamp.width) // 2

    if vertical == "top":
        y = margin
    elif vertical == "bottom":
        y = height - margin - stamp.height
    else:
        y = (height - stamp.height) // 2

    x = max(0, min(x, max(0, width - stamp.width)))
    y = max(0, min(y, max(0, height - stamp.height)))
    return x, y


def _tile_stamps(
    canvas_width: int,
    canvas_height: int,
    stamp: Image.Image,
    min_side: int,
) -> Iterable[tuple[int, int]]:
    gap = max(8, round(min_side * 0.06))
    step_x = max(12, stamp.width + gap)
    step_y = max(12, stamp.height + gap)
    row_index = 0
    y = -stamp.height // 2
    while y < canvas_height + stamp.height:
        offset = -(step_x // 2) if row_index % 2 else 0
        x = -stamp.width + offset
        while x < canvas_width + stamp.width:
            yield x, y
            x += step_x
        y += step_y
        row_index += 1


def render_watermark(image: Image.Image, settings: WatermarkSettings) -> Image.Image:
    """Render *settings* over a copy of *image* and return an RGBA image."""
    base = normalize_image(image).convert("RGBA")
    text = (settings.text or "").strip()
    if not text:
        return base

    width, height = base.size
    min_side = max(1, min(width, height))
    start_size = max(7, round(min_side * max(0.5, settings.size_percent) / 100.0))
    margin = max(4, round(min_side * max(0.0, settings.margin_percent) / 100.0))

    max_width = int(width * (0.48 if settings.tile else 0.9)) - margin * 2
    font_size = _fit_font_size(text, settings.font_key, start_size, max(20, max_width))

    color = _hex_to_rgb(settings.color)
    stamp = _make_text_stamp(
        text=text,
        font_key=settings.font_key,
        font_size=font_size,
        color=color,
        opacity=max(0, min(100, int(settings.opacity))),
        rotation=max(-180, min(180, int(settings.rotation))),
        shadow=bool(settings.shadow),
    )

    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    if settings.tile:
        for x, y in _tile_stamps(width, height, stamp, min_side):
            overlay.alpha_composite(stamp, (x, y))
    else:
        x, y = _stamp_position(width, height, stamp, settings.position, margin)
        overlay.alpha_composite(stamp, (x, y))

    return Image.alpha_composite(base, overlay)


def _premultiply_rgba(image: Image.Image) -> Image.Image:
    """Premultiply RGB by alpha so resize/rotate do not bleed hidden colors."""
    rgba = image.convert("RGBA")
    red, green, blue, alpha = rgba.split()

    def premultiply(channel: Image.Image) -> Image.Image:
        return ImageMath.lambda_eval(
            lambda args: args["channel"] * args["alpha"] / 255.0,
            channel=channel,
            alpha=alpha,
        ).convert("L")

    return Image.merge("RGBA", (premultiply(red), premultiply(green), premultiply(blue), alpha))


def _unpremultiply_rgba(image: Image.Image) -> Image.Image:
    red, green, blue, alpha = image.convert("RGBA").split()

    def unpremultiply(channel: Image.Image) -> Image.Image:
        return ImageMath.lambda_eval(
            lambda args: args["channel"] * 255.0 / args["alpha"],
            channel=channel,
            alpha=alpha,
        ).convert("L")

    return Image.merge("RGBA", (unpremultiply(red), unpremultiply(green), unpremultiply(blue), alpha))


def _transform_rgba(image: Image.Image, size: tuple[int, int] | None, angle: int) -> Image.Image:
    """Resize and rotate an RGBA image in premultiplied space."""
    if size == image.size and not angle:
        return image.copy()

    transformed = _premultiply_rgba(image)
    if size is not None and size != image.size:
        transformed = transformed.resize((max(1, size[0]), max(1, size[1])), Image.Resampling.LANCZOS)
    if angle:
        transformed = transformed.rotate(
            float(angle),
            resample=Image.Resampling.BICUBIC,
            expand=True,
        )
    return _unpremultiply_rgba(transformed)


def _prepare_image_stamp(
    watermark: Image.Image,
    settings: ImageWatermarkSettings,
    target_width: int,
    target_height: int,
) -> Image.Image:
    rgba = watermark.convert("RGBA")
    if rgba.width < 1 or rgba.height < 1:
        raise ValueError("水印图片尺寸无效。")

    min_side = max(1, min(target_width, target_height))
    size_percent = max(1.0, min(100.0, float(settings.size_percent)))
    max_dimension = max(1, round(min_side * size_percent / 100.0))
    scale = max_dimension / max(rgba.width, rgba.height)
    target_size = (
        max(1, round(rgba.width * scale)),
        max(1, round(rgba.height * scale)),
    )
    rotation = max(-180, min(180, int(settings.rotation)))
    stamp = _transform_rgba(rgba, target_size, rotation)

    opacity = max(0, min(100, int(settings.opacity)))
    if opacity < 100:
        stamp.putalpha(stamp.getchannel("A").point(lambda value: int(value * opacity / 100.0)))
    return stamp


def _alpha_composite_clipped(
    base: Image.Image,
    stamp: Image.Image,
    x: int,
    y: int,
) -> None:
    """Composite a stamp at an offset, clipping portions outside the canvas."""
    source_left = max(0, -x)
    source_top = max(0, -y)
    destination_left = max(0, x)
    destination_top = max(0, y)
    width = min(stamp.width - source_left, base.width - destination_left)
    height = min(stamp.height - source_top, base.height - destination_top)
    if width <= 0 or height <= 0:
        return
    region = stamp.crop((source_left, source_top, source_left + width, source_top + height))
    base.alpha_composite(region, (destination_left, destination_top))


def render_image_watermark(
    image: Image.Image,
    watermark: Image.Image,
    settings: ImageWatermarkSettings = ImageWatermarkSettings(),
) -> Image.Image:
    """Overlay an RGBA PNG watermark using straight-alpha source-over mixing.

    Alpha=0 keeps the target pixel untouched, alpha=255 shows the watermark
    color, and intermediate alpha blends in the correct proportion.  The
    returned image is RGBA, matching the existing text-watermark renderer.
    """
    base = normalize_image(image).convert("RGBA")
    if watermark.width < 1 or watermark.height < 1:
        return base

    stamp = _prepare_image_stamp(watermark, settings, base.width, base.height)
    min_side = max(1, min(base.width, base.height))
    margin = max(4, round(min_side * max(0.0, settings.margin_percent) / 100.0))
    x, y = _stamp_position(base.width, base.height, stamp, settings.position, margin)
    _alpha_composite_clipped(base, stamp, x, y)
    return base


def overlay_png_watermark(
    image: Image.Image,
    watermark_path: str | os.PathLike[str],
    settings: ImageWatermarkSettings = ImageWatermarkSettings(),
) -> Image.Image:
    """Load a PNG watermark from disk and composite it onto *image*."""
    watermark = load_png_watermark(watermark_path)
    return render_image_watermark(image, watermark, settings)


def flatten_for_jpeg(image: Image.Image, background: str = "#FFFFFF") -> Image.Image:
    if image.mode == "RGB":
        return image
    rgba = image.convert("RGBA")
    canvas = Image.new("RGB", rgba.size, background)
    canvas.paste(rgba, mask=rgba.getchannel("A"))
    return canvas


def _prepare_for_format(image: Image.Image, suffix: str) -> Image.Image:
    if suffix in (".jpg", ".jpeg", ".bmp"):
        return flatten_for_jpeg(image)
    if image.mode not in ("RGB", "RGBA"):
        return image.convert("RGBA")
    return image


def save_image(
    image: Image.Image,
    output_path: str | os.PathLike[str],
    quality: int = 95,
    icc_profile: bytes | None = None,
) -> Path:
    """Save *image* atomically to *output_path* based on its extension."""
    target = Path(output_path)
    suffix = target.suffix.lower()
    if suffix not in SUPPORTED_SAVE_EXTENSIONS:
        raise ValueError("不支持的图片格式，请使用 JPG、PNG、WebP 或 BMP。")
    target.parent.mkdir(parents=True, exist_ok=True)

    prepared = _prepare_for_format(image, suffix)
    save_kwargs: dict[str, object] = {}
    if icc_profile:
        save_kwargs["icc_profile"] = icc_profile

    if suffix in (".jpg", ".jpeg"):
        save_kwargs.update(quality=max(50, min(100, quality)), optimize=True, progressive=True)
        image_format = "JPEG"
    elif suffix == ".png":
        save_kwargs.update(optimize=True, compress_level=6)
        image_format = "PNG"
    elif suffix == ".webp":
        save_kwargs.update(quality=max(50, min(100, quality)), method=6)
        image_format = "WEBP"
    else:
        image_format = "BMP"

    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            prefix=f".{target.stem}_",
            suffix=suffix,
            dir=target.parent,
            delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
        prepared.save(temporary_path, format=image_format, **save_kwargs)
        os.replace(temporary_path, target)
    finally:
        if temporary_path and temporary_path.exists():
            try:
                temporary_path.unlink()
            except OSError:
                pass
    return target


def suggested_output_path(source_path: str | os.PathLike[str]) -> Path:
    source = Path(source_path)
    suffix = source.suffix.lower()
    if suffix not in (".jpg", ".jpeg", ".png", ".webp", ".bmp"):
        suffix = ".png"
    return source.with_name(f"{source.stem}_watermarked{suffix}")


def file_size_label(byte_count: int) -> str:
    if byte_count >= 1024 * 1024:
        return f"{byte_count / (1024 * 1024):.1f} MB"
    if byte_count >= 1024:
        return f"{byte_count / 1024:.0f} KB"
    return f"{byte_count} B"
