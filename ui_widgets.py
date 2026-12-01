"""Hand-drawn Tk widgets for AddLogo.

Tk's stock controls cannot carry the paper-and-cobalt visual language of the
application, so the interface uses small Canvas-based controls.  They keep
native keyboard focus, mouse handling, and hover feedback.
"""

from __future__ import annotations

import os
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from typing import Callable, Sequence

from PIL import Image, ImageDraw, ImageOps, ImageTk

from theme import (
    COBALT,
    COBALT_HOVER,
    COBALT_PRESSED,
    COBALT_SOFT,
    INK,
    LINE,
    LINE_STRONG,
    MUTED,
    PAPER,
    PAPER_HIGH,
    PAPER_SOFT,
    RED,
    STAGE,
    STAGE_DOT,
    STAGE_LINE,
    STAGE_MUTED,
    STAGE_SOFT,
    STAGE_TEXT,
    UI_FONT,
    WHITE,
    px,
    ui_font,
)
from watermark_engine import POSITION_KEYS, WatermarkSettings, render_watermark


def rounded_rect(canvas: tk.Canvas, x1: float, y1: float, x2: float, y2: float, radius: float, **kwargs):
    radius = max(0, min(radius, (x2 - x1) / 2, (y2 - y1) / 2))
    points = [
        x1 + radius,
        y1,
        x2 - radius,
        y1,
        x2,
        y1,
        x2,
        y1 + radius,
        x2,
        y2 - radius,
        x2,
        y2,
        x2 - radius,
        y2,
        x1 + radius,
        y2,
        x1,
        y2,
        x1,
        y2 - radius,
        x1,
        y1 + radius,
        x1,
        y1,
    ]
    return canvas.create_polygon(points, smooth=True, splinesteps=32, **kwargs)


def _inside(event_x: int, event_y: int, bounds: tuple[int, int, int, int] | None) -> bool:
    if not bounds:
        return False
    x1, y1, x2, y2 = bounds
    return x1 <= event_x <= x2 and y1 <= event_y <= y2


class ScrollablePanel(tk.Frame):
    """A quiet vertical scroll area with a slim scrollbar and wheel support."""

    def __init__(self, master, *, bg: str = PAPER) -> None:
        super().__init__(master, bg=bg)
        self._bg = bg
        self.canvas = tk.Canvas(
            self,
            bg=bg,
            bd=0,
            highlightthickness=0,
            yscrollcommand=self._on_yview,
        )
        self.canvas.pack(side="left", fill="both", expand=True)
        self.content = tk.Frame(self.canvas, bg=bg)
        self._window = self.canvas.create_window((0, 0), window=self.content, anchor="nw")
        self._scrollbar = tk.Canvas(
            self,
            width=px(6),
            bg=bg,
            bd=0,
            highlightthickness=0,
            cursor="hand2",
        )
        self._scrollbar_visible = False
        self._scrollbar.bind("<Button-1>", self._on_scrollbar)
        self._scrollbar.bind("<B1-Motion>", self._on_scrollbar)
        self.content.bind("<Configure>", self._on_content_configure, add="+")
        self.canvas.bind("<Configure>", self._on_canvas_configure, add="+")
        self.winfo_toplevel().bind_all("<MouseWheel>", self._on_mousewheel, add="+")

    def _on_content_configure(self, _event=None) -> None:
        self.content.update_idletasks()
        height = self.content.winfo_reqheight()
        width = self.canvas.winfo_width()
        self.canvas.configure(scrollregion=(0, 0, max(1, width), max(1, height)))
        self._sync_scrollbar()
        self._draw_scrollbar()

    def _on_canvas_configure(self, event) -> None:
        gutter = px(10) if self._scrollbar_visible else 0
        self.canvas.itemconfigure(self._window, width=max(1, event.width - gutter))
        self.after_idle(self._on_content_configure)

    def _on_yview(self, first: str, last: str) -> None:
        self._draw_scrollbar(first, last)

    def _sync_scrollbar(self) -> None:
        content_height = self.content.winfo_reqheight()
        view_height = self.canvas.winfo_height()
        needed = content_height > view_height + 1
        if needed != self._scrollbar_visible:
            self._scrollbar_visible = needed
            if needed:
                self._scrollbar.place(relx=1.0, rely=0, anchor="ne", relheight=1.0, width=px(6))
            else:
                self._scrollbar.place_forget()
                self.canvas.yview_moveto(0)
            gutter = px(10) if needed else 0
            self.canvas.itemconfigure(self._window, width=max(1, self.canvas.winfo_width() - gutter))

    def _draw_scrollbar(self, first: str | None = None, last: str | None = None) -> None:
        if not self._scrollbar_visible:
            return
        self._scrollbar.delete("all")
        width = max(1, self._scrollbar.winfo_width())
        height = max(1, self._scrollbar.winfo_height())
        if first is None or last is None:
            first_value, last_value = self.canvas.yview()
        else:
            first_value, last_value = float(first), float(last)
        y1 = height * first_value
        y2 = max(y1 + px(24), height * last_value)
        rounded_rect(
            self._scrollbar,
            px(1),
            0,
            width - px(1),
            height,
            px(2),
            fill=PAPER_SOFT,
            outline="",
        )
        rounded_rect(
            self._scrollbar,
            px(1),
            y1,
            width - px(1),
            min(height, y2),
            px(2),
            fill=LINE_STRONG,
            outline="",
        )

    def _on_mousewheel(self, event) -> str | None:
        x, y = self.winfo_pointerxy()
        if not (self.winfo_rootx() <= x <= self.winfo_rootx() + self.winfo_width()):
            return None
        if not (self.winfo_rooty() <= y <= self.winfo_rooty() + self.winfo_height()):
            return None
        if self.content.winfo_reqheight() <= self.canvas.winfo_height() + 1:
            return None
        direction = -1 if event.delta > 0 else 1
        self.canvas.yview_scroll(direction * max(1, abs(event.delta) // 120), "units")
        return "break"

    def _on_scrollbar(self, event) -> None:
        height = max(1, self._scrollbar.winfo_height())
        self.canvas.yview_moveto(max(0.0, min(1.0, event.y / height)))

    def scroll_to_top(self) -> None:
        self.canvas.yview_moveto(0)


def truncate_to_width(text: str, font: tkfont.Font, max_width: int) -> str:
    if font.measure(text) <= max_width:
        return text
    ellipsis = "…"
    low, high = 0, len(text)
    while low < high:
        middle = (low + high + 1) // 2
        if font.measure(text[:middle] + ellipsis) <= max_width:
            low = middle
        else:
            high = middle - 1
    return text[:low] + ellipsis


class FlatButton(tk.Canvas):
    def __init__(
        self,
        master,
        *,
        text: str,
        command: Callable[[], None],
        variant: str = "primary",
        height: int = 48,
        bg: str = PAPER,
    ) -> None:
        super().__init__(
            master,
            height=px(height),
            bg=bg,
            bd=0,
            highlightthickness=0,
            takefocus=1,
            cursor="hand2",
        )
        self._text = text
        self._command = command
        self._variant = variant
        self._bg = bg
        self._enabled = True
        self._hovered = False
        self._pressed = False
        self._focused = False
        self.bind("<Configure>", self._draw)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<FocusIn>", self._on_focus_in)
        self.bind("<FocusOut>", self._on_focus_out)
        self.bind("<Return>", self._activate)
        self.bind("<space>", self._activate)

    def _colors(self) -> tuple[str, str, str | None]:
        if not self._enabled:
            return (PAPER_SOFT, LINE_STRONG, LINE)
        if self._variant == "primary":
            fill = COBALT_PRESSED if self._pressed else (COBALT_HOVER if self._hovered else COBALT)
            return (fill, WHITE, None)
        if self._variant == "danger":
            fill = "#9D392C" if self._pressed else RED
            return (fill, WHITE, None)
        fill = COBALT_SOFT if (self._hovered or self._pressed) else PAPER_HIGH
        return (fill, INK if self._enabled else MUTED, COBALT if self._hovered else LINE_STRONG)

    def _draw(self, _event=None) -> None:
        self.delete("all")
        width = max(1, self.winfo_width())
        height = max(1, self.winfo_height())
        fill, text_color, outline = self._colors()
        inset = px(2)
        rounded_rect(
            self,
            inset,
            inset,
            width - inset,
            height - inset,
            px(11),
            fill=fill,
            outline=outline or fill,
            width=1,
        )
        self.create_text(
            width / 2,
            height / 2,
            text=self._text,
            fill=text_color,
            font=ui_font(12, "bold"),
        )
        if self._focused and self._enabled:
            focus_color = PAPER_HIGH if self._variant == "primary" else COBALT
            rounded_rect(
                self,
                inset + px(3),
                inset + px(3),
                width - inset - px(3),
                height - inset - px(3),
                px(8),
                fill="",
                outline=focus_color,
                width=1,
            )

    def _on_enter(self, _event=None) -> None:
        if self._enabled:
            self._hovered = True
            self._draw()

    def _on_leave(self, _event=None) -> None:
        self._hovered = False
        self._pressed = False
        self._draw()

    def _on_press(self, _event=None) -> None:
        if self._enabled:
            self.focus_set()
            self._pressed = True
            self._draw()

    def _on_release(self, event) -> None:
        should_activate = self._enabled and self._pressed and _inside(
            event.x, event.y, (0, 0, self.winfo_width(), self.winfo_height())
        )
        self._pressed = False
        self._draw()
        if should_activate:
            self._command()

    def _on_focus_in(self, _event=None) -> None:
        self._focused = True
        self._draw()

    def _on_focus_out(self, _event=None) -> None:
        self._focused = False
        self._draw()

    def _activate(self, _event=None) -> str:
        if self._enabled:
            self._command()
        return "break"

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)
        self.configure(cursor="hand2" if enabled else "arrow")
        self._draw()


class RoundedEntry(tk.Canvas):
    def __init__(self, master, *, textvariable: tk.StringVar, height: int = 44, bg: str = PAPER):
        super().__init__(
            master,
            height=px(height),
            bg=bg,
            bd=0,
            highlightthickness=0,
            takefocus=1,
        )
        self._bg = bg
        self._focused = False
        self._entry = tk.Entry(
            self,
            textvariable=textvariable,
            bd=0,
            relief="flat",
            bg=PAPER_HIGH,
            fg=INK,
            insertbackground=INK,
            selectbackground=COBALT,
            selectforeground=WHITE,
            font=ui_font(12),
        )
        self._window = self.create_window(px(14), px(22), anchor="w", window=self._entry)
        self.bind("<Configure>", self._layout)
        self.bind("<Button-1>", lambda _event: self._entry.focus_set())
        self._entry.bind("<FocusIn>", self._on_focus_in, add="+")
        self._entry.bind("<FocusOut>", self._on_focus_out, add="+")
        self._entry.bind("<Tab>", self._focus_next, add="+")

    def _layout(self, _event=None) -> None:
        width = max(1, self.winfo_width())
        height = max(1, self.winfo_height())
        self.delete("field")
        rounded_rect(
            self,
            px(2),
            px(2),
            width - px(2),
            height - px(2),
            px(10),
            fill=PAPER_HIGH,
            outline=COBALT if self._focused else LINE,
            width=1.5 if self._focused else 1,
            tags="field",
        )
        self.tag_lower("field")
        self.coords(self._window, px(14), height / 2)
        self.itemconfigure(
            self._window,
            width=max(px(40), width - px(28)),
            height=max(px(20), height - px(18)),
        )

    def _on_focus_in(self, _event=None) -> None:
        self._focused = True
        self._layout()

    def _on_focus_out(self, _event=None) -> None:
        self._focused = False
        self._layout()

    def _focus_next(self, _event=None) -> str:
        self.tk_focusNext().focus_set()
        return "break"

    def focus_entry(self) -> None:
        self._entry.focus_set()


class DropdownField(tk.Canvas):
    def __init__(
        self,
        master,
        *,
        options: Sequence[str],
        value: str,
        command: Callable[[str], None],
        height: int = 42,
        bg: str = PAPER,
    ) -> None:
        super().__init__(
            master,
            height=px(height),
            bg=bg,
            bd=0,
            highlightthickness=0,
            takefocus=1,
            cursor="hand2",
        )
        self._option_values = list(options)
        self._value = value
        self._command = command
        self._bg = bg
        self._hovered = False
        self._focused = False
        self._menu = tk.Menu(
            self,
            tearoff=0,
            bg=PAPER_HIGH,
            fg=INK,
            activebackground=COBALT,
            activeforeground=WHITE,
            bd=0,
            relief="flat",
            font=ui_font(10),
        )
        for option in self._option_values:
            self._menu.add_command(label=option, command=lambda selected=option: self._choose(selected))
        self.bind("<Configure>", self._draw)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", lambda _event: self._open_menu())
        self.bind("<Return>", lambda _event: self._open_menu())
        self.bind("<space>", lambda _event: self._open_menu())
        self.bind("<FocusIn>", self._on_focus_in)
        self.bind("<FocusOut>", self._on_focus_out)

    def _draw(self, _event=None) -> None:
        self.delete("all")
        width = max(1, self.winfo_width())
        height = max(1, self.winfo_height())
        outline = COBALT if (self._hovered or self._focused) else LINE
        rounded_rect(
            self,
            px(1),
            px(1),
            width - px(1),
            height - px(1),
            px(9),
            fill=PAPER_HIGH,
            outline=outline,
            width=1.5 if self._focused else 1,
        )
        self.create_text(
            px(12),
            height / 2,
            anchor="w",
            text=self._value,
            fill=INK,
            font=ui_font(11),
        )
        chevron_x = width - px(17)
        chevron_y = height / 2 - px(1)
        self.create_line(
            chevron_x - px(4),
            chevron_y - px(2),
            chevron_x,
            chevron_y + px(3),
            chevron_x + px(4),
            chevron_y - px(2),
            fill=MUTED,
            width=max(1, px(1.4)),
            capstyle="round",
            joinstyle="round",
        )

    def _open_menu(self) -> str:
        self.focus_set()
        try:
            self._menu.tk_popup(self.winfo_rootx(), self.winfo_rooty() + self.winfo_height() + px(2))
        finally:
            self._menu.grab_release()
        return "break"

    def _choose(self, value: str) -> None:
        self._value = value
        self._draw()
        self._command(value)

    def _on_enter(self, _event=None) -> None:
        self._hovered = True
        self._draw()

    def _on_leave(self, _event=None) -> None:
        self._hovered = False
        self._draw()

    def _on_focus_in(self, _event=None) -> None:
        self._focused = True
        self._draw()

    def _on_focus_out(self, _event=None) -> None:
        self._focused = False
        self._draw()

    def set_value(self, value: str) -> None:
        self._value = value
        self._draw()


class ColorButton(tk.Canvas):
    def __init__(
        self,
        master,
        *,
        color: str,
        command: Callable[[], None],
        height: int = 42,
        width: int = 86,
        bg: str = PAPER,
    ) -> None:
        super().__init__(
            master,
            width=px(width),
            height=px(height),
            bg=bg,
            bd=0,
            highlightthickness=0,
            takefocus=1,
            cursor="hand2",
        )
        self._color = color
        self._command = command
        self._hovered = False
        self._focused = False
        self.bind("<Configure>", self._draw)
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<Button-1>", lambda _e: self._activate())
        self.bind("<Return>", lambda _e: self._activate())
        self.bind("<space>", lambda _e: self._activate())
        self.bind("<FocusIn>", self._on_focus_in)
        self.bind("<FocusOut>", self._on_focus_out)

    def _draw(self, _event=None) -> None:
        self.delete("all")
        width, height = max(1, self.winfo_width()), max(1, self.winfo_height())
        outline = COBALT if (self._hovered or self._focused) else LINE
        rounded_rect(
            self,
            px(1),
            px(1),
            width - px(1),
            height - px(1),
            px(9),
            fill=PAPER_HIGH,
            outline=outline,
            width=1.5 if self._focused else 1,
        )
        cx, cy = px(16), height / 2
        radius = px(7)
        self.create_oval(
            cx - radius,
            cy - radius,
            cx + radius,
            cy + radius,
            fill=self._color,
            outline=LINE_STRONG,
            width=1,
        )
        self.create_text(
            px(30),
            height / 2,
            anchor="w",
            text="颜色",
            fill=INK,
            font=ui_font(10.5),
        )

    def _set_hover(self, value: bool) -> None:
        self._hovered = value
        self._draw()

    def _on_focus_in(self, _event=None) -> None:
        self._focused = True
        self._draw()

    def _on_focus_out(self, _event=None) -> None:
        self._focused = False
        self._draw()

    def _activate(self) -> None:
        self.focus_set()
        self._command()

    def set_color(self, color: str) -> None:
        self._color = color
        self._draw()


class LabeledSlider(tk.Frame):
    def __init__(
        self,
        master,
        *,
        label: str,
        minimum: float,
        maximum: float,
        value: float,
        step: float,
        formatter: Callable[[float], str],
        command: Callable[[float], None],
        bg: str = PAPER,
    ) -> None:
        super().__init__(master, bg=bg)
        self._minimum = minimum
        self._maximum = maximum
        self._step = step
        self._formatter = formatter
        self._command = command
        self._value = value
        self._bg = bg
        self._hovered = False
        self._focused = False

        header = tk.Frame(self, bg=bg)
        header.pack(fill="x")
        self._name_label = tk.Label(
            header,
            text=label,
            bg=bg,
            fg=INK,
            font=ui_font(10),
            anchor="w",
            padx=0,
            pady=0,
        )
        self._name_label.pack(side="left")
        self._value_label = tk.Label(
            header,
            text=self._formatter(value),
            bg=bg,
            fg=MUTED,
            font=ui_font(10),
            anchor="e",
            padx=0,
            pady=0,
        )
        self._value_label.pack(side="right")

        self._track = tk.Canvas(
            self,
            height=px(19),
            bg=bg,
            bd=0,
            highlightthickness=0,
            takefocus=1,
            cursor="hand2",
        )
        self._track.pack(fill="x", pady=(px(2), 0))
        self._track.bind("<Configure>", self._draw)
        self._track.bind("<Enter>", self._on_enter)
        self._track.bind("<Leave>", self._on_leave)
        self._track.bind("<ButtonPress-1>", self._on_drag)
        self._track.bind("<B1-Motion>", self._on_drag)
        self._track.bind("<FocusIn>", self._on_focus_in)
        self._track.bind("<FocusOut>", self._on_focus_out)
        self._track.bind("<Left>", lambda _e: self._nudge(-1))
        self._track.bind("<Right>", lambda _e: self._nudge(1))
        self._track.bind("<Home>", lambda _e: self._set_value(minimum, notify=True))
        self._track.bind("<End>", lambda _e: self._set_value(maximum, notify=True))

    def _fraction(self) -> float:
        span = self._maximum - self._minimum
        return 0.0 if span == 0 else (self._value - self._minimum) / span

    def _draw(self, _event=None) -> None:
        self._track.delete("all")
        width = max(1, self._track.winfo_width())
        height = max(1, self._track.winfo_height())
        left, right = px(7), width - px(7)
        y = height / 2
        radius = px(3)
        rounded_rect(self._track, left, y - px(2), right, y + px(2), px(2), fill=LINE, outline=LINE)
        knob_x = left + (right - left) * self._fraction()
        if knob_x > left:
            rounded_rect(
                self._track,
                left,
                y - px(2),
                knob_x,
                y + px(2),
                px(2),
                fill=COBALT,
                outline=COBALT,
            )
        ring = px(8) if (self._hovered or self._focused) else px(6.5)
        self._track.create_oval(
            knob_x - ring,
            y - ring,
            knob_x + ring,
            y + ring,
            fill=PAPER_HIGH,
            outline=COBALT,
            width=max(2, px(1.8)),
        )
        if self._focused:
            self._track.create_oval(
                knob_x - ring - px(3),
                y - ring - px(3),
                knob_x + ring + px(3),
                y + ring + px(3),
                outline=COBALT,
                width=1,
            )

    def _set_value(self, value: float, notify: bool = False) -> None:
        value = max(self._minimum, min(self._maximum, value))
        if self._step:
            value = round(value / self._step) * self._step
            step_text = f"{self._step:.6f}".rstrip("0")
            decimals = len(step_text.split(".", 1)[1]) if "." in step_text else 0
            value = round(value, decimals)
        if abs(value - self._value) < 1e-9:
            return
        self._value = value
        self._value_label.configure(text=self._formatter(value))
        self._draw()
        if notify:
            self._command(value)

    def _values_from_x(self, x: int) -> None:
        width = max(1, self._track.winfo_width())
        left, right = px(7), width - px(7)
        fraction = 0.0 if right <= left else max(0.0, min(1.0, (x - left) / (right - left)))
        self._set_value(self._minimum + fraction * (self._maximum - self._minimum), notify=True)

    def _on_drag(self, event) -> None:
        self._track.focus_set()
        self._values_from_x(event.x)

    def _nudge(self, direction: int) -> str:
        self._set_value(self._value + direction * self._step, notify=True)
        return "break"

    def _on_enter(self, _event=None) -> None:
        self._hovered = True
        self._draw()

    def _on_leave(self, _event=None) -> None:
        self._hovered = False
        self._draw()

    def _on_focus_in(self, _event=None) -> None:
        self._focused = True
        self._draw()

    def _on_focus_out(self, _event=None) -> None:
        self._focused = False
        self._draw()

    def get_value(self) -> float:
        return self._value


class ToggleSwitch(tk.Canvas):
    def __init__(
        self,
        master,
        *,
        value: bool,
        command: Callable[[bool], None],
        bg: str = PAPER,
    ) -> None:
        super().__init__(
            master,
            width=px(42),
            height=px(24),
            bg=bg,
            bd=0,
            highlightthickness=0,
            takefocus=1,
            cursor="hand2",
        )
        self._value = bool(value)
        self._command = command
        self._bg = bg
        self._focused = False
        self.bind("<Configure>", self._draw)
        self.bind("<Button-1>", lambda _e: self.toggle())
        self.bind("<Return>", lambda _e: self.toggle())
        self.bind("<space>", lambda _e: self.toggle())
        self.bind("<FocusIn>", self._on_focus_in)
        self.bind("<FocusOut>", self._on_focus_out)

    def _draw(self, _event=None) -> None:
        self.delete("all")
        width, height = max(1, self.winfo_width()), max(1, self.winfo_height())
        track_color = COBALT if self._value else LINE_STRONG
        rounded_rect(
            self,
            px(1),
            px(3),
            width - px(1),
            height - px(3),
            (height - px(6)) / 2,
            fill=track_color,
            outline=track_color,
        )
        knob_radius = px(8)
        cy = height / 2
        cx = width - px(12) if self._value else px(12)
        self.create_oval(
            cx - knob_radius,
            cy - knob_radius,
            cx + knob_radius,
            cy + knob_radius,
            fill=WHITE,
            outline="",
        )
        if self._focused:
            rounded_rect(
                self,
                px(1),
                px(1),
                width - px(1),
                height - px(1),
                (height - px(2)) / 2,
                fill="",
                outline=COBALT,
                width=1,
            )

    def toggle(self) -> None:
        self._value = not self._value
        self._draw()
        self._command(self._value)

    def set_value(self, value: bool, notify: bool = False) -> None:
        self._value = bool(value)
        self._draw()
        if notify:
            self._command(self._value)

    def _on_focus_in(self, _event=None) -> None:
        self._focused = True
        self._draw()

    def _on_focus_out(self, _event=None) -> None:
        self._focused = False
        self._draw()


class ToggleRow(tk.Frame):
    def __init__(
        self,
        master,
        *,
        title: str,
        subtitle: str,
        value: bool,
        command: Callable[[bool], None],
        bg: str = PAPER,
    ) -> None:
        super().__init__(master, bg=bg)
        text_block = tk.Frame(self, bg=bg)
        text_block.pack(side="left", fill="x", expand=True)
        tk.Label(
            text_block,
            text=title,
            bg=bg,
            fg=INK,
            font=ui_font(10),
            anchor="w",
            padx=0,
            pady=0,
        ).pack(fill="x")
        tk.Label(
            text_block,
            text=subtitle,
            bg=bg,
            fg=MUTED,
            font=ui_font(8.5),
            anchor="w",
            padx=0,
            pady=0,
        ).pack(fill="x", pady=(px(2), 0))
        self.switch = ToggleSwitch(self, value=value, command=command, bg=bg)
        self.switch.pack(side="right", padx=(px(10), 0))


class PositionGrid(tk.Canvas):
    def __init__(
        self,
        master,
        *,
        value: str,
        command: Callable[[str], None],
        bg: str = PAPER,
    ) -> None:
        super().__init__(
            master,
            width=px(100),
            height=px(100),
            bg=bg,
            bd=0,
            highlightthickness=0,
            takefocus=1,
            cursor="hand2",
        )
        self._value = value if value in POSITION_KEYS else "bottom-right"
        self._command = command
        self._hovered_index: int | None = None
        self._focused = False
        self._disabled = False
        self.bind("<Configure>", self._draw)
        self.bind("<Button-1>", self._on_click)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.bind("<FocusIn>", self._on_focus_in)
        self.bind("<FocusOut>", self._on_focus_out)
        self.bind("<Left>", lambda _e: self._move(-1, 0))
        self.bind("<Right>", lambda _e: self._move(1, 0))
        self.bind("<Up>", lambda _e: self._move(0, -1))
        self.bind("<Down>", lambda _e: self._move(0, 1))
        self.bind("<Return>", lambda _e: self._select_index(self._index(), notify=True))
        self.bind("<space>", lambda _e: self._select_index(self._index(), notify=True))

    @property
    def _cell_size(self) -> int:
        return px(28)

    @property
    def _gap(self) -> int:
        return px(7)

    def _cell_bounds(self, index: int) -> tuple[int, int, int, int]:
        row, column = divmod(index, 3)
        cell = self._cell_size
        gap = self._gap
        x1 = px(2) + column * (cell + gap)
        y1 = px(2) + row * (cell + gap)
        return x1, y1, x1 + cell, y1 + cell

    def _index(self) -> int:
        try:
            return POSITION_KEYS.index(self._value)
        except ValueError:
            return 8

    def _draw(self, _event=None) -> None:
        self.delete("all")
        for index, key in enumerate(POSITION_KEYS):
            x1, y1, x2, y2 = self._cell_bounds(index)
            selected = key == self._value
            hovered = index == self._hovered_index and not self._disabled
            if selected:
                fill = COBALT if not self._disabled else LINE
                outline = fill
                dot_color = WHITE
            elif hovered:
                fill = COBALT_SOFT
                outline = COBALT
                dot_color = COBALT
            else:
                fill = PAPER_HIGH
                outline = LINE
                dot_color = MUTED
            rounded_rect(
                self,
                x1,
                y1,
                x2,
                y2,
                px(6),
                fill=fill,
                outline=outline,
                width=1,
            )
            row, column = divmod(index, 3)
            dot_x = x1 + px(8) + column * ((self._cell_size - px(16)) / 2)
            dot_y = y1 + px(8) + row * ((self._cell_size - px(16)) / 2)
            # Anchor dot follows the represented corner/edge.
            if column == 0:
                dot_x = x1 + px(8)
            elif column == 2:
                dot_x = x2 - px(8)
            else:
                dot_x = (x1 + x2) / 2
            if row == 0:
                dot_y = y1 + px(8)
            elif row == 2:
                dot_y = y2 - px(8)
            else:
                dot_y = (y1 + y2) / 2
            radius = px(2.2)
            self.create_oval(
                dot_x - radius,
                dot_y - radius,
                dot_x + radius,
                dot_y + radius,
                fill=dot_color,
                outline="",
            )
        if self._focused and not self._disabled:
            rounded_rect(
                self,
                px(1),
                px(1),
                px(1) + 3 * self._cell_size + 2 * self._gap,
                px(1) + 3 * self._cell_size + 2 * self._gap,
                px(9),
                fill="",
                outline=COBALT,
                width=1,
            )

    def _index_at(self, x: int, y: int) -> int | None:
        for index in range(9):
            if _inside(x, y, self._cell_bounds(index)):
                return index
        return None

    def _on_click(self, event) -> None:
        if self._disabled:
            return
        self.focus_set()
        index = self._index_at(event.x, event.y)
        if index is not None:
            self._select_index(index, notify=True)

    def _on_motion(self, event) -> None:
        if self._disabled:
            return
        index = self._index_at(event.x, event.y)
        if index != self._hovered_index:
            self._hovered_index = index
            self._draw()

    def _on_leave(self, _event=None) -> None:
        self._hovered_index = None
        self._draw()

    def _select_index(self, index: int, notify: bool = False) -> str:
        if self._disabled:
            return "break"
        index = max(0, min(8, index))
        self._value = POSITION_KEYS[index]
        self._draw()
        if notify:
            self._command(self._value)
        return "break"

    def _move(self, dx: int, dy: int) -> str:
        row, column = divmod(self._index(), 3)
        return self._select_index((row + dy) * 3 + (column + dx), notify=True)

    def _on_focus_in(self, _event=None) -> None:
        self._focused = True
        self._draw()

    def _on_focus_out(self, _event=None) -> None:
        self._focused = False
        self._draw()

    def set_value(self, value: str) -> None:
        self._value = value
        self._draw()

    def set_disabled(self, disabled: bool) -> None:
        self._disabled = bool(disabled)
        self.configure(cursor="arrow" if disabled else "hand2")
        if disabled:
            self._hovered_index = None
        self._draw()


class FileCard(tk.Canvas):
    def __init__(
        self,
        master,
        *,
        command: Callable[[], None],
        bg: str = PAPER,
        empty_title: str = "选择本地图片",
        empty_subtitle: str = "JPG、PNG、WebP、BMP、TIFF",
        browse_label: str = "浏览",
        checker_thumbnail: bool = False,
    ) -> None:
        super().__init__(
            master,
            height=px(76),
            bg=bg,
            bd=0,
            highlightthickness=0,
            takefocus=1,
            cursor="hand2",
        )
        self._command = command
        self._hovered = False
        self._focused = False
        self._name = ""
        self._details = ""
        self._empty_title = empty_title
        self._empty_subtitle = empty_subtitle
        self._browse_label = browse_label
        self._checker_thumbnail = checker_thumbnail
        self._thumbnail: ImageTk.PhotoImage | None = None
        self._name_font = tkfont.Font(family=UI_FONT, size=-px(11.5), weight="bold")
        self.bind("<Configure>", self._draw)
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<Button-1>", lambda _e: self._activate())
        self.bind("<Return>", lambda _e: self._activate())
        self.bind("<space>", lambda _e: self._activate())
        self.bind("<FocusIn>", self._on_focus_in)
        self.bind("<FocusOut>", self._on_focus_out)

    def _draw(self, _event=None) -> None:
        self.delete("all")
        width, height = max(1, self.winfo_width()), max(1, self.winfo_height())
        outline = COBALT if (self._hovered or self._focused) else LINE
        rounded_rect(
            self,
            px(1),
            px(1),
            width - px(1),
            height - px(1),
            px(11),
            fill=PAPER_HIGH,
            outline=outline,
            width=1.5 if (self._hovered or self._focused) else 1,
        )
        if not self._name:
            icon_size = px(40)
            icon_x, icon_y = px(14), (height - icon_size) / 2
            rounded_rect(
                self,
                icon_x,
                icon_y,
                icon_x + icon_size,
                icon_y + icon_size,
                px(9),
                fill=COBALT_SOFT,
                outline="",
            )
            plus_x = icon_x + icon_size / 2
            plus_y = icon_y + icon_size / 2
            plus_r = px(7)
            self.create_line(plus_x - plus_r, plus_y, plus_x + plus_r, plus_y, fill=COBALT, width=max(1, px(1.6)))
            self.create_line(plus_x, plus_y - plus_r, plus_x, plus_y + plus_r, fill=COBALT, width=max(1, px(1.6)))
            self.create_text(
                px(66),
                height / 2 - px(10),
                anchor="w",
                text=self._empty_title,
                fill=INK,
                font=ui_font(11.5, "bold"),
            )
            self.create_text(
                px(66),
                height / 2 + px(12),
                anchor="w",
                text=self._empty_subtitle,
                fill=MUTED,
                font=ui_font(8.5),
            )
            self.create_text(
                width - px(14),
                height / 2,
                anchor="e",
                text=self._browse_label,
                fill=COBALT,
                font=ui_font(9.5, "bold"),
            )
        else:
            thumb_size = px(48)
            tx, ty = px(13), (height - thumb_size) / 2
            if self._thumbnail is not None:
                self.create_image(tx, ty, anchor="nw", image=self._thumbnail)
            name_width = width - tx - thumb_size - px(78)
            display_name = truncate_to_width(self._name, self._name_font, max(px(60), name_width))
            self.create_text(
                tx + thumb_size + px(12),
                height / 2 - px(11),
                anchor="w",
                text=display_name,
                fill=INK,
                font=ui_font(11.5, "bold"),
            )
            self.create_text(
                tx + thumb_size + px(12),
                height / 2 + px(11),
                anchor="w",
                text=self._details,
                fill=MUTED,
                font=ui_font(8.5),
            )
            self.create_text(
                width - px(14),
                height / 2,
                anchor="e",
                text="更换",
                fill=COBALT,
                font=ui_font(9.5, "bold"),
            )
        if self._focused:
            rounded_rect(
                self,
                px(4),
                px(4),
                width - px(4),
                height - px(4),
                px(8),
                fill="",
                outline=COBALT,
                width=1,
            )

    def _set_hover(self, value: bool) -> None:
        self._hovered = value
        self._draw()

    def _on_focus_in(self, _event=None) -> None:
        self._focused = True
        self._draw()

    def _on_focus_out(self, _event=None) -> None:
        self._focused = False
        self._draw()

    def _activate(self) -> None:
        self.focus_set()
        self._command()

    def set_file(self, image: Image.Image, name: str, details: str) -> None:
        self._name = name
        self._details = details
        thumbnail_size = px(48)
        if self._checker_thumbnail:
            rgba = image.convert("RGBA")
            rgba.thumbnail(
                (max(1, thumbnail_size - px(8)), max(1, thumbnail_size - px(8))),
                Image.Resampling.LANCZOS,
            )
            thumbnail = Image.new("RGB", (max(1, thumbnail_size), max(1, thumbnail_size)), "#F2EEE4")
            checker = ImageDraw.Draw(thumbnail)
            square = max(4, px(8))
            for y in range(0, thumbnail.height, square):
                for x in range(0, thumbnail.width, square):
                    if ((x // square) + (y // square)) % 2:
                        checker.rectangle((x, y, x + square - 1, y + square - 1), fill="#DDD5C4")
            thumbnail.paste(
                rgba,
                ((thumbnail.width - rgba.width) // 2, (thumbnail.height - rgba.height) // 2),
                mask=rgba.getchannel("A"),
            )
        else:
            thumbnail = ImageOps.fit(image.convert("RGB"), (max(1, thumbnail_size), max(1, thumbnail_size)))
        mask = Image.new("L", (max(1, thumbnail_size), max(1, thumbnail_size)), 0)
        draw = ImageDraw.Draw(mask)
        draw.rounded_rectangle((0, 0, thumbnail_size - 1, thumbnail_size - 1), radius=px(8), fill=255)
        rounded = Image.new("RGB", thumbnail.size, PAPER_HIGH)
        rounded.paste(thumbnail, mask=mask)
        self._thumbnail = ImageTk.PhotoImage(rounded)
        self._draw()

    def clear_file(self) -> None:
        self._name = ""
        self._details = ""
        self._thumbnail = None
        self._draw()


class SegmentedControl(tk.Canvas):
    def __init__(
        self,
        master,
        *,
        options: Sequence[str],
        value: int,
        command: Callable[[int], None],
        bg: str = PAPER,
    ) -> None:
        self._segment_width = px(80)
        super().__init__(
            master,
            width=self._segment_width * len(options) + px(4),
            height=px(34),
            bg=bg,
            bd=0,
            highlightthickness=0,
            takefocus=1,
            cursor="hand2",
        )
        self._option_values = list(options)
        self._value = value
        self._command = command
        self._focused = False
        self._disabled = False
        self._hovered = None
        self.bind("<Configure>", self._draw)
        self.bind("<Button-1>", self._on_click)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.bind("<FocusIn>", self._on_focus_in)
        self.bind("<FocusOut>", self._on_focus_out)
        self.bind("<Left>", lambda _e: self._set(self._value - 1, True))
        self.bind("<Right>", lambda _e: self._set(self._value + 1, True))
        self.bind("<Return>", lambda _e: self._set(self._value, True))
        self.bind("<space>", lambda _e: self._set(self._value, True))

    def _draw(self, _event=None) -> None:
        self.delete("all")
        width, height = max(1, self.winfo_width()), max(1, self.winfo_height())
        rounded_rect(
            self,
            px(1),
            px(1),
            width - px(1),
            height - px(1),
            px(8),
            fill=PAPER_HIGH,
            outline=COBALT if self._focused else LINE,
            width=1,
        )
        available = width - px(4)
        segment_width = available / max(1, len(self._option_values))
        for index, option in enumerate(self._option_values):
            x1 = px(2) + index * segment_width
            selected = index == self._value
            if selected:
                rounded_rect(
                    self,
                    x1 + px(2),
                    px(3),
                    x1 + segment_width - px(2),
                    height - px(3),
                    px(6),
                    fill=COBALT if not self._disabled else LINE_STRONG,
                    outline="",
                )
            elif self._hovered == index and not self._disabled:
                rounded_rect(
                    self,
                    x1 + px(2),
                    px(3),
                    x1 + segment_width - px(2),
                    height - px(3),
                    px(6),
                    fill=COBALT_SOFT,
                    outline="",
                )
            self.create_text(
                x1 + segment_width / 2,
                height / 2,
                text=option,
                fill=WHITE if selected else (MUTED if self._disabled else INK),
                font=ui_font(9.5, "bold" if selected else "normal"),
            )

    def _set(self, index: int, notify: bool = False) -> str:
        if self._disabled:
            return "break"
        index = max(0, min(len(self._option_values) - 1, index))
        changed = index != self._value
        self._value = index
        self._draw()
        if notify and changed:
            self._command(index)
        return "break"

    def _index_at(self, x: int) -> int:
        available = max(1, self.winfo_width() - px(4))
        segment_width = available / max(1, len(self._option_values))
        return max(0, min(len(self._option_values) - 1, int(max(0, x - px(2)) / max(1, segment_width))))

    def _on_click(self, event) -> None:
        if self._disabled:
            return
        self.focus_set()
        self._set(self._index_at(event.x), True)

    def _on_motion(self, event) -> None:
        if self._disabled:
            return
        index = self._index_at(event.x)
        if index != self._hovered:
            self._hovered = index
            self._draw()

    def _on_leave(self, _event=None) -> None:
        self._hovered = None
        self._draw()

    def _on_focus_in(self, _event=None) -> None:
        self._focused = True
        self._draw()

    def _on_focus_out(self, _event=None) -> None:
        self._focused = False
        self._draw()

    def set_value(self, index: int, notify: bool = False) -> None:
        self._value = index
        self._draw()
        if notify:
            self._command(index)

    def set_disabled(self, disabled: bool) -> None:
        self._disabled = bool(disabled)
        self.configure(cursor="arrow" if disabled else "hand2")
        self._draw()


class Toast(tk.Canvas):
    def __init__(self, master, *, bg: str = STAGE):
        super().__init__(master, height=px(44), width=px(320), bg=bg, bd=0, highlightthickness=0)
        self._bg = bg
        self._after_id: str | None = None
        self._action: Callable[[], None] | None = None
        self._action_bounds: tuple[int, int, int, int] | None = None
        self.bind("<Button-1>", self._on_click)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", lambda _e: self.configure(cursor="arrow"))

    def show(self, message: str, *, action_text: str | None = None, action: Callable[[], None] | None = None, duration: int = 4800) -> None:
        if self._after_id:
            self.after_cancel(self._after_id)
        self._action = action
        self._action_bounds = None
        self.delete("all")
        font = tkfont.Font(family=UI_FONT, size=-px(9.5), weight="bold")
        text_width = font.measure(message)
        action_width = font.measure(action_text) if action_text else 0
        width = min(px(560), max(px(220), px(76) + text_width + (px(24) + action_width if action_text else px(18))))
        height = px(44)
        self.configure(width=width, height=height)
        rounded_rect(
            self,
            px(1),
            px(1),
            width - px(1),
            height - px(1),
            px(10),
            fill=INK,
            outline=STAGE_LINE,
            width=1,
        )
        check_cx, check_cy = px(23), height / 2
        self.create_oval(
            check_cx - px(8),
            check_cy - px(8),
            check_cx + px(8),
            check_cy + px(8),
            fill=COBALT,
            outline="",
        )
        self.create_line(
            check_cx - px(4),
            check_cy,
            check_cx - px(1),
            check_cy + px(3),
            check_cx + px(5),
            check_cy - px(3),
            fill=WHITE,
            width=max(1, px(1.6)),
            capstyle="round",
            joinstyle="round",
        )
        self.create_text(
            px(39),
            height / 2,
            anchor="w",
            text=message,
            fill=STAGE_TEXT,
            font=ui_font(9.5, "bold"),
        )
        if action_text and action:
            x1 = width - px(18) - action_width
            self.create_text(
                width - px(16),
                height / 2,
                anchor="e",
                text=action_text,
                fill="#AFC0FF",
                font=ui_font(9.5, "bold"),
            )
            self._action_bounds = (x1 - px(6), px(4), width - px(8), height - px(4))
        self.place(relx=0.5, rely=1.0, anchor="s", y=-px(14))
        self.tk.call("raise", self._w)
        self._after_id = self.after(duration, self.hide)

    def hide(self) -> None:
        self._after_id = None
        self.place_forget()

    def _on_click(self, event) -> None:
        if self._action and _inside(event.x, event.y, self._action_bounds):
            self._action()

    def _on_motion(self, event) -> None:
        if self._action and _inside(event.x, event.y, self._action_bounds):
            self.configure(cursor="hand2")
        else:
            self.configure(cursor="arrow")


class PreviewCanvas(tk.Canvas):
    def __init__(
        self,
        master,
        *,
        empty_art_path: str | os.PathLike[str] | None,
        on_open: Callable[[], None],
        on_zoom: Callable[[int], None] | None = None,
        renderer: Callable[[Image.Image], Image.Image] | None = None,
    ) -> None:
        super().__init__(master, bg=STAGE, bd=0, highlightthickness=0)
        self._on_open = on_open
        self._on_zoom = on_zoom
        self._source: Image.Image | None = None
        self._settings = WatermarkSettings()
        self._renderer = renderer
        self._render_revision = 0
        self._mode = "watermarked"
        self._has_transparency = False
        self._photo: ImageTk.PhotoImage | None = None
        self._base_cache_key: tuple[int, int, int] | None = None
        self._base_cache: Image.Image | None = None
        self._render_key = None
        self._display_rect: tuple[int, int, int, int] | None = None
        self._open_bounds: tuple[int, int, int, int] | None = None
        self._open_button_id: int | None = None
        self._open_hovered = False
        self._draw_after: str | None = None
        self._empty_source: Image.Image | None = None
        self._empty_photo: ImageTk.PhotoImage | None = None
        self._empty_cache_key: tuple[int, int] | None = None
        if empty_art_path and Path(empty_art_path).is_file():
            try:
                with Image.open(empty_art_path) as art:
                    self._empty_source = art.convert("RGBA")
            except OSError:
                self._empty_source = None
        self.bind("<Configure>", self._on_configure)
        self.bind("<Button-1>", self._on_click)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", lambda _e: self.configure(cursor="arrow"))
        self.after(10, self._render_now)

    def set_image(self, image: Image.Image | None) -> None:
        self._source = image
        self._base_cache_key = None
        self._base_cache = None
        self._render_key = None
        if image is not None:
            self._has_transparency = image.mode == "RGBA" and image.getchannel("A").getextrema()[0] < 255
        else:
            self._has_transparency = False
            self._photo = None
        self._schedule_render(immediate=True)

    def set_settings(self, settings: WatermarkSettings) -> None:
        self._settings = settings
        self._render_revision += 1
        self._render_key = None
        self._schedule_render()

    def set_renderer(self, renderer: Callable[[Image.Image], Image.Image] | None) -> None:
        self._renderer = renderer
        self._render_revision += 1
        self._render_key = None
        self._schedule_render()

    def refresh_watermark(self) -> None:
        self._render_revision += 1
        self._render_key = None
        self._schedule_render()

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        self._schedule_render()

    def _on_configure(self, _event=None) -> None:
        self._schedule_render(delay=90)

    def _schedule_render(self, *, immediate: bool = False, delay: int = 45) -> None:
        if self._draw_after:
            self.after_cancel(self._draw_after)
        self._draw_after = self.after(5 if immediate else delay, self._render_now)

    def _render_now(self) -> None:
        self._draw_after = None
        self._draw_scene()

    def _checkerboard(self, width: int, height: int) -> Image.Image:
        square = max(8, px(14))
        board = Image.new("RGB", (width, height), "#E7E0D1")
        draw = ImageDraw.Draw(board)
        dark = "#D5CDBC"
        for y in range(0, height, square):
            row = y // square
            for x in range(0, width, square):
                if (row + (x // square)) % 2:
                    draw.rectangle((x, y, x + square - 1, y + square - 1), fill=dark)
        return board

    def _build_display(self, width: int, height: int) -> Image.Image:
        assert self._source is not None
        cache_key = (id(self._source), width, height)
        if cache_key != self._base_cache_key or self._base_cache is None:
            self._base_cache = self._source.resize((max(1, width), max(1, height)), Image.Resampling.LANCZOS)
            self._base_cache_key = cache_key
        if self._mode == "original":
            display = self._base_cache.copy()
        elif self._renderer is not None:
            display = self._renderer(self._base_cache)
        else:
            display = render_watermark(self._base_cache, self._settings)
        if self._has_transparency:
            background = self._checkerboard(display.width, display.height)
            rgba = display.convert("RGBA")
            background.paste(rgba, mask=rgba.getchannel("A"))
            display = background
        return display.convert("RGBA")

    def _draw_scene(self) -> None:
        self.delete("all")
        width, height = max(1, self.winfo_width()), max(1, self.winfo_height())
        self.create_rectangle(0, 0, width, height, fill=STAGE, outline="")
        step = max(20, px(32))
        dot = max(1, px(1))
        for y in range(step // 2, height, step):
            for x in range(step // 2, width, step):
                self.create_rectangle(x, y, x + dot, y + dot, fill=STAGE_DOT, outline="")

        self._display_rect = None
        self._open_bounds = None
        if self._source is None:
            self._draw_empty(width, height)
            return

        available_w = max(80, width - px(122))
        available_h = max(80, height - px(96))
        fit = min(available_w / self._source.width, available_h / self._source.height, 2.0)
        display_w = max(1, round(self._source.width * fit))
        display_h = max(1, round(self._source.height * fit))
        key = (id(self._source), display_w, display_h, self._render_revision, self._mode)
        if self._photo is None or self._render_key != key:
            display = self._build_display(display_w, display_h)
            self._photo = ImageTk.PhotoImage(display)
            self._render_key = key
        if self._on_zoom:
            self._on_zoom(max(1, round(fit * 100)))

        x = (width - display_w) / 2
        y = (height - display_h) / 2
        self._display_rect = (round(x), round(y), round(x + display_w), round(y + display_h))

        # A warm paper print mat and a quiet, deep shadow.
        margin = px(10)
        shadow = px(9)
        rounded_rect(
            self,
            x - margin + px(2),
            y - margin + shadow,
            x + display_w + margin + px(2),
            y + display_h + margin + shadow,
            px(3),
            fill="#151710",
            outline="",
        )
        rounded_rect(
            self,
            x - margin,
            y - margin,
            x + display_w + margin,
            y + display_h + margin,
            px(3),
            fill="#F5F0E3",
            outline="#F5F0E3",
        )
        self.create_image(x, y, anchor="nw", image=self._photo)
        self.create_rectangle(x, y, x + display_w, y + display_h, outline="#C9C1AF", width=1)

        # Registration / crop marks, a small nod to a print studio.
        arm = px(13)
        offset = px(21)
        mark_color = STAGE_LINE
        for cx, cy, dx, dy in (
            (x - offset, y - offset, 1, 1),
            (x + display_w + offset, y - offset, -1, 1),
            (x - offset, y + display_h + offset, 1, -1),
            (x + display_w + offset, y + display_h + offset, -1, -1),
        ):
            self.create_line(cx, cy, cx + dx * arm, cy, fill=mark_color, width=1)
            self.create_line(cx, cy, cx, cy + dy * arm, fill=mark_color, width=1)

        pill_text = f"{max(1, round(fit * 100))}%"
        pill_w = px(43)
        pill_h = px(22)
        pill_x = width - px(20) - pill_w
        pill_y = height - px(18) - pill_h
        rounded_rect(
            self,
            pill_x,
            pill_y,
            pill_x + pill_w,
            pill_y + pill_h,
            px(11),
            fill=STAGE_SOFT,
            outline=STAGE_LINE,
            width=1,
        )
        self.create_text(
            pill_x + pill_w / 2,
            pill_y + pill_h / 2,
            text=pill_text,
            fill=STAGE_MUTED,
            font=ui_font(8.5),
        )

    def _draw_empty(self, width: int, height: int) -> None:
        compact = height < px(520)
        art_max_w = min(px(500), width * 0.6)
        art_max_h = min(px(280), height * (0.31 if compact else 0.36))
        art_y = max(px(20), height * 0.07)
        if self._empty_source is not None:
            ratio = min(art_max_w / self._empty_source.width, art_max_h / self._empty_source.height)
            art_w = max(1, round(self._empty_source.width * ratio))
            art_h = max(1, round(self._empty_source.height * ratio))
            cache_key = (art_w, art_h)
            if self._empty_cache_key != cache_key or self._empty_photo is None:
                resized = self._empty_source.resize((art_w, art_h), Image.Resampling.LANCZOS)
                self._empty_photo = ImageTk.PhotoImage(resized)
                self._empty_cache_key = cache_key
            self.create_image((width - art_w) / 2, art_y, anchor="n", image=self._empty_photo)
            art_bottom = art_y + art_h
        else:
            art_bottom = art_y + px(180)

        heading_y = min(height - px(215), art_bottom + (px(16) if compact else px(26)))
        self.create_text(
            width / 2,
            heading_y,
            text="给图片留下你的标记",
            fill=STAGE_TEXT,
            font=ui_font(22, "bold"),
        )
        self.create_text(
            width / 2,
            heading_y + px(33),
            text="选择一张本地图片，添加水印后保存。",
            fill=STAGE_MUTED,
            font=ui_font(10.5),
        )

        button_w, button_h = px(184), px(46)
        button_x = (width - button_w) / 2
        button_y = heading_y + px(58)
        self._open_bounds = (round(button_x), round(button_y), round(button_x + button_w), round(button_y + button_h))
        self._open_button_id = rounded_rect(
            self,
            button_x,
            button_y,
            button_x + button_w,
            button_y + button_h,
            px(10),
            fill=COBALT_HOVER if self._open_hovered else COBALT,
            outline="",
            tags="open-button",
        )
        self.create_text(
            width / 2,
            button_y + button_h / 2,
            text="选择本地图片",
            fill=WHITE,
            font=ui_font(11.5, "bold"),
            tags="open-button",
        )
        self.create_text(
            width / 2,
            button_y + button_h + px(20),
            text="所有处理均在此电脑完成，图片不会上传",
            fill=STAGE_MUTED,
            font=ui_font(8.5),
        )

    def _on_click(self, event) -> None:
        if self._source is None and _inside(event.x, event.y, self._open_bounds):
            self._on_open()

    def _on_motion(self, event) -> None:
        if self._source is None and _inside(event.x, event.y, self._open_bounds):
            self.configure(cursor="hand2")
            if not self._open_hovered:
                self._open_hovered = True
                if self._open_button_id is not None:
                    self.itemconfigure(self._open_button_id, fill=COBALT_HOVER)
        else:
            self.configure(cursor="arrow")
            if self._open_hovered:
                self._open_hovered = False
                if self._open_button_id is not None:
                    self.itemconfigure(self._open_button_id, fill=COBALT)

