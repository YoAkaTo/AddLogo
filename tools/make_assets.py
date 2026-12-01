"""Generate AddLogo's icon and empty-state illustration (development helper)."""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from watermark_engine import WatermarkSettings, render_watermark  # noqa: E402

ASSETS = ROOT / "assets"
ASSETS.mkdir(parents=True, exist_ok=True)
FONT_DIR = Path(r"C:\Windows\Fonts")

STAGE = "#24271F"
PAPER = "#F7F3E8"
PAPER_HI = "#FBF8F0"
COBALT = "#2046D8"
COBALT_DARK = "#1735AC"
INK = "#1C1E19"
LINE = "#D8D0BF"


def rounded_mask(size: tuple[int, int], radius: int) -> Image.Image:
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=radius, fill=255)
    return mask


def rounded_panel(size: tuple[int, int], radius: int, fill: str, outline: str | None = None, width: int = 1) -> Image.Image:
    panel = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(panel)
    draw.rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=radius, fill=fill, outline=outline, width=width)
    return panel


def soft_shadow(size: tuple[int, int], radius: int, blur: int, alpha: int) -> Image.Image:
    shadow = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        (0, 0, size[0] - 1, size[1] - 1), radius=radius, fill=(12, 14, 10, alpha)
    )
    return shadow.filter(ImageFilter.GaussianBlur(blur))


def rotate_layer(layer: Image.Image, angle: float) -> Image.Image:
    return layer.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)


def paste_centered(base: Image.Image, layer: Image.Image, center: tuple[int, int]) -> None:
    x = round(center[0] - layer.width / 2)
    y = round(center[1] - layer.height / 2)
    base.alpha_composite(layer, (x, y))


def make_icon() -> None:
    scale = 4
    size = 256 * scale
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    margin = 18 * scale
    radius = 58 * scale
    draw.rounded_rectangle(
        (margin, margin, size - margin - 1, size - margin - 1),
        radius=radius,
        fill=COBALT,
    )
    # A tiny offset print-block gives the mark a physical, stamped feel.
    draw.rounded_rectangle(
        (38 * scale, 38 * scale, size - 58 * scale, size - 58 * scale),
        radius=45 * scale,
        outline=(255, 255, 255, 52),
        width=3 * scale,
    )
    font = ImageFont.truetype(str(FONT_DIR / "georgiab.ttf"), 154 * scale)
    bbox = draw.textbbox((0, 0), "A", font=font)
    text_width = bbox[2] - bbox[0]
    text_height = bbox[3] - bbox[1]
    x = (size - text_width) / 2 - bbox[0]
    y = (size - text_height) / 2 - bbox[1] - 12 * scale
    draw.text((x, y), "A", font=font, fill=PAPER_HI)
    dot_r = 10 * scale
    dot_x, dot_y = size - 82 * scale, size - 74 * scale
    draw.ellipse((dot_x - dot_r, dot_y - dot_r, dot_x + dot_r, dot_y + dot_r), fill=PAPER_HI)
    image = image.resize((256, 256), Image.Resampling.LANCZOS)
    image.save(ASSETS / "addlogo.png")
    image.save(
        ASSETS / "addlogo.ico",
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )


def make_photo_content(size: tuple[int, int]) -> Image.Image:
    width, height = size
    photo = Image.new("RGB", (width, height), "#D8DED2")
    pixels = photo.load()
    for y in range(height):
        t = y / max(1, height - 1)
        # A quiet, warm-over-sea landscape.
        r = int(229 - 35 * t)
        g = int(221 - 18 * t)
        b = int(202 + 11 * t)
        for x in range(width):
            u = x / max(1, width - 1)
            rr = max(0, min(255, int(r - 12 * u)))
            gg = max(0, min(255, int(g + 17 * u - 12 * t)))
            bb = max(0, min(255, int(b + 19 * u)))
            pixels[x, y] = (rr, gg, bb)

    draw = ImageDraw.Draw(photo, "RGBA")
    sun_r = int(height * 0.13)
    sun_x, sun_y = int(width * 0.72), int(height * 0.28)
    draw.ellipse(
        (sun_x - sun_r, sun_y - sun_r, sun_x + sun_r, sun_y + sun_r),
        fill=(231, 167, 67, 235),
    )
    draw.polygon(
        [
            (0, int(height * 0.68)),
            (int(width * 0.20), int(height * 0.46)),
            (int(width * 0.38), int(height * 0.64)),
            (int(width * 0.58), int(height * 0.43)),
            (int(width * 0.78), int(height * 0.60)),
            (width, int(height * 0.47)),
            (width, height),
            (0, height),
        ],
        fill=(83, 104, 88, 235),
    )
    draw.polygon(
        [
            (0, int(height * 0.78)),
            (int(width * 0.23), int(height * 0.61)),
            (int(width * 0.44), int(height * 0.77)),
            (int(width * 0.67), int(height * 0.57)),
            (int(width * 0.86), int(height * 0.72)),
            (width, int(height * 0.62)),
            (width, height),
            (0, height),
        ],
        fill=(48, 68, 55, 255),
    )
    draw.polygon(
        [
            (0, int(height * 0.87)),
            (int(width * 0.28), int(height * 0.75)),
            (int(width * 0.56), int(height * 0.88)),
            (int(width * 0.80), int(height * 0.72)),
            (width, int(height * 0.82)),
            (width, height),
            (0, height),
        ],
        fill=(28, 42, 33, 255),
    )
    # A narrow shoreline highlight.
    draw.line(
        [(0, int(height * 0.866)), (int(width * 0.28), int(height * 0.747)), (int(width * 0.56), int(height * 0.876))],
        fill=(221, 204, 164, 140),
        width=max(2, width // 280),
    )
    watermark = WatermarkSettings(
        text="AddLogo",
        font_key="Georgia",
        size_percent=8.0,
        color="#FFFFFF",
        opacity=57,
        rotation=-16,
        position="bottom-right",
        shadow=True,
        margin_percent=4.0,
    )
    photo = render_watermark(photo, watermark).convert("RGB")
    return photo


def make_empty_state() -> None:
    width, height = 1100, 650
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))

    # Back sheet, slightly off-square.
    back_size = (610, 404)
    back = Image.new("RGBA", (back_size[0] + 80, back_size[1] + 80), (0, 0, 0, 0))
    shadow = soft_shadow(back_size, 26, 30, 110)
    back.alpha_composite(shadow, (40, 52))
    back.alpha_composite(rounded_panel(back_size, 24, "#EDE6D7", "#D8CFBC", 2), (40, 32))
    back = rotate_layer(back, 7.0)
    paste_centered(canvas, back, (610, 340))

    # Front print with its paper mat.
    front_w, front_h = 648, 430
    front = Image.new("RGBA", (front_w + 100, front_h + 120), (0, 0, 0, 0))
    front.alpha_composite(soft_shadow((front_w, front_h), 22, 34, 145), (50, 64))
    front.alpha_composite(rounded_panel((front_w, front_h), 22, PAPER_HI, "#E0D7C5", 2), (50, 42))
    photo_w, photo_h = front_w - 36, front_h - 74
    photo = make_photo_content((photo_w, photo_h))
    photo_layer = Image.new("RGBA", photo.size, (0, 0, 0, 0))
    photo_layer.paste(photo, (0, 0))
    photo_layer.putalpha(rounded_mask(photo.size, 9))
    front.alpha_composite(photo_layer, (68, 52))
    # Handwritten-looking caption line under the print.
    draw = ImageDraw.Draw(front, "RGBA")
    draw.line((72, front_h + 10, 246, front_h + 10), fill=(43, 45, 38, 74), width=3)
    draw.text(
        (270, front_h - 5),
        "LOCAL  PRINT",
        font=ImageFont.truetype(str(FONT_DIR / "georgiab.ttf"), 17),
        fill=(57, 58, 49, 126),
    )
    front = rotate_layer(front, -4.2)
    paste_centered(canvas, front, (565, 318))

    # A cobalt stamp overlapping the lower-left corner.
    stamp_size = 144
    stamp = Image.new("RGBA", (stamp_size + 44, stamp_size + 44), (0, 0, 0, 0))
    stamp.alpha_composite(soft_shadow((stamp_size, stamp_size), 72, 16, 105), (22, 30))
    circle = Image.new("RGBA", (stamp_size, stamp_size), (0, 0, 0, 0))
    circle_draw = ImageDraw.Draw(circle)
    circle_draw.ellipse((0, 0, stamp_size - 1, stamp_size - 1), fill=COBALT)
    circle_draw.ellipse((10, 10, stamp_size - 11, stamp_size - 11), outline=(255, 255, 255, 80), width=3)
    letter_font = ImageFont.truetype(str(FONT_DIR / "georgiab.ttf"), 74)
    bbox = circle_draw.textbbox((0, 0), "A", font=letter_font)
    circle_draw.text(
        ((stamp_size - (bbox[2] - bbox[0])) / 2 - bbox[0], (stamp_size - (bbox[3] - bbox[1])) / 2 - bbox[1] - 2),
        "A",
        font=letter_font,
        fill=PAPER_HI,
    )
    stamp.alpha_composite(circle, (22, 22))
    paste_centered(canvas, stamp, (260, 508))

    # Tiny registration dots echo the preview canvas.
    dot_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    dot_draw = ImageDraw.Draw(dot_layer)
    for x, y in ((140, 150), (944, 176), (892, 542), (198, 88)):
        dot_draw.ellipse((x - 5, y - 5, x + 5, y + 5), fill=COBALT)
    canvas.alpha_composite(dot_layer)
    canvas.save(ASSETS / "empty_state.png")

    # Development preview on the actual stage color.
    preview = Image.new("RGB", (width, height), STAGE)
    preview.paste(canvas, mask=canvas.getchannel("A"))
    preview.save(ROOT / "tests" / "output" / "empty_state_preview.png")


if __name__ == "__main__":
    make_icon()
    (ROOT / "tests" / "output").mkdir(parents=True, exist_ok=True)
    make_empty_state()
    print("assets generated")
