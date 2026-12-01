"""End-to-end GUI smoke test: load an image, render a preview, export a file."""

from __future__ import annotations

import sys
import tempfile
import time
import tkinter as tk
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import AddLogoApp, enable_dpi_awareness  # noqa: E402


def make_sample() -> Image.Image:
    image = Image.new("RGB", (1200, 800), "#C9D8D0")
    pixels = image.load()
    for y in range(image.height):
        for x in range(image.width):
            pixels[x, y] = (
                min(255, 32 + x * 95 // image.width),
                min(255, 54 + y * 80 // image.height + x * 30 // image.width),
                min(255, 88 + (x + y) * 34 // (image.width + image.height)),
            )
    draw = ImageDraw.Draw(image)
    draw.ellipse((740, 80, 1000, 340), fill="#E0A347")
    draw.polygon([(0, 570), (300, 380), (570, 570)], fill="#495F4D")
    draw.polygon([(350, 650), (750, 390), (1200, 650)], fill="#2F4035")
    draw.rounded_rectangle((100, 100, 480, 320), radius=28, fill="#F2E8D1")
    return image


def settle(root: tk.Tk, seconds: float = 0.6) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        root.update()
        time.sleep(0.03)


def main() -> None:
    enable_dpi_awareness()
    with tempfile.TemporaryDirectory() as temp:
        temp_path = Path(temp)
        source = temp_path / "本地照片.png"
        make_sample().save(source)
        target = temp_path / "水印结果.jpg"

        root = tk.Tk()
        app = AddLogoApp(root)
        assert app.load_image_file(source), "图片应成功载入"
        app.text_var.set("© 2026 本地水印")
        app.font_dropdown._choose("微软雅黑 粗体")
        app.size_slider._set_value(5.5, notify=True)
        app.opacity_slider._set_value(88, notify=True)
        app.rotation_slider._set_value(-20, notify=True)
        settle(root, 1.0)
        assert app.preview._photo is not None, "预览应生成图像"
        assert app.save_button._enabled, "有效水印应启用保存按钮"

        app.preview.set_mode("original")
        settle(root, 0.25)
        app.preview.set_mode("watermarked")
        app._on_tile_changed(True)
        assert app.position_grid._disabled, "平铺模式应禁用单点定位"
        app._on_tile_changed(False)
        settle(root, 0.3)

        exported = app.export_to(target)
        assert exported.is_file() and exported.stat().st_size > 1000, "应导出有效文件"
        with Image.open(exported) as result:
            result.load()
            assert result.size == (1200, 800)
        assert app.last_saved == target
        app.toast.show("测试导出成功", action_text="打开文件夹", action=lambda: None)
        settle(root, 0.3)

        app.text_var.set("   ")
        assert not app.save_button._enabled, "空文字不应允许保存"
        app.text_var.set("恢复文字")
        settle(root, 0.4)
        assert app.save_button._enabled

        # PNG transparent watermark mode.
        watermark_path = temp_path / "透明水印.png"
        watermark = Image.new("RGBA", (120, 90), (0, 0, 0, 0))
        watermark_draw = ImageDraw.Draw(watermark)
        watermark_draw.rectangle((0, 0, 39, 89), fill=(220, 80, 40, 0))
        watermark_draw.rectangle((40, 0, 79, 89), fill=(220, 80, 40, 128))
        watermark_draw.rectangle((80, 0, 119, 89), fill=(220, 80, 40, 255))
        watermark.save(watermark_path)
        assert app.load_watermark_file(watermark_path), "PNG 水印应成功载入"
        assert app.watermark_mode == "image"
        app.image_size_slider._set_value(28, notify=True)
        settle(root, 0.8)
        assert app.preview._photo is not None
        assert app.save_button._enabled, "PNG 水印模式应允许保存"
        png_target = temp_path / "png-watermark-result.png"
        app.export_to(png_target)
        with Image.open(png_target) as result:
            result.load()
            assert result.size == (1200, 800)
        app.kind_switch.set_value(0)
        app._on_watermark_kind_changed(0)
        settle(root, 0.4)
        assert app.watermark_mode == "text"
        assert app.save_button._enabled
        root.destroy()
        print(f"UI SMOKE OK -> {target} / {png_target}")


if __name__ == "__main__":
    main()
