"""AddLogo — a local image watermark desktop application."""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import tkinter as tk
from dataclasses import replace
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox

from PIL import Image, ImageTk

import theme
from theme import (
    COBALT,
    COBALT_SOFT,
    GREEN,
    INK,
    LINE,
    MUTED,
    PAPER,
    PAPER_HIGH,
    STAGE,
    WHITE,
    display_font,
    px,
    ui_font,
)
from ui_widgets import (
    ColorButton,
    DropdownField,
    FileCard,
    FlatButton,
    LabeledSlider,
    PositionGrid,
    PreviewCanvas,
    RoundedEntry,
    ScrollablePanel,
    SegmentedControl,
    Toast,
    ToggleRow,
    rounded_rect,
)
from watermark_engine import (
    FONT_OPTIONS,
    POSITION_LABELS,
    SUPPORTED_SAVE_EXTENSIONS,
    ImageWatermarkSettings,
    WatermarkSettings,
    file_size_label,
    load_local_image,
    load_png_watermark,
    render_image_watermark,
    render_watermark,
    save_image,
    suggested_output_path,
)


APP_NAME = "AddLogo"
APP_TITLE = "AddLogo · 本地图片水印"


def resource_path(relative: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / relative


def enable_dpi_awareness() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def _color_ref(hex_color: str) -> int:
    value = hex_color.lstrip("#")
    red, green, blue = (int(value[index : index + 2], 16) for index in (0, 2, 4))
    return (blue << 16) | (green << 8) | red


def apply_light_titlebar(window: tk.Tk) -> None:
    """Match the Windows 11 caption to the paper interface when supported."""
    try:
        window.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        value = ctypes.c_int(0)
        # Dark mode off + caption/border/text colours (Windows 11 22H2+).
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
        for attribute, color in ((35, PAPER), (34, LINE), (36, INK)):
            color_value = ctypes.c_int(_color_ref(color))
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd,
                attribute,
                ctypes.byref(color_value),
                ctypes.sizeof(color_value),
            )
    except Exception:
        pass


def draw_status_pill(canvas: tk.Canvas, width: int, height: int) -> None:
    canvas.delete("all")
    rounded_rect(
        canvas,
        px(1),
        px(1),
        width - px(1),
        height - px(1),
        (height - px(2)) / 2,
        fill=PAPER_HIGH,
        outline=LINE,
        width=1,
    )
    radius = px(3.5)
    cy = height / 2
    canvas.create_oval(px(13) - radius, cy - radius, px(13) + radius, cy + radius, fill=GREEN, outline="")
    canvas.create_text(
        px(23),
        cy,
        anchor="w",
        text="本地运行 · 图片不上传",
        fill=MUTED,
        font=ui_font(8.8),
    )


def make_section_heading(parent: tk.Widget, number: str, title: str) -> tk.Frame:
    frame = tk.Frame(parent, bg=PAPER)
    badge = tk.Canvas(
        frame,
        width=px(23),
        height=px(18),
        bg=PAPER,
        bd=0,
        highlightthickness=0,
    )
    badge.pack(side="left", padx=(0, px(8)))
    rounded_rect(badge, 0, 0, px(23), px(18), px(5), fill=COBALT_SOFT, outline="")
    badge.create_text(
        px(11.5),
        px(9),
        text=number,
        fill=COBALT,
        font=ui_font(8.2, "bold"),
    )
    tk.Label(
        frame,
        text=title,
        bg=PAPER,
        fg=INK,
        font=ui_font(11.5, "bold"),
        padx=0,
        pady=0,
    ).pack(side="left")
    rule = tk.Frame(frame, bg=LINE, height=1)
    rule.pack(side="left", fill="x", expand=True, padx=(px(12), 0))
    return frame


class AddLogoApp:
    def __init__(self, root: tk.Tk, initial_image: str | None = None) -> None:
        self.root = root
        self.settings = WatermarkSettings()
        self.image_settings = ImageWatermarkSettings()
        self.watermark_mode = "text"
        self.watermark_image: Image.Image | None = None
        self.watermark_path: Path | None = None
        self.source_image: Image.Image | None = None
        self.source_path: Path | None = None
        self.icc_profile: bytes | None = None
        self.last_saved: Path | None = None
        self._brand_photo: ImageTk.PhotoImage | None = None
        self._loading = False

        self.text_var = tk.StringVar(value=self.settings.text)
        self._build_window()
        self._build_header()
        self._build_body()
        self._bind_shortcuts()
        self.text_var.trace_add("write", self._on_text_changed)
        self._sync_save_state()
        self.root.after(80, lambda: apply_light_titlebar(self.root))
        if initial_image:
            self.root.after(120, lambda: self.load_image_file(initial_image))

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    def _build_window(self) -> None:
        self.root.title(APP_TITLE)
        self.root.configure(bg=PAPER)
        icon_png = resource_path("assets/addlogo.png")
        icon_ico = resource_path("assets/addlogo.ico")
        try:
            self._brand_photo = tk.PhotoImage(file=str(icon_png))
            self.root.iconphoto(True, self._brand_photo)
        except tk.TclError:
            pass
        if icon_ico.is_file():
            try:
                self.root.iconbitmap(default=str(icon_ico))
            except tk.TclError:
                pass

        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        dpi_scale = self.root.winfo_fpixels("1i") / 96.0
        scale = min(dpi_scale, screen_w * 0.90 / 1280.0, screen_h * 0.86 / 860.0)
        scale = max(0.82, scale)
        theme.set_scale(scale)
        self.root.tk.call("tk", "scaling", max(1.0, dpi_scale * 96.0 / 72.0))
        width = min(px(1280), int(screen_w * 0.94))
        height = min(px(860), int(screen_h * 0.90))
        x = max(0, (screen_w - width) // 2)
        y = max(0, (screen_h - height) // 2)
        self.root.geometry(f"{width}x{height}+{x}+{y}")
        self.root.minsize(px(1040), px(700))
        self.root.protocol("WM_DELETE_WINDOW", self.root.destroy)

    def _build_header(self) -> None:
        header = tk.Frame(self.root, bg=PAPER, height=px(72))
        header.pack(fill="x", side="top")
        header.pack_propagate(False)

        brand = tk.Frame(header, bg=PAPER)
        brand.pack(side="left", padx=(px(24), 0), fill="y")
        icon_size = px(38)
        try:
            with Image.open(resource_path("assets/addlogo.png")) as icon_source:
                icon = icon_source.convert("RGBA").resize((icon_size, icon_size), Image.Resampling.LANCZOS)
                self._header_icon = ImageTk.PhotoImage(icon)
        except Exception:
            self._header_icon = None
        icon_box = tk.Canvas(
            brand,
            width=icon_size,
            height=icon_size,
            bg=PAPER,
            bd=0,
            highlightthickness=0,
        )
        icon_box.pack(side="left", pady=(px(17), 0))
        if self._header_icon is not None:
            icon_box.create_image(0, 0, anchor="nw", image=self._header_icon)
        else:
            rounded_rect(icon_box, 0, 0, icon_size, icon_size, px(10), fill=COBALT, outline="")
            icon_box.create_text(icon_size / 2, icon_size / 2, text="A", fill=WHITE, font=display_font(20))

        wordmark = tk.Frame(brand, bg=PAPER)
        wordmark.pack(side="left", padx=(px(12), 0), pady=(px(14), 0))
        tk.Label(
            wordmark,
            text=APP_NAME,
            bg=PAPER,
            fg=INK,
            font=display_font(18),
            padx=0,
            pady=0,
            anchor="w",
        ).pack(anchor="w")
        tk.Label(
            wordmark,
            text="本地图片水印工具",
            bg=PAPER,
            fg=MUTED,
            font=ui_font(8.5),
            padx=0,
            pady=0,
            anchor="w",
        ).pack(anchor="w", pady=(px(1), 0))

        right = tk.Frame(header, bg=PAPER)
        right.pack(side="right", padx=(0, px(24)), fill="y")
        pill_canvas = tk.Canvas(
            right,
            width=px(222),
            height=px(30),
            bg=PAPER,
            bd=0,
            highlightthickness=0,
        )
        pill_canvas.pack(side="right", pady=(px(21), 0))
        draw_status_pill(pill_canvas, px(222), px(30))
        self.shortcut_hint = tk.Label(
            right,
            text="Ctrl+O 打开图片    Ctrl+S 保存",
            bg=PAPER,
            fg=MUTED,
            font=ui_font(8.3),
            padx=0,
            pady=0,
        )
        self.shortcut_hint.pack(side="right", padx=(0, px(18)), pady=(px(25), 0))

        tk.Frame(self.root, bg=LINE, height=1).pack(fill="x")

    def _build_body(self) -> None:
        body = tk.Frame(self.root, bg=PAPER)
        body.pack(fill="both", expand=True)

        left = tk.Frame(body, bg=PAPER, width=px(404))
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        tk.Frame(body, bg=LINE, width=1).pack(side="left", fill="y")

        right = tk.Frame(body, bg=PAPER)
        right.pack(side="left", fill="both", expand=True)

        self._build_left_panel(left)
        self._build_preview(right)

    def _build_left_panel(self, parent: tk.Frame) -> None:
        footer = tk.Frame(parent, bg=PAPER)
        footer.pack(side="bottom", fill="x", padx=px(24), pady=(px(0), px(18)))
        tk.Frame(footer, bg=LINE, height=1).pack(fill="x", pady=(0, px(14)))
        self.save_button = FlatButton(
            footer,
            text="保存水印图片",
            command=self.save_with_dialog,
            variant="primary",
            height=51,
            bg=PAPER,
        )
        self.save_button.pack(fill="x")
        tk.Label(
            footer,
            text="导出 JPG、PNG 或 WebP，保持原图分辨率",
            bg=PAPER,
            fg=MUTED,
            font=ui_font(8.4),
            padx=0,
            pady=0,
        ).pack(pady=(px(8), 0))

        self.controls_scroll = ScrollablePanel(parent, bg=PAPER)
        self.controls_scroll.pack(
            side="top",
            fill="both",
            expand=True,
            padx=(px(24), px(18)),
            pady=(px(16), px(6)),
        )
        content = self.controls_scroll.content

        # 01 — import
        heading = make_section_heading(content, "01", "选择图片")
        heading.pack(fill="x")
        self.file_card = FileCard(content, command=self.open_with_dialog, bg=PAPER)
        self.file_card.pack(fill="x", pady=(px(9), px(12)))

        # 02 — watermark source
        heading = make_section_heading(content, "02", "水印内容")
        heading.pack(fill="x")
        self.kind_switch = SegmentedControl(
            content,
            options=("文字", "PNG 图片"),
            value=0,
            command=self._on_watermark_kind_changed,
            bg=PAPER,
        )
        self.kind_switch.pack(anchor="w", pady=(px(9), px(8)))

        self.material_host = tk.Frame(content, bg=PAPER)
        self.material_host.pack(fill="x", pady=(0, px(12)))
        self.text_material = RoundedEntry(self.material_host, textvariable=self.text_var, height=44, bg=PAPER)
        self.text_material.pack(fill="x")
        self.image_material = FileCard(
            self.material_host,
            command=self.open_watermark_dialog,
            bg=PAPER,
            empty_title="选择 PNG 水印",
            empty_subtitle="带 Alpha 透明通道的 PNG",
            browse_label="选择",
            checker_thumbnail=True,
        )

        # 03 — appearance, swapped with the selected watermark source
        heading = make_section_heading(content, "03", "样式")
        heading.pack(fill="x")
        self.style_host = tk.Frame(content, bg=PAPER)
        self.style_host.pack(fill="x")

        self.text_style_frame = tk.Frame(self.style_host, bg=PAPER)
        self.text_style_frame.pack(fill="x")
        style_row = tk.Frame(self.text_style_frame, bg=PAPER)
        style_row.pack(fill="x", pady=(px(9), px(7)))
        style_row.grid_columnconfigure(1, weight=1)
        tk.Label(
            style_row,
            text="字体",
            bg=PAPER,
            fg=INK,
            font=ui_font(10),
            padx=0,
            pady=0,
        ).grid(row=0, column=0, sticky="w", padx=(0, px(9)))
        self.font_dropdown = DropdownField(
            style_row,
            options=[option[0] for option in FONT_OPTIONS],
            value=self.settings.font_key,
            command=self._on_font_changed,
            height=42,
            bg=PAPER,
        )
        self.font_dropdown.grid(row=0, column=1, sticky="ew")
        self.color_button = ColorButton(
            style_row,
            color=self.settings.color,
            command=self.choose_color,
            height=42,
            width=81,
            bg=PAPER,
        )
        self.color_button.grid(row=0, column=2, sticky="e", padx=(px(9), 0))

        self.size_slider = LabeledSlider(
            self.text_style_frame,
            label="字号",
            minimum=1.0,
            maximum=15.0,
            value=self.settings.size_percent,
            step=0.5,
            formatter=lambda value: f"{value:.1f}%",
            command=self._on_size_changed,
            bg=PAPER,
        )
        self.size_slider.pack(fill="x", pady=(0, px(4)))
        self.opacity_slider = LabeledSlider(
            self.text_style_frame,
            label="不透明度",
            minimum=10,
            maximum=100,
            value=self.settings.opacity,
            step=1,
            formatter=lambda value: f"{int(value)}%",
            command=self._on_opacity_changed,
            bg=PAPER,
        )
        self.opacity_slider.pack(fill="x", pady=(0, px(4)))
        self.rotation_slider = LabeledSlider(
            self.text_style_frame,
            label="旋转角度",
            minimum=-90,
            maximum=90,
            value=self.settings.rotation,
            step=1,
            formatter=lambda value: f"{int(value)}°",
            command=self._on_rotation_changed,
            bg=PAPER,
        )
        self.rotation_slider.pack(fill="x", pady=(0, px(10)))

        self.image_style_frame = tk.Frame(self.style_host, bg=PAPER)
        self.image_size_slider = LabeledSlider(
            self.image_style_frame,
            label="图片尺寸",
            minimum=5,
            maximum=60,
            value=self.image_settings.size_percent,
            step=1,
            formatter=lambda value: f"{int(value)}%",
            command=self._on_image_size_changed,
            bg=PAPER,
        )
        self.image_size_slider.pack(fill="x", pady=(px(8), px(4)))
        self.image_opacity_slider = LabeledSlider(
            self.image_style_frame,
            label="不透明度",
            minimum=10,
            maximum=100,
            value=self.image_settings.opacity,
            step=1,
            formatter=lambda value: f"{int(value)}%",
            command=self._on_image_opacity_changed,
            bg=PAPER,
        )
        self.image_opacity_slider.pack(fill="x", pady=(0, px(4)))
        self.image_rotation_slider = LabeledSlider(
            self.image_style_frame,
            label="旋转角度",
            minimum=-90,
            maximum=90,
            value=self.image_settings.rotation,
            step=1,
            formatter=lambda value: f"{int(value)}°",
            command=self._on_image_rotation_changed,
            bg=PAPER,
        )
        self.image_rotation_slider.pack(fill="x", pady=(0, px(4)))
        tk.Label(
            self.image_style_frame,
            text="原图透明区域会自动保留，并按 Alpha 比例混合",
            bg=PAPER,
            fg=MUTED,
            font=ui_font(8.4),
            anchor="w",
            padx=0,
            pady=0,
        ).pack(fill="x", pady=(px(2), px(10)))

        # 04 — placement
        heading = make_section_heading(content, "04", "位置")
        heading.pack(fill="x")
        placement = tk.Frame(content, bg=PAPER)
        placement.pack(fill="x", pady=(px(9), 0))
        self.position_grid = PositionGrid(
            placement,
            value=self.settings.position,
            command=self._on_position_changed,
            bg=PAPER,
        )
        self.position_grid.pack(side="left", anchor="n")
        placement_text = tk.Frame(placement, bg=PAPER)
        placement_text.pack(side="left", fill="both", expand=True, padx=(px(15), 0))
        self.position_caption = tk.Label(
            placement_text,
            text=POSITION_LABELS[self.settings.position],
            bg=PAPER,
            fg=INK,
            font=ui_font(10.5, "bold"),
            anchor="w",
            padx=0,
            pady=0,
        )
        self.position_caption.pack(fill="x")
        tk.Label(
            placement_text,
            text="点击九宫格，放置水印",
            bg=PAPER,
            fg=MUTED,
            font=ui_font(8.4),
            anchor="w",
            padx=0,
            pady=0,
        ).pack(fill="x", pady=(px(2), px(8)))
        self.tile_row = ToggleRow(
            placement_text,
            title="平铺整图",
            subtitle="重复铺满画面",
            value=self.settings.tile,
            command=self._on_tile_changed,
            bg=PAPER,
        )
        self.tile_row.pack(fill="x")

    def _build_preview(self, parent: tk.Frame) -> None:
        toolbar = tk.Frame(parent, bg=PAPER, height=px(64))
        toolbar.pack(fill="x", side="top")
        toolbar.pack_propagate(False)
        text_block = tk.Frame(toolbar, bg=PAPER)
        text_block.pack(side="left", padx=(px(24), 0), pady=(px(13), 0))
        tk.Label(
            text_block,
            text="预览画布",
            bg=PAPER,
            fg=INK,
            font=ui_font(11.5, "bold"),
            padx=0,
            pady=0,
            anchor="w",
        ).pack(anchor="w")
        tk.Label(
            text_block,
            text="按原图比例实时预览",
            bg=PAPER,
            fg=MUTED,
            font=ui_font(8.4),
            padx=0,
            pady=0,
            anchor="w",
        ).pack(anchor="w", pady=(px(1), 0))

        self.preview_switch = SegmentedControl(
            toolbar,
            options=("水印效果", "原图"),
            value=0,
            command=self._on_preview_mode_changed,
            bg=PAPER,
        )
        self.preview_switch.pack(side="right", padx=(0, px(24)), pady=(px(15), 0))
        self.preview_switch.set_disabled(True)
        tk.Frame(parent, bg=LINE, height=1).pack(fill="x", side="top")

        stage_container = tk.Frame(parent, bg=STAGE)
        stage_container.pack(fill="both", expand=True, side="top")
        self.preview = PreviewCanvas(
            stage_container,
            empty_art_path=resource_path("assets/empty_state.png"),
            on_open=self.open_with_dialog,
            renderer=self._render_composite,
        )
        self.preview.place(x=0, y=0, relwidth=1, relheight=1)
        self.toast = Toast(stage_container, bg=STAGE)

        tk.Frame(parent, bg=LINE, height=1).pack(fill="x", side="bottom")
        footer = tk.Frame(parent, bg=PAPER, height=px(39))
        footer.pack(fill="x", side="bottom")
        footer.pack_propagate(False)
        self.dim_label = tk.Label(
            footer,
            text="尚未选择图片",
            bg=PAPER,
            fg=MUTED,
            font=ui_font(8.6),
            padx=0,
            pady=0,
            anchor="w",
        )
        self.dim_label.pack(side="left", padx=(px(24), 0), pady=(px(11), 0))
        self.footer_status = tk.Label(
            footer,
            text="●  完全本地 · 无需联网",
            bg=PAPER,
            fg=GREEN,
            font=ui_font(8.6),
            padx=0,
            pady=0,
            anchor="e",
        )
        self.footer_status.pack(side="right", padx=(0, px(24)), pady=(px(11), 0))
        self.footer_status.bind("<Button-1>", self._on_footer_status_clicked)

    def _bind_shortcuts(self) -> None:
        self.root.bind_all("<Control-o>", lambda _event: self.open_with_dialog())
        self.root.bind_all("<Control-s>", lambda _event: self.save_with_dialog())
        self.root.bind_all("<Control-S>", lambda _event: self.save_with_dialog())

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------
    def _render_composite(self, image: Image.Image) -> Image.Image:
        if self.watermark_mode == "image":
            if self.watermark_image is None:
                return image.convert("RGBA")
            return render_image_watermark(image, self.watermark_image, self.image_settings)
        return render_watermark(image, self.settings)

    def _push_settings(self) -> None:
        self.preview.refresh_watermark()
        self._sync_save_state()
        self._mark_unsaved()

    def _mark_unsaved(self) -> None:
        if self.last_saved is not None and hasattr(self, "footer_status"):
            self.footer_status.configure(text="●  有修改未保存", fg=MUTED, cursor="arrow")
            self.footer_status.unbind("<Button-1>")

    def _on_text_changed(self, *_args) -> None:
        self.settings = replace(self.settings, text=self.text_var.get())
        self._push_settings()

    def _on_font_changed(self, value: str) -> None:
        self.settings = replace(self.settings, font_key=value)
        self._push_settings()

    def _on_size_changed(self, value: float) -> None:
        self.settings = replace(self.settings, size_percent=float(value))
        self._push_settings()

    def _on_opacity_changed(self, value: float) -> None:
        self.settings = replace(self.settings, opacity=int(value))
        self._push_settings()

    def _on_rotation_changed(self, value: float) -> None:
        self.settings = replace(self.settings, rotation=int(value))
        self._push_settings()

    def _on_image_size_changed(self, value: float) -> None:
        self.image_settings = replace(self.image_settings, size_percent=float(value))
        self._push_settings()

    def _on_image_opacity_changed(self, value: float) -> None:
        self.image_settings = replace(self.image_settings, opacity=int(value))
        self._push_settings()

    def _on_image_rotation_changed(self, value: float) -> None:
        self.image_settings = replace(self.image_settings, rotation=int(value))
        self._push_settings()

    def _on_position_changed(self, value: str) -> None:
        self.settings = replace(self.settings, position=value)
        self.image_settings = replace(self.image_settings, position=value)
        if self.watermark_mode == "text" and self.settings.tile:
            caption = "平铺整张图片"
        else:
            caption = POSITION_LABELS.get(value, value)
        self.position_caption.configure(text=caption)
        self._push_settings()

    def _on_tile_changed(self, value: bool) -> None:
        self.settings = replace(self.settings, tile=bool(value))
        if self.watermark_mode == "text":
            self.position_grid.set_disabled(bool(value))
            self.position_caption.configure(text="平铺整张图片" if value else POSITION_LABELS[self.settings.position])
        self._push_settings()

    def _on_watermark_kind_changed(self, index: int) -> None:
        mode = "image" if index == 1 else "text"
        self.watermark_mode = mode
        if mode == "text":
            self.image_material.pack_forget()
            self.text_material.pack(fill="x")
            self.image_style_frame.pack_forget()
            self.text_style_frame.pack(fill="x")
            self.tile_row.pack(fill="x")
            self.position_grid.set_disabled(self.settings.tile)
            self.position_caption.configure(
                text="平铺整张图片" if self.settings.tile else POSITION_LABELS[self.settings.position]
            )
        else:
            self.text_material.pack_forget()
            self.image_material.pack(fill="x")
            self.text_style_frame.pack_forget()
            self.image_style_frame.pack(fill="x")
            self.tile_row.pack_forget()
            self.position_grid.set_disabled(False)
            self.position_caption.configure(text=POSITION_LABELS[self.image_settings.position])
        self.preview.refresh_watermark()
        self._sync_save_state()
        self._mark_unsaved()

    def choose_color(self) -> None:
        selected = colorchooser.askcolor(
            color=self.settings.color,
            title="选择水印颜色",
            parent=self.root,
        )
        color = selected[1] if selected else None
        if color:
            self.settings = replace(self.settings, color=color.upper())
            self.color_button.set_color(self.settings.color)
            self._push_settings()

    def _on_preview_mode_changed(self, index: int) -> None:
        self.preview.set_mode("original" if index == 1 else "watermarked")

    def _sync_save_state(self) -> None:
        if not hasattr(self, "save_button"):
            return
        if self.watermark_mode == "image":
            has_payload = self.watermark_image is not None
        else:
            has_payload = bool(self.settings.text.strip())
        ready = self.source_image is not None and has_payload and not self._loading
        self.save_button.set_enabled(ready)

    # ------------------------------------------------------------------
    # Image flow
    # ------------------------------------------------------------------
    def open_with_dialog(self) -> None:
        if self._loading:
            return
        initial_dir = str(self.source_path.parent) if self.source_path else str(Path.home())
        selected = filedialog.askopenfilename(
            parent=self.root,
            title="选择一张本地图片",
            initialdir=initial_dir,
            filetypes=(
                ("图片文件", "*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff *.gif"),
                ("所有文件", "*.*"),
            ),
        )
        if selected:
            self.load_image_file(selected)

    def open_watermark_dialog(self) -> None:
        if self._loading:
            return
        if self.watermark_path:
            initial_dir = str(self.watermark_path.parent)
        elif self.source_path:
            initial_dir = str(self.source_path.parent)
        else:
            initial_dir = str(Path.home())
        selected = filedialog.askopenfilename(
            parent=self.root,
            title="选择 PNG 透明水印",
            initialdir=initial_dir,
            filetypes=(
                ("PNG 透明水印", "*.png"),
                ("所有文件", "*.*"),
            ),
        )
        if selected:
            self.load_watermark_file(selected)

    def load_watermark_file(self, path: str | os.PathLike[str]) -> bool:
        """Load an RGBA PNG watermark and switch the app to PNG mode."""
        source = Path(path)
        self._loading = True
        self.root.configure(cursor="watch")
        self.root.update_idletasks()
        try:
            watermark = load_png_watermark(source)
        except Exception as exc:
            self._loading = False
            self.root.configure(cursor="")
            messagebox.showerror(
                "无法读取 PNG 水印",
                f"请选择有效的 PNG 水印图片。\n\n{exc}",
                parent=self.root,
            )
            self._sync_save_state()
            return False
        finally:
            self.root.configure(cursor="")
        self.watermark_image = watermark
        self.watermark_path = source
        self._loading = False

        alpha_low, alpha_high = watermark.getchannel("A").getextrema()
        if alpha_low == 255:
            transparency = "不透明"
        elif alpha_low == 0 and alpha_high == 255:
            transparency = "透明/半透明"
        elif alpha_low == 0:
            transparency = "含透明区"
        else:
            transparency = "半透明"
        file_size = source.stat().st_size if source.is_file() else 0
        self.image_material.set_file(
            watermark,
            source.name,
            f"{watermark.width}×{watermark.height}px · {file_size_label(file_size)} · {transparency}",
        )
        if self.watermark_mode != "image":
            self.kind_switch.set_value(1)
            self._on_watermark_kind_changed(1)
        else:
            self.preview.refresh_watermark()
            self._sync_save_state()
            self._mark_unsaved()
        return True

    def load_image_file(self, path: str | os.PathLike[str]) -> bool:
        source = Path(path)
        self._loading = True
        self.root.configure(cursor="watch")
        self.root.update_idletasks()
        try:
            image, icc_profile = load_local_image(source)
        except Exception as exc:
            self._loading = False
            self.root.configure(cursor="")
            messagebox.showerror(
                "无法打开图片",
                f"这张图片无法读取，请选择 JPG、PNG、WebP、BMP 或 TIFF 图片。\n\n{exc}",
                parent=self.root,
            )
            self._sync_save_state()
            return False
        finally:
            self.root.configure(cursor="")
        self.source_image = image
        self.source_path = source
        self.icc_profile = icc_profile
        self.last_saved = None
        self._loading = False
        file_size = source.stat().st_size if source.is_file() else 0
        details = f"{image.width} × {image.height} px · {file_size_label(file_size)}"
        self.file_card.set_file(image, source.name, details)
        self.preview.set_image(image)
        self.preview_switch.set_disabled(False)
        self.preview_switch.set_value(0)
        self.preview.set_mode("watermarked")
        self.dim_label.configure(text=f"{image.width} × {image.height} px  ·  {source.suffix.lstrip('.').upper()}")
        self.footer_status.configure(text="●  完全本地 · 无需联网", fg=GREEN, cursor="arrow")
        self.footer_status.unbind("<Button-1>")
        self.footer_status.bind("<Button-1>", self._on_footer_status_clicked)
        self.root.title(f"{source.name} · {APP_TITLE}")
        self._sync_save_state()
        return True

    def export_to(self, output_path: str | os.PathLike[str]) -> Path:
        if self.source_image is None:
            raise RuntimeError("请先选择一张图片。")
        if self.watermark_mode == "image":
            if self.watermark_image is None:
                raise RuntimeError("请先选择一张 PNG 水印图片。")
        elif not self.settings.text.strip():
            raise RuntimeError("请先输入水印文字。")
        target = Path(output_path)
        self.root.configure(cursor="watch")
        self.footer_status.configure(text="正在导出水印图片…", fg=MUTED)
        self.root.update_idletasks()
        try:
            rendered = self._render_composite(self.source_image)
            saved = save_image(rendered, target, quality=96, icc_profile=self.icc_profile)
        except Exception:
            self.footer_status.configure(text="●  完全本地 · 无需联网", fg=GREEN, cursor="arrow")
            self.footer_status.unbind("<Button-1>")
            raise
        finally:
            self.root.configure(cursor="")
        self.last_saved = saved
        self.dim_label.configure(text=f"已保存  ·  {saved.name}")
        self.footer_status.configure(text="打开所在文件夹", fg=COBALT, cursor="hand2")
        self.footer_status.unbind("<Button-1>")
        self.footer_status.bind("<Button-1>", lambda _event: self.open_saved_folder())
        self.toast.show(
            "水印图片已保存",
            action_text="打开文件夹",
            action=self.open_saved_folder,
        )
        self.root.title(f"{saved.name} · {APP_TITLE}")
        return saved

    def save_with_dialog(self) -> None:
        if self.source_image is None:
            return
        if self.watermark_mode == "image":
            if self.watermark_image is None:
                messagebox.showinfo("还差一步", "请先选择一张 PNG 水印图片。", parent=self.root)
                self.open_watermark_dialog()
                return
        elif not self.settings.text.strip():
            messagebox.showinfo("还差一步", "请先输入水印文字。", parent=self.root)
            self.text_material.focus_entry()
            return
        suggested = suggested_output_path(self.source_path or "watermarked.png")
        default_suffix = suggested.suffix.lower()
        if default_suffix not in SUPPORTED_SAVE_EXTENSIONS:
            default_suffix = ".png"
            suggested = suggested.with_suffix(".png")
        filters = [
            ("PNG 图片", "*.png"),
            ("JPEG 图片", "*.jpg;*.jpeg"),
            ("WebP 图片", "*.webp"),
            ("BMP 图片", "*.bmp"),
        ]
        preferred = {
            ".jpg": 1,
            ".jpeg": 1,
            ".webp": 2,
            ".bmp": 3,
        }.get(default_suffix, 0)
        filters.insert(0, filters.pop(preferred))
        selected = filedialog.asksaveasfilename(
            parent=self.root,
            title="保存水印图片",
            initialdir=str(suggested.parent),
            initialfile=suggested.name,
            defaultextension=default_suffix,
            filetypes=filters,
        )
        if not selected:
            return
        target = Path(selected)
        if target.suffix == "":
            target = target.with_suffix(default_suffix)
        if target.suffix.lower() not in SUPPORTED_SAVE_EXTENSIONS:
            messagebox.showerror(
                "保存格式不支持",
                "请选择 JPG、PNG、WebP 或 BMP 格式。",
                parent=self.root,
            )
            return
        if self.source_path and os.path.normcase(str(target.resolve())) == os.path.normcase(str(self.source_path.resolve())):
            messagebox.showerror(
                "不能覆盖原图",
                "请为水印图片选择另一个文件名，保留原图作为备份。",
                parent=self.root,
            )
            return
        try:
            self.export_to(target)
        except Exception as exc:
            messagebox.showerror(
                "保存失败",
                f"水印图片未能保存。\n\n{exc}",
                parent=self.root,
            )

    def open_saved_folder(self) -> None:
        if not self.last_saved:
            return
        try:
            subprocess.Popen(["explorer", "/select,", str(self.last_saved)])
        except Exception:
            try:
                os.startfile(str(self.last_saved.parent))  # type: ignore[attr-defined]
            except Exception:
                pass

    def _on_footer_status_clicked(self, _event=None) -> None:
        if self.last_saved:
            self.open_saved_folder()


def main() -> None:
    enable_dpi_awareness()
    root = tk.Tk()
    app = AddLogoApp(root)
    root.mainloop()
    _ = app


if __name__ == "__main__":
    main()
