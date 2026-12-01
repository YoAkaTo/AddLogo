"""Visual tokens for AddLogo's desktop interface."""

from __future__ import annotations

# A warm paper workbench, a darkroom preview mat, and one assertive cobalt ink.
PAPER = "#F2EEE4"
PAPER_HIGH = "#FBF8F0"
PAPER_SOFT = "#E9E3D5"
INK = "#1C1E19"
MUTED = "#737267"
LINE = "#D6D0C1"
LINE_STRONG = "#B9B2A1"
COBALT = "#2046D8"
COBALT_HOVER = "#2D56EC"
COBALT_PRESSED = "#1735AC"
COBALT_SOFT = "#E4E9FF"
STAGE = "#24271F"
STAGE_SOFT = "#2C3026"
STAGE_DOT = "#34382C"
STAGE_LINE = "#555B4B"
STAGE_TEXT = "#F3EFE4"
STAGE_MUTED = "#A9AD9E"
GREEN = "#447A54"
RED = "#B44636"
WHITE = "#FFFFFF"

UI_FONT = "Microsoft YaHei UI"
DISPLAY_FONT = "Georgia"

SCALE = 1.0


def set_scale(value: float) -> None:
    global SCALE
    SCALE = max(0.8, float(value))


def px(value: float) -> int:
    return max(1, int(round(value * SCALE)))


def ui_font(size: float, weight: str = "normal", family: str = UI_FONT) -> tuple[str, int, str]:
    return (family, -px(size), weight)


def display_font(size: float, weight: str = "bold") -> tuple[str, int, str]:
    return (DISPLAY_FONT, -px(size), weight)
