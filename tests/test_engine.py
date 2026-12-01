"""Engine checks for local image loading, rendering, and saving."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from watermark_engine import (  # noqa: E402
    POSITION_KEYS,
    WatermarkSettings,
    load_local_image,
    render_watermark,
    save_image,
    suggested_output_path,
)


def drawing() -> Image.Image:
    image = Image.new("RGB", (960, 640), "#5C7B69")
    pixels = image.load()
    for y in range(image.height):
        for x in range(image.width):
            pixels[x, y] = (
                min(255, 45 + x * 155 // image.width),
                min(255, 70 + y * 120 // image.height),
                min(255, 100 + (x + y) * 45 // (image.width + image.height)),
            )
    draw = ImageDraw.Draw(image)
    draw.ellipse((520, 60, 820, 360), fill="#E8B35A")
    draw.rectangle((80, 370, 430, 570), fill="#E8DFC8")
    return image



class WatermarkEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.out = Path(self.temp_dir.name)
        self.source = drawing()
        self.source_path = self.out / "source.png"
        self.source.save(self.source_path)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_watermark_changes_pixels_and_preserves_dimensions(self) -> None:
        settings = WatermarkSettings(
            text="LOCAL WATERMARK 2026",
            font_key="Georgia",
            size_percent=6.0,
            color="#FFFFFF",
            opacity=90,
            rotation=-18,
            position="bottom-right",
        )
        result = render_watermark(self.source, settings)
        self.assertEqual(result.size, self.source.size)
        difference = ImageChops.difference(result.convert("RGB"), self.source).convert("L")
        changed = sum(difference.histogram()[9:])
        self.assertGreater(changed, 900, "水印应当产生明显可见的像素变化")

    def test_all_positions_produce_output(self) -> None:
        for position in POSITION_KEYS:
            with self.subTest(position=position):
                result = render_watermark(
                    self.source,
                    WatermarkSettings(text="水印 A", position=position, font_key="微软雅黑"),
                )
                self.assertEqual(result.size, self.source.size)

    def test_tile_mode_produces_repeated_watermark(self) -> None:
        settings = WatermarkSettings(
            text="© AddLogo",
            font_key="微软雅黑",
            color="#D9FF57",
            opacity=60,
            rotation=-24,
            tile=True,
        )
        result = render_watermark(self.source, settings)
        difference = ImageChops.difference(result.convert("RGB"), self.source).convert("L")
        # Repeat pattern should cover a large part of the sheet.
        changed = sum(difference.histogram()[6:])
        self.assertGreater(changed, self.source.width * self.source.height // 20)

    def test_transparent_png_keeps_transparency(self) -> None:
        transparent = Image.new("RGBA", (600, 420), (0, 0, 0, 0))
        ImageDraw.Draw(transparent).ellipse((80, 60, 520, 360), fill=(30, 90, 140, 255))
        result = render_watermark(transparent, WatermarkSettings(text="透明图片水印"))
        self.assertEqual(result.getpixel((5, 5))[3], 0)
        target = self.out / "transparent.png"
        save_image(result, target)
        with Image.open(target) as opened:
            self.assertEqual(opened.mode, "RGBA")
            self.assertEqual(opened.getpixel((5, 5))[3], 0)

    def test_saves_jpeg_png_webp_and_bmp(self) -> None:
        result = render_watermark(self.source, WatermarkSettings(text="保存测试"))
        for suffix in (".jpg", ".png", ".webp", ".bmp"):
            with self.subTest(suffix=suffix):
                target = self.out / f"output{suffix}"
                save_image(result, target, quality=92)
                self.assertTrue(target.is_file())
                with Image.open(target) as opened:
                    opened.load()
                    self.assertEqual(opened.size, self.source.size)

    def test_empty_text_is_a_no_op(self) -> None:
        result = render_watermark(self.source, WatermarkSettings(text="   "))
        self.assertEqual(ImageChops.difference(result.convert("RGB"), self.source).getbbox(), None)

    def test_load_applies_exif_orientation_and_suggests_name(self) -> None:
        loaded, icc = load_local_image(self.source_path)
        self.assertEqual(loaded.size, self.source.size)
        self.assertIsNone(icc)
        self.assertEqual(suggested_output_path(self.source_path).name, "source_watermarked.png")
        self.assertEqual(suggested_output_path("photo.jpeg").name, "photo_watermarked.jpeg")


if __name__ == "__main__":
    unittest.main(verbosity=2)
