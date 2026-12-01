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
    ImageWatermarkSettings,
    WatermarkSettings,
    load_local_image,
    load_png_watermark,
    overlay_png_watermark,
    render_image_watermark,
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


class PngWatermarkTests(unittest.TestCase):
    """Pixel-level checks for alpha-aware PNG overlay composition."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.out = Path(self.temp_dir.name)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def make_alpha_watermark(self, path: Path) -> Image.Image:
        watermark = Image.new("RGBA", (90, 90), (0, 0, 0, 0))
        draw = ImageDraw.Draw(watermark)
        # Three vertical bands: fully transparent, 50% transparent, opaque.
        draw.rectangle((0, 0, 29, 89), fill=(200, 100, 40, 0))
        draw.rectangle((30, 0, 59, 89), fill=(200, 100, 40, 128))
        draw.rectangle((60, 0, 89, 89), fill=(200, 100, 40, 255))
        watermark.save(path)
        return watermark

    @staticmethod
    def expected_blend(destination: tuple[int, int, int], source: tuple[int, int, int], alpha: int) -> tuple[int, int, int]:
        return tuple(
            round((source[index] * alpha + destination[index] * (255 - alpha)) / 255)
            for index in range(3)
        )

    def test_load_preserves_png_alpha_values(self) -> None:
        path = self.out / "alpha.png"
        original = self.make_alpha_watermark(path)
        loaded = load_png_watermark(path)
        self.assertEqual(loaded.mode, "RGBA")
        self.assertEqual(loaded.size, original.size)
        self.assertEqual(loaded.getpixel((10, 10))[3], 0)
        self.assertEqual(loaded.getpixel((45, 10))[3], 128)
        self.assertEqual(loaded.getpixel((80, 10))[3], 255)

    def test_alpha_mixing_rules_and_untouched_pixels(self) -> None:
        path = self.out / "alpha.png"
        watermark = self.make_alpha_watermark(path)
        background = (20, 40, 60)
        target = Image.new("RGB", (300, 300), background)
        settings = ImageWatermarkSettings(size_percent=30, opacity=100, rotation=0, position="center")
        result = render_image_watermark(target, watermark, settings)

        self.assertEqual(result.mode, "RGBA")
        # Stamp is 90x90 at (105, 105): transparent band keeps target exactly.
        self.assertEqual(result.getpixel((115, 150))[:3], background)
        # Half-transparent band: source-over with 128/255 alpha.
        expected_mid = self.expected_blend(background, (200, 100, 40), 128)
        for actual, expected in zip(result.getpixel((150, 150))[:3], expected_mid):
            self.assertLessEqual(abs(actual - expected), 1)
        # Opaque band shows the watermark color unchanged.
        self.assertEqual(result.getpixel((180, 150))[:3], (200, 100, 40))
        self.assertEqual(result.getpixel((180, 150))[3], 255)

        # Every pixel outside the stamp rectangle must remain bit-identical.
        untouched = [
            (0, 0, 300, 104),
            (0, 196, 300, 300),
            (0, 105, 104, 195),
            (196, 105, 300, 195),
        ]
        for box in untouched:
            with self.subTest(box=box):
                before = target.crop(box).convert("RGBA")
                after = result.crop(box)
                self.assertIsNone(ImageChops.difference(before, after).getbbox())

        # The same values survive the existing PNG save path.
        output_path = self.out / "alpha_result.png"
        save_image(result, output_path)
        with Image.open(output_path) as saved:
            saved.load()
            self.assertEqual(saved.getpixel((115, 150))[:3], background)
            self.assertEqual(saved.getpixel((180, 150))[:3], (200, 100, 40))
            for actual, expected in zip(saved.getpixel((150, 150))[:3], expected_mid):
                self.assertLessEqual(abs(actual - expected), 1)

    def test_fully_transparent_watermark_leaves_image_unchanged(self) -> None:
        watermark = Image.new("RGBA", (80, 80), (250, 10, 10, 0))
        target = drawing()
        result = render_image_watermark(target, watermark, ImageWatermarkSettings(size_percent=20))
        self.assertIsNone(ImageChops.difference(result.convert("RGB"), target).getbbox())

    def test_render_output_can_be_saved_through_existing_flow(self) -> None:
        watermark_path = self.out / "alpha.png"
        watermark = self.make_alpha_watermark(watermark_path)
        result = render_image_watermark(
            drawing(),
            watermark,
            ImageWatermarkSettings(size_percent=30, position="bottom-right"),
        )
        target = self.out / "png_watermark_output.png"
        save_image(result, target)
        with Image.open(target) as opened:
            opened.load()
            self.assertEqual(opened.size, (960, 640))
            self.assertEqual(opened.mode, "RGBA")

    def test_convenience_overlay_png_api(self) -> None:
        path = self.out / "alpha.png"
        self.make_alpha_watermark(path)
        result = overlay_png_watermark(
            drawing(),
            path,
            ImageWatermarkSettings(size_percent=30, position="top-left"),
        )
        self.assertEqual(result.size, (960, 640))
        self.assertEqual(result.mode, "RGBA")

    def test_non_png_watermark_is_rejected(self) -> None:
        path = self.out / "not-a-watermark.jpg"
        Image.new("RGB", (20, 20), "red").save(path)
        with self.assertRaises(ValueError):
            load_png_watermark(path)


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
