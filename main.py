#!/usr/bin/env python3
"""Bulk File Forge - simple flat file generator.

A simple, flat pygame GUI for bulk-generating test files.
"""

from __future__ import annotations

import math
import os
import random
import string
import subprocess
import sys
import threading
import time
import uuid
from collections import deque
from concurrent.futures import ThreadPoolExecutor

import pygame

# --------------------------------------------------------------------------- #
# Constants                                                                    #
# --------------------------------------------------------------------------- #

APP_TITLE = "Bulk File Forge - file generator"

RANDOM_MODES = (
    "Random bytes (secure, realistic data)",
    "Random bytes (fast)",
    "Readable text (letters and digits)",
    "Fake structured data (JSON / CSV / XML)",
    "Zero-filled (fastest disk stress)",
    "Repeating pattern (max SSD speed)",
)

NAMING_PATTERNS = (
    "Prefix + index (file_0001)",
    "Unique ID (UUIDv4)",
    "Random name",
    "Date + index",
)

UNITS = ("B", "KB", "MB", "GB")

PRESET_BUTTONS = (
    ("10 000 x 512 KB", 10000, 512, "KB", "preset_bolt.png"),
    ("100 x 100 MB", 100, 100, "MB", "preset_box.png"),
    ("1 x 10 GB stress", 1, 10, "GB", "preset_flame.png"),
)

PRESET_EXTENSIONS = (
    ".bin", ".txt", ".json", ".csv", ".log", ".dat", ".xml",
)

PAL = {
    "bg_top": (128, 186, 228),
    "bg_bottom": (216, 237, 250),
    "card": (255, 255, 255),
    "card_top": (255, 255, 255),
    "card_bottom": (229, 241, 250),
    "border": (150, 184, 214),
    "edge_hi": (255, 255, 255),
    "edge_lo": (160, 195, 225),
    "fg": (28, 44, 66),
    "fg_soft": (88, 110, 134),
    "cyan": (34, 116, 205),
    "cyan_dark": (22, 88, 168),
    "emerald": (34, 160, 74),
    "emerald_dark": (24, 122, 58),
    "danger": (214, 62, 50),
    "danger_dark": (172, 40, 32),
    "input_bg": (255, 255, 255),
    "input_border": (162, 192, 220),
    "glass_top": (255, 255, 255),
    "glass_bottom": (222, 238, 250),
    "band_top": (250, 253, 255),
    "band_bottom": (198, 226, 246),
    "title_dark": (16, 38, 64),
    "progress_track": (226, 238, 248),
    "progress_fill_a": (70, 180, 90),
    "progress_fill_b": (24, 130, 60),
    "progress_fill_gloss": (255, 255, 255),
    "shadow": (40, 80, 120),
}

SS = 2  # supersampling factor for anti-aliased glass surfaces


def hexc(value) -> tuple:
    if isinstance(value, (tuple, list)):
        return tuple(value)
    value = value.lstrip("#")
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))


def mix(a: tuple, b: tuple, t: float) -> tuple:
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def with_alpha(color: tuple, alpha: int) -> tuple:
    return (color[0], color[1], color[2], alpha)


def corner_inset(y: int, h: int, radius: int) -> int:
    """Horizontal inset for a rounded-corner row at offset y (0..h-1)."""
    if y < 0 or y >= h or radius <= 0:
        return 0
    if y < radius:
        dy = radius - y - 1
        return radius - int((radius * radius - dy * dy) ** 0.5)
    if y >= h - radius:
        dy = y - (h - radius)
        if dy >= radius:
            return 0
        return radius - int((radius * radius - dy * dy) ** 0.5)
    return 0


def row_insets(y: int, height: int, width: int, radius: int) -> tuple:
    """Left/right x-insets for row y of a width x height rounded rect."""
    left = corner_inset(y, height, radius)
    right = corner_inset(height - 1 - y, height, radius)
    return left, right


_FACE_CACHE: dict = {}
_FACE_ORDER: deque = deque()


def _cache_face(key, surf):
    _FACE_CACHE[key] = surf
    _FACE_ORDER.append(key)
    while len(_FACE_ORDER) > 240:
        _FACE_CACHE.pop(_FACE_ORDER.popleft(), None)
    return surf


# --------------------------------------------------------------------------- #
# Surface builders (per-pixel glass, supersampled)                             #
# --------------------------------------------------------------------------- #

def glass_face_surface(
    w: int,
    h: int,
    top=(248, 252, 255),
    bottom=(206, 228, 245),
    edge=(150, 190, 220),
    radius: int = 10,
    glossy: bool = True,
    shadow: int = 0,
    alpha: int = 255,
) -> pygame.Surface:
    """Aero glass face: vertical gradient clipped to a rounded rect,
    a glossy white highlight in the top half and a 1px edge.
    alpha < 255 makes the face translucent (real glass)."""
    top = tuple(top)
    bottom = tuple(bottom)
    edge = tuple(edge)
    key = ("aero", w, h, top, bottom, edge, radius, glossy, alpha)
    hit = _FACE_CACHE.get(key)
    if hit is not None:
        return hit
    surf = pygame.Surface((max(1, w), max(1, h)), pygame.SRCALPHA)
    rad = max(0, radius)
    gh = max(2, int(h * 0.46)) if (glossy and h >= 8) else 0
    for y in range(h):
        t = y / max(1, h - 1)
        c = mix(top, bottom, t)
        if y < gh:
            s = 0.40 * (1.0 - y / max(1, gh)) ** 1.4
            c = mix(c, (255, 255, 255), s)
        elif y == gh and gh:
            c = mix(c, (255, 255, 255), 0.14)
        if y == 1 and gh:
            c = mix(c, (255, 255, 255), 0.55)
        i_left, i_right = row_insets(y, h, w, rad)
        span = w - i_left - i_right
        if span > 0:
            surf.fill((*c, alpha), (i_left, y, span, 1))
    if rad:
        pygame.draw.rect(surf, (*edge, 255), (0, 0, w, h), 1,
                         border_radius=rad)
    return _cache_face(key, surf)



def card_face_surface(w: int, h: int, radius: int = 12) -> pygame.Surface:
    return glass_face_surface(
        w,
        h,
        top=PAL["card_top"],
        bottom=PAL["card_bottom"],
        edge=PAL["border"],
        radius=radius,
        glossy=True,
        shadow=0,
        alpha=236,
    )


def bg_gradient_surface(w: int, h: int) -> pygame.Surface:
    """Aero background: soft sky-blue vertical gradient with a wide
    white light glow across the upper part of the window."""
    surf = pygame.Surface((w, h))
    top = hexc(PAL["bg_top"])
    bottom = hexc(PAL["bg_bottom"])
    for y in range(h):
        surf.fill(mix(top, bottom, y / max(1, h - 1)), (0, y, w, 1))
    gw, gh = max(2, w // 4), max(2, h // 4)
    glow = pygame.Surface((gw, gh), pygame.SRCALPHA)
    rect = pygame.Rect(-gw // 6, -gh // 2, int(gw * 1.35), int(gh * 0.95))
    pygame.draw.ellipse(glow, (255, 255, 255, 60), rect)
    glow = pygame.transform.smoothscale(glow, (w, h))
    surf.blit(glow, (0, 0))
    return surf



def input_face(w: int, h: int, sides) -> pygame.Surface:
    """Windows 7 textbox face: white fill plus the theme's four-side
    border (sides = (top, right, bottom, left) colors)."""
    if len(sides) and isinstance(sides[0], int):
        sides = (sides, sides, sides, sides)
    sides = tuple(tuple(s) for s in sides)
    key = ("input", w, h, sides)
    hit = _FACE_CACHE.get(key)
    if hit is not None:
        return hit
    surf = pygame.Surface((max(1, w), max(1, h)), pygame.SRCALPHA)
    rad = 2
    for y in range(h):
        i_left, i_right = row_insets(y, h, w, rad)
        span = w - i_left - i_right
        if span > 0:
            surf.fill((255, 255, 255, 255), (i_left, y, span, 1))
    top, right, bottom, left = sides
    if h >= 2 and w >= 2:
        pygame.draw.line(surf, (*top, 255), (1, 0), (max(1, w - 2), 0))
        pygame.draw.line(surf, (*bottom, 255), (1, h - 1),
                         (max(1, w - 2), h - 1))
        for y in range(1, h - 1):
            surf.set_at((0, y), (*left, 255))
            surf.set_at((w - 1, y), (*right, 255))
    else:
        pygame.draw.rect(surf, (*top, 255), (0, 0, w, h), 1)
    return _cache_face(key, surf)


def stops_gradient_surface(w: int, h: int, stops, alpha: int = 255):
    """Vertical gradient from explicit CSS-style color stops.
    stops = ((pos, color), ...); two stops sharing a position create a
    hard step (like the 45% hard stop of the Windows 7 theme)."""
    surf = pygame.Surface((max(1, w), max(1, h)), pygame.SRCALPHA)
    n = len(stops)
    for y in range(h):
        t = y / max(1, h - 1)
        c = stops[0][1]
        for i in range(n - 1):
            p0, c0 = stops[i]
            p1, c1 = stops[i + 1]
            if t <= p0:
                c = c0
                break
            if t < p1:
                f = (t - p0) / max(0.0001, p1 - p0)
                c = mix(c0, c1, f)
                break
        else:
            c = stops[-1][1]
        surf.fill((*c, alpha), (0, y, w, 1))
    return surf


def win7_rim_surface(w: int, h: int, edge, radius: int = 3,
                     rim=(255, 255, 255, 204)) -> pygame.Surface:
    """Windows 7 element edge: 1px white inner rim plus 1px outer
    border (the theme's inset 0 0 0 1px #fffc shadow)."""
    surf = pygame.Surface((max(1, w), max(1, h)), pygame.SRCALPHA)
    pygame.draw.rect(surf, rim, (1, 1, max(1, w - 2), max(1, h - 2)),
                     1, border_radius=max(0, radius - 1))
    pygame.draw.rect(surf, (*tuple(edge), 255), (0, 0, w, h), 1,
                     border_radius=radius)
    return surf


def aa_circle_face(size: int, ring, fill, dot=None, ring_w: int = 2):
    key = ("aacirc", size, tuple(ring), tuple(fill),
           tuple(dot) if dot else None, ring_w)
    hit = _FACE_CACHE.get(key)
    if hit is not None:
        return hit
    ss = 4
    big = pygame.Surface((size * ss, size * ss), pygame.SRCALPHA)
    c = size * ss // 2
    r = size * ss // 2 - ss
    pygame.draw.circle(big, (*fill, 255), (c, c), r)
    pygame.draw.circle(big, (*ring, 255), (c, c), r, ring_w * ss)
    if dot is not None:
        pygame.draw.circle(big, (*dot, 255), (c, c), max(2 * ss, r - 3 * ss))
    surf = pygame.transform.smoothscale(big, (size, size))
    return _cache_face(key, surf)


def aa_check_surface(w: int, h: int, color):
    key = ("chkmark", w, h, tuple(color))
    hit = _FACE_CACHE.get(key)
    if hit is not None:
        return hit
    ss = 4
    big = pygame.Surface((w * ss, h * ss), pygame.SRCALPHA)
    pts = [(4 * ss, 10 * ss), (8 * ss, 15 * ss), (16 * ss, 5 * ss)]
    pygame.draw.lines(big, (*color, 255), False, pts, 3 * ss)
    for p in pts:
        pygame.draw.circle(big, (*color, 255), p, 3 * ss // 2)
    surf = pygame.transform.smoothscale(big, (w, h))
    return _cache_face(key, surf)


def aa_arrow_surface(color):
    key = ("arrowdn", tuple(color))
    hit = _FACE_CACHE.get(key)
    if hit is not None:
        return hit
    ss = 4
    big = pygame.Surface((12 * ss, 8 * ss), pygame.SRCALPHA)
    pygame.draw.polygon(big, (*color, 255),
                        [(0, 0), (12 * ss - 1, 0), (6 * ss, 7 * ss)])
    surf = pygame.transform.smoothscale(big, (12, 8))
    return _cache_face(key, surf)


def radio_face(size: int, state: str):
    """Windows 7 radio well (7.css): light circle with the theme's
    inset shadows; hover tints the border sky blue."""
    key = ("radio", size, state)
    hit = _FACE_CACHE.get(key)
    if hit is not None:
        return hit
    if state == "hover":
        bg, edge = (233, 247, 254), (60, 127, 177)
        inner, tl = (222, 249, 250), (121, 198, 249)
        br, soft = (198, 233, 252), (177, 223, 253)
    else:
        bg, edge = (246, 246, 246), (142, 143, 143)
        inner, tl = (244, 244, 244), (174, 174, 174)
        br, soft = (221, 221, 221), (204, 204, 204)
    ss = 4
    big = pygame.Surface((size * ss, size * ss), pygame.SRCALPHA)
    c = size * ss // 2
    r = size * ss // 2 - ss
    pygame.draw.circle(big, (*bg, 255), (c, c), r)
    pygame.draw.circle(big, (*soft, 110), (c, c), r - 2 * ss, 2 * ss)
    pygame.draw.circle(big, (*inner, 255), (c, c), r - ss, ss)
    pygame.draw.arc(big, (*tl, 255),
                    (ss, ss, size * ss - 2 * ss, size * ss - 2 * ss),
                    0.6, 2.6, ss)
    pygame.draw.arc(big, (*br, 255),
                    (ss, ss, size * ss - 2 * ss, size * ss - 2 * ss),
                    3.7, 5.7, ss)
    pygame.draw.circle(big, (*edge, 255), (c, c), r, ss)
    face = pygame.transform.smoothscale(big, (size, size))
    return _cache_face(key, face)


def radio_dot_surface(size: int):
    """The checked radio dot: #7cd3eb center with #27506d rim."""
    key = ("radiodot", size)
    hit = _FACE_CACHE.get(key)
    if hit is not None:
        return hit
    ss = 4
    big = pygame.Surface((size * ss, size * ss), pygame.SRCALPHA)
    c = size * ss // 2
    r = size * ss // 2 - ss
    pygame.draw.circle(big, (39, 80, 109, 255), (c, c), r)
    pygame.draw.circle(big, (124, 211, 235, 255), (c, c),
                       max(2 * ss, r - ss))
    pygame.draw.circle(big, (22, 99, 143, 255), (c - ss, c + ss),
                       max(ss, r - 3 * ss), ss)
    face = pygame.transform.smoothscale(big, (size, size))
    return _cache_face(key, face)


def dropdown_arrow_surface(color):
    """The stepped pixel arrow of the Windows 7 dropdown (7.css svg)."""
    key = ("ddarrow", tuple(color))
    hit = _FACE_CACHE.get(key)
    if hit is not None:
        return hit
    surf = pygame.Surface((7, 4), pygame.SRCALPHA)
    for y, ww in enumerate((7, 5, 3, 1)):
        x0 = (7 - ww) // 2
        surf.fill((*color, 255), (x0, y, ww, 1))
    return _cache_face(key, surf)


def scroll_arrow_surface(up: bool, color):
    key = ("sbarrow", up, tuple(color))
    hit = _FACE_CACHE.get(key)
    if hit is not None:
        return hit
    base = aa_arrow_surface(color)
    if up:
        base = pygame.transform.flip(base, False, True)
    return _cache_face(key, base)


def _scroll_grip_surface() -> pygame.Surface:
    """The 9x10 grip-dot dash pattern of the Windows 7 scrollbar thumb
    (pixel values from the 7.css theme asset)."""
    key = ("w7grip",)
    hit = _FACE_CACHE.get(key)
    if hit is not None:
        return hit
    surf = pygame.Surface((9, 10), pygame.SRCALPHA)
    dash_top = (54, 96, 123, 117, 119, 146, 176)
    dash_low = (103, 162, 176, 176, 177, 187, 203)
    for y0 in (1, 4, 7):
        for i, v in enumerate(dash_top):
            surf.set_at((1 + i, y0), (v, v, v, 255))
        for i, v in enumerate(dash_low):
            surf.set_at((1 + i, y0 + 1), (v, v, v, 255))
    return _cache_face(key, surf)


def win7_scroll_thumb(w: int, h: int, state: str) -> pygame.Surface:
    """Windows 7 scrollbar thumb.
    normal: 7.css theme gradient (hard stop at 45%) with the classic
            grip dots, gray border and white inner rim.
    hot:    pixel-measured hot thumb (horizontal gradient, darker
            border, blue accent lines on top and bottom)."""
    key = ("w7thumb", w, h, state)
    hit = _FACE_CACHE.get(key)
    if hit is not None:
        return hit
    w, h = max(3, w), max(3, h)
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    if state in ("hot", "active"):
        # 7.css thumb states: hover is a light blue hard-stop gradient
        # (#eaf6fd 45% / #bee6fd) with the hover border #3c7fb1;
        # active (dragging) uses #c4e5f6 45% / #98d1ef with #6d91ab.
        # Both keep the grip dots and the white inner rim.
        if state == "hot":
            border = (60, 127, 177)
            left, right = (234, 246, 253), (190, 230, 253)
        else:
            border = (109, 145, 171)
            left, right = (196, 229, 246), (152, 209, 239)
        for x in range(1, w - 1):
            c = left if (x - 1) / max(1, w - 3) < 0.45 else right
            pygame.draw.line(surf, c, (x, 1), (x, h - 2))
        pygame.draw.rect(surf, border, (0, 0, w, h), 1)
        pygame.draw.rect(surf, (255, 255, 255, 204),
                         (1, 1, w - 2, h - 2), 1)
        if w >= 11 and h >= 14:
            surf.blit(_scroll_grip_surface(),
                      ((w - 9) // 2, (h - 10) // 2))
    else:
        border = (142, 143, 143)
        for x in range(1, w - 1):
            t = (x - 1) / max(1, w - 3)
            if t < 0.45:
                c = (242, 242, 242)
            else:
                c = mix((235, 235, 235), (207, 207, 207),
                        (t - 0.45) / 0.55)
            pygame.draw.line(surf, c, (x, 1), (x, h - 2))
        pygame.draw.rect(surf, border, (0, 0, w, h), 1)
        pygame.draw.rect(surf, (255, 255, 255, 204),
                         (1, 1, w - 2, h - 2), 1)
        if w >= 11 and h >= 14:
            surf.blit(_scroll_grip_surface(),
                      ((w - 9) // 2, (h - 10) // 2))
    return _cache_face(key, surf)


def checkbox_face(w: int, h: int, state: str):
    """Windows 7 checkbox well: light face with the theme's inset
    shadows; hover tints it sky blue (7.css tokens)."""
    key = ("chkbox", w, h, state)
    hit = _FACE_CACHE.get(key)
    if hit is not None:
        return hit
    if state == "checked":
        state = "normal"
    if state == "hover":
        bg, edge = (233, 247, 254), (60, 127, 177)
        inner, tl = (222, 249, 250), (121, 198, 249)
        br, soft = (198, 233, 252), (177, 223, 253)
    else:
        bg, edge = (246, 246, 246), (142, 143, 143)
        inner, tl = (244, 244, 244), (174, 174, 174)
        br, soft = (221, 221, 221), (204, 204, 204)
    ss = 4
    big = pygame.Surface((w * ss, h * ss), pygame.SRCALPHA)
    pygame.draw.rect(big, (*bg, 255), (0, 0, w * ss, h * ss),
                     border_radius=2 * ss)
    pygame.draw.rect(big, (*soft, 110),
                     (2 * ss, 2 * ss, w * ss - 4 * ss, h * ss - 4 * ss),
                     2 * ss, border_radius=ss)
    pygame.draw.rect(big, (*inner, 255),
                     (ss, ss, w * ss - 2 * ss, h * ss - 2 * ss), ss)
    pygame.draw.line(big, (*tl, 255), (2 * ss, 2 * ss),
                     (w * ss - 2 * ss, 2 * ss), ss)
    pygame.draw.line(big, (*tl, 255), (2 * ss, 2 * ss),
                     (2 * ss, h * ss - 2 * ss), ss)
    pygame.draw.line(big, (*br, 255), (2 * ss, h * ss - 2 * ss),
                     (w * ss - 2 * ss, h * ss - 2 * ss), ss)
    pygame.draw.line(big, (*br, 255), (w * ss - 2 * ss, 2 * ss),
                     (w * ss - 2 * ss, h * ss - 2 * ss), ss)
    pygame.draw.rect(big, (*edge, 255), (0, 0, w * ss, h * ss),
                     ss, border_radius=2 * ss)
    face = pygame.transform.smoothscale(big, (w, h))
    return _cache_face(key, face)


_SWEEP_BANDS: dict = {}
_WELCOME_BANDS: dict = {}


def aero_sweep_band(h: int) -> pygame.Surface:
    """Soft 26px light band that glides across a button on hover-in
    (Frutiger Aero glass light-play)."""
    hit = _SWEEP_BANDS.get(h)
    if hit is not None:
        return hit
    w = 26
    surf = pygame.Surface((w, max(1, h)), pygame.SRCALPHA)
    for x in range(w):
        f = 1.0 - abs(x - w / 2) / (w / 2)
        a = int(52 * f * f)
        if a > 0:
            surf.fill((255, 255, 255, a), (x, 0, 1, max(1, h)))
    _SWEEP_BANDS[h] = surf
    return surf


def welcome_sweep_band(h: int) -> pygame.Surface:
    """One-shot diagonal light sweep that glides across the whole glass
    window right after the fade-in."""
    hit = _WELCOME_BANDS.get(h)
    if hit is not None:
        return hit
    w = 340
    slope = int(h * 0.5)
    surf = pygame.Surface((w + slope + 4, max(1, h)), pygame.SRCALPHA)
    for x in range(w):
        f = 1.0 - abs(x - w / 2) / (w / 2)
        a = int(58 * f * f)
        if a > 0:
            pygame.draw.line(surf, (255, 255, 255, a), (x, 0),
                             (x - slope, h))
    _WELCOME_BANDS[h] = surf
    return surf


def scrollbar_track_surface(w: int, h: int) -> pygame.Surface:
    """Windows 7 scrollbar track: light horizontal gradient
    (#e5e5e5 to #f0f0f0 over the first 20%) with thin border lines."""
    key = ("sbtrack", w, h)
    hit = _FACE_CACHE.get(key)
    if hit is not None:
        return hit
    surf = pygame.Surface((max(1, w), max(1, h)), pygame.SRCALPHA)
    span = max(1, int(w * 0.2))
    for x in range(w):
        c = mix((229, 229, 229), (240, 240, 240), min(1.0, x / span))
        surf.fill((*c, 255), (x, 0, 1, h))
    pygame.draw.line(surf, (204, 210, 217, 255), (0, 0), (0, h - 1))
    pygame.draw.line(surf, (204, 210, 217, 255),
                     (w - 1, 0), (w - 1, h - 1))
    return _cache_face(key, surf)


def _asset_path(name: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "assets", name)


_icon_cache: dict = {}


def icon_surface(name: str, size: int | None = None) -> pygame.Surface:
    key = (name, size)
    if key in _icon_cache:
        return _icon_cache[key]
    path = _asset_path(name)
    try:
        surf = pygame.image.load(path).convert_alpha()
    except Exception:
        surf = pygame.Surface((size or 24, size or 24), pygame.SRCALPHA)
    if size is not None and surf.get_size() != (size, size):
        surf = pygame.transform.smoothscale(surf, (size, size))
    _icon_cache[key] = surf
    return surf


def app_icon() -> pygame.Surface:
    return icon_surface("app_icon.png", 64)


_native_icon_handles: dict = {}


def _windows_icon_handles() -> tuple:
    """Load big/small HICONs from the .ico file (cached)."""
    if "big" in _native_icon_handles:
        return _native_icon_handles["big"], _native_icon_handles["small"]
    big = small = 0
    try:
        import ctypes
        path = _asset_path("app_icon.ico")
        LR_LOADFROMFILE = 0x00000010
        IMAGE_ICON = 1
        big = ctypes.windll.user32.LoadImageW(
            None, path, IMAGE_ICON, 64, 64, LR_LOADFROMFILE)
        small = ctypes.windll.user32.LoadImageW(
            None, path, IMAGE_ICON, 16, 16, LR_LOADFROMFILE)
    except Exception:
        big = small = 0
    _native_icon_handles["big"] = big
    _native_icon_handles["small"] = small
    return big, small


def apply_native_window_icon():
    """Set the title-bar/taskbar icon through WM_SETICON.

    SDL's own icon handling can render a black square in the Windows
    taskbar; loading the .ico directly gives correct alpha blending."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        hwnd = pygame.display.get_wm_info().get("window")
        if not hwnd:
            return
        WM_SETICON = 0x0080
        ICON_BIG = 1
        ICON_SMALL = 0
        big, small = _windows_icon_handles()
        if big:
            ctypes.windll.user32.SendMessageW(
                hwnd, WM_SETICON, ICON_BIG, big)
        if small:
            ctypes.windll.user32.SendMessageW(
                hwnd, WM_SETICON, ICON_SMALL, small)
    except Exception:
        pass


# --------------------------------------------------------------------------- #
# Fonts & text cache                                                           #
# --------------------------------------------------------------------------- #

class FontBank:
    _cache: dict = {}

    @classmethod
    def get(cls, size: int, bold: bool = False) -> pygame.font.Font:
        key = (size, bold)
        if key not in cls._cache:
            try:
                font = pygame.font.SysFont(
                    "segoeui,segoe ui,arial,verdana,helvetica,dejavusans,"
                    "sans-serif", size, bold=bold)
            except Exception:
                font = pygame.font.Font(None, size)
            cls._cache[key] = font
        return cls._cache[key]


class TextCache:
    _cache: dict = {}
    _order: deque = deque()
    cap = 800

    @classmethod
    def render(cls, text: str, size: int, bold: bool = False,
               color=(30, 52, 74)) -> pygame.Surface:
        key = (text, size, bold, tuple(color))
        hit = cls._cache.get(key)
        if hit is not None:
            return hit
        surf = FontBank.get(size, bold).render(text, True, color)
        cls._cache[key] = surf
        cls._order.append(key)
        while len(cls._order) > cls.cap:
            old = cls._order.popleft()
            cls._cache.pop(old, None)
        return surf

    @classmethod
    def ink(cls, text: str, size: int, bold: bool = False) -> pygame.Rect:
        """Bounding box of the actual glyph ink inside the rendered
        surface, so text can be centered on what is really visible."""
        key = (text, size, bold, "ink")
        hit = cls._cache.get(key)
        if hit is not None:
            return hit
        rect = cls.render(text, size, bold).get_bounding_rect()
        cls._cache[key] = rect
        cls._order.append(key)
        while len(cls._order) > cls.cap:
            old = cls._order.popleft()
            cls._cache.pop(old, None)
        return rect


def draw_text(surf, text, pos, size=14, bold=False, color=(30, 52, 74)):
    surf.blit(TextCache.render(text, size, bold, tuple(color)), pos)


def wrap_text(text: str, size: int, max_w: int, bold=False) -> list:
    words = text.split()
    lines = []
    cur = ""
    for word in words:
        trial = (cur + " " + word).strip()
        if FontBank.get(size, bold).size(trial)[0] <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines or [""]


_HALO_CACHE: dict = {}


def title_halo(text: str, size: int, bold: bool, alpha: int = 120):
    """Pre-blurred white glow rendered behind the hero title."""
    key = (text, size, bold, alpha)
    hit = _HALO_CACHE.get(key)
    if hit is not None:
        return hit
    ts = TextCache.render(text, size, bold, (255, 255, 255))
    small = pygame.transform.smoothscale(
        ts, (max(1, ts.get_width() // 4), max(1, ts.get_height() // 4)))
    halo = pygame.transform.smoothscale(small, ts.get_size())
    halo.set_alpha(alpha)
    _HALO_CACHE[key] = halo
    return halo


# --------------------------------------------------------------------------- #
# Widgets                                                                      #
# --------------------------------------------------------------------------- #

def button_face(w: int, h: int, kind: str, state: str) -> pygame.Surface:
    """Windows 7 command button: hard-stop gradient at 45%, 1px white
    inner rim and the theme border colors per state (7.css tokens)."""
    key = ("btn", w, h, kind, state)
    hit = _FACE_CACHE.get(key)
    if hit is not None:
        return hit
    base = GlassButton.kinds[kind]
    if kind == "glass":
        if state == "disabled":
            stops = ((0.0, (244, 244, 244)), (1.0, (244, 244, 244)))
            edge = (173, 178, 181)
        elif state == "hover":
            stops = ((0.0, (234, 246, 253)), (0.45, (234, 246, 253)),
                     (0.45, (190, 230, 253)), (1.0, (167, 217, 245)))
            edge = (60, 127, 177)
        elif state == "pressed":
            stops = ((0.0, (229, 244, 252)), (0.3, (196, 229, 246)),
                     (0.5, (196, 229, 246)), (0.5, (152, 209, 239)),
                     (1.0, (104, 179, 219)))
            edge = (109, 145, 171)
        else:
            stops = ((0.0, (242, 242, 242)), (0.45, (242, 242, 242)),
                     (0.45, (235, 235, 235)), (1.0, (207, 207, 207)))
            edge = (142, 143, 143)
        face = stops_gradient_surface(w, h, stops)
        face.blit(win7_rim_surface(w, h, edge, radius=3), (0, 0))
        return _cache_face(key, face)
    cap = mix(base["top"], (255, 255, 255), 0.30)
    if state == "disabled":
        stops = ((0.0, (229, 233, 238)), (1.0, (229, 233, 238)))
        edge = (204, 210, 218)
    elif state == "hover":
        hi_t = mix(base["top"], (255, 255, 255), 0.22)
        hi_b = mix(base["bottom"], (255, 255, 255), 0.10)
        stops = ((0.0, hi_t), (0.45, hi_t), (0.45, hi_b), (1.0, hi_b))
        edge = mix(base["edge"], (0, 0, 0), 0.08)
    elif state == "pressed":
        lo_t = mix(base["bottom"], (0, 0, 0), 0.06)
        lo_b = mix(base["bottom"], (0, 0, 0), 0.14)
        stops = ((0.0, lo_t), (0.45, lo_t), (0.45, lo_b), (1.0, lo_b))
        edge = mix(base["edge"], (0, 0, 0), 0.18)
    else:
        stops = ((0.0, cap), (0.45, cap), (0.45, base["top"]),
                 (1.0, base["bottom"]))
        edge = base["edge"]
    face = stops_gradient_surface(w, h, stops)
    face.blit(win7_rim_surface(w, h, edge, radius=3,
                               rim=(255, 255, 255, 130)), (0, 0))
    return _cache_face(key, face)


class GlassButton:
    kinds = {
        "glass": {"top": (253, 255, 255), "bottom": (219, 236, 250),
                  "edge": (146, 178, 208), "text": (28, 44, 66)},
        "green": {"top": (92, 184, 100), "bottom": (40, 142, 66),
                  "edge": (24, 104, 46), "text": (255, 255, 255)},
        "red": {"top": (232, 112, 98), "bottom": (198, 54, 46),
                "edge": (150, 36, 30), "text": (255, 255, 255)},
    }

    def __init__(self, app, label, size=(160, 34), kind="glass",
                 icon=None, icon_disabled=None, on_click=None,
                 text_size=17, bold=True):
        self.app = app
        self.label = label
        self.size = size
        self.kind = kind
        self.icon = icon
        self.icon_disabled = icon_disabled
        self.on_click = on_click
        self.text_size = text_size
        self.bold = bold
        self.enabled = True
        self.visible = True
        self.rect = pygame.Rect(0, 0, *size)
        self.hover = False
        self.pressed = False
        self._faces: dict = {}

    def set_enabled(self, value: bool):
        self.enabled = bool(value)

    def set_label(self, label: str):
        if label != self.label:
            self.label = label
            self._faces.clear()

    def set_icon(self, icon, icon_disabled=None):
        self.icon = icon
        self.icon_disabled = icon_disabled
        self._faces.clear()

    def face(self, w: int, h: int, state: str) -> pygame.Surface:
        return button_face(w, h, self.kind, state)

    def text_color(self) -> tuple:
        if not self.enabled:
            return (131, 131, 131)
        return self.kinds[self.kind]["text"]

    def draw(self, surf):
        if not self.visible:
            return
        w, h = self.rect.size
        # 7.css layering: base background, hover overlay (::before) and
        # pressed overlay (::after), each with its own opacity fade
        # (0.3s in, 1s linear out for hover).
        htarget = 1.0 if (self.hover and self.enabled) else 0.0
        prev = getattr(self, "hover_t", 0.0)
        hrate = 14.0 if htarget > prev else 3.5
        self.hover_t = prev + (htarget - prev) * \
            min(1.0, self.app.dt * hrate)
        ptarget = 1.0 if (self.pressed and self.enabled) else 0.0
        pprev = getattr(self, "press_t", 0.0)
        prate = 18.0 if ptarget > pprev else 12.0
        self.press_t = pprev + (ptarget - pprev) * \
            min(1.0, self.app.dt * prate)
        # Frutiger Aero light-play: on every hover-in one soft light
        # band glides across the glass face.
        was_hover = getattr(self, "_was_hover", False)
        if self.hover and self.enabled and not was_hover:
            self.sweeping = True
            self.sweep_t = 0.0
        self._was_hover = self.hover
        face = self.face(w, h, "disabled" if not self.enabled else "normal")
        if self.enabled:
            # work on a copy: the cached face must never be mutated
            face = face.copy()
            if self.hover_t > 0.02:
                ov = self.face(w, h, "hover").copy()
                ov.set_alpha(int(255 * max(0.0, min(1.0, self.hover_t))))
                face.blit(ov, (0, 0))
            if self.press_t > 0.02:
                ov = self.face(w, h, "pressed").copy()
                ov.set_alpha(int(255 * max(0.0, min(1.0, self.press_t))))
                face.blit(ov, (0, 0))
        shadow_off = 1 if (self.pressed and self.enabled) else 0
        surf.blit(face, (self.rect.x, self.rect.y + shadow_off))
        if getattr(self, "sweeping", False) and self.enabled:
            self.sweep_t = getattr(self, "sweep_t", 0.0) + \
                self.app.dt * 2.4
            band = aero_sweep_band(h)
            clip = surf.get_clip()
            surf.set_clip(self.rect)
            sx = self.rect.x - band.get_width() + \
                int(self.sweep_t * (w + band.get_width() * 2))
            surf.blit(band, (sx, self.rect.y))
            surf.set_clip(clip)
            if self.sweep_t >= 1.0:
                self.sweeping = False
        icon = self.icon if (self.icon is not None and self.enabled) \
            else None
        text_surf = TextCache.render(self.label, self.text_size, self.bold,
                                     self.text_color())
        ink = TextCache.ink(self.label, self.text_size, self.bold)
        total_w = text_surf.get_width()
        if icon is not None:
            total_w += icon.get_width() + 8
        x = self.rect.x + (w - total_w) // 2
        y = self.rect.centery - ink.h // 2 - ink.y + shadow_off
        if icon is not None:
            iy = self.rect.centery - icon.get_height() // 2 + shadow_off
            surf.blit(icon, (x, iy))
            x += icon.get_width() + 8
        surf.blit(text_surf, (x, y))

    def handle(self, event, pos) -> bool:
        if not self.visible or not self.enabled:
            return False
        if event.type == pygame.MOUSEMOTION:
            self.hover = self.rect.collidepoint(pos)
            return False
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(pos):
                self.pressed = True
                return True
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            was = self.pressed
            self.pressed = False
            if was and self.rect.collidepoint(pos):
                if self.on_click:
                    self.on_click()
                return True
        return False


class TextEntry:
    def __init__(self, app, value="", width=140, numeric=False):
        self.app = app
        self.value = value
        self.width = width
        self.height = 30
        self.numeric = numeric
        self.rect = pygame.Rect(0, 0, width, self.height)
        self.focused = False
        self.hover = False
        self.hover_t = 0.0
        self.caret = len(value)
        self.blink = 0.0

    NORMAL_SIDES = ((171, 173, 179), (219, 223, 230),
                    (227, 233, 239), (226, 227, 234))
    HOVER_SIDES = ((87, 148, 191), (183, 213, 234),
                   (199, 226, 241), (197, 218, 237))
    FOCUS_SIDES = ((61, 123, 173), (164, 201, 227),
                   (183, 217, 237), (181, 207, 231))

    def current_sides(self):
        if self.focused:
            return self.FOCUS_SIDES
        # 7.css: border-color fades to the hover tint (0.3s in, 0.5s out)
        t = getattr(self, "hover_t", 0.0)
        t = round(max(0.0, min(1.0, t)) * 8) / 8
        if t <= 0.0:
            return self.NORMAL_SIDES
        if t >= 1.0:
            return self.HOVER_SIDES
        return tuple(tuple(int(round(a[c] + (b[c] - a[c]) * t))
                           for c in range(3))
                     for a, b in zip(self.NORMAL_SIDES, self.HOVER_SIDES))

    def _update_hover(self):
        target = 1.0 if (self.hover and not self.focused) else 0.0
        prev = getattr(self, "hover_t", 0.0)
        rate = 6.7 if target > prev else 2.0
        self.hover_t = prev + (target - prev) * min(1.0, self.app.dt * rate)

    def face(self, w: int, h: int) -> pygame.Surface:
        return input_face(w, h, self.current_sides())

    def draw(self, surf):
        w, h = self.rect.size
        self._update_hover()
        surf.blit(self.face(w, h), self.rect.topleft)
        text_surf = TextCache.render(self.value, 17, False, PAL["fg"])
        max_text_w = w - 16
        shown = self.value
        if text_surf.get_width() > max_text_w:
            while shown and FontBank.get(17).size(shown)[0] > max_text_w:
                shown = shown[1:]
            text_surf = TextCache.render("..." + shown, 17, False, PAL["fg"])
        eink = TextCache.ink(shown, 17, False)
        ty = self.rect.centery - eink.h // 2 - eink.y
        surf.blit(text_surf, (self.rect.x + 8, ty))
        if self.focused:
            self.blink += self.app.clock.get_time() / 1000.0
            if (self.blink % 1.0) < 0.55:
                cw = FontBank.get(17).size(self.value[:self.caret])[0]
                cx = min(self.rect.x + 8 + cw, self.rect.right - 6)
                pygame.draw.line(
                    surf, hexc(PAL["cyan_dark"]),
                    (cx, self.rect.y + 6), (cx, self.rect.bottom - 6), 2,
                )

    def handle(self, event, pos) -> bool:
        if event.type == pygame.MOUSEMOTION:
            self.hover = self.rect.collidepoint(pos)
            return False
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.focused = self.rect.collidepoint(pos)
            return self.focused
        if not self.focused:
            return False
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_BACKSPACE:
                self.value = self.value[: max(0, self.caret - 1)]
                self.caret = max(0, self.caret - 1)
                return True
            if event.key == pygame.K_DELETE:
                self.value = self.value[:self.caret] + self.value[self.caret + 1:]
                return True
            if event.key == pygame.K_LEFT:
                self.caret = max(0, self.caret - 1)
                return True
            if event.key == pygame.K_RIGHT:
                self.caret = min(len(self.value), self.caret + 1)
                return True
            if event.key == pygame.K_HOME:
                self.caret = 0
                return True
            if event.key == pygame.K_END:
                self.caret = len(self.value)
                return True
            if event.key == pygame.K_v and event.mod & pygame.KMOD_CTRL:
                try:
                    text = pygame.scrap.get_text()
                    if text:
                        self._insert(text)
                except Exception:
                    pass
                return True
            if event.unicode and event.unicode.isprintable():
                ch = event.unicode
                if self.numeric and ch not in "0123456789.":
                    return True
                self._insert(ch)
                return True
        return False

    def _insert(self, text: str):
        if self.numeric:
            text = "".join(c for c in text if c in "0123456789.")
        self.value = self.value[:self.caret] + text + self.value[self.caret:]
        self.caret += len(text)


class Dropdown:
    def __init__(self, app, options, index=0, width=230, on_change=None):
        self.app = app
        self.options = list(options)
        self.index = index
        self.width = width
        self.height = 30
        self.on_change = on_change
        self.rect = pygame.Rect(0, 0, width, self.height)
        self.open = False
        self.open_t = 0.0
        self.hover = False
        self.hover_t = 0.0
        self.press_t = 0.0

    @property
    def value(self) -> str:
        idx = max(0, min(int(self.index), len(self.options) - 1))
        return self.options[idx]

    def set(self, value: str):
        if value in self.options and value != self.value:
            self.index = int(self.options.index(value))
            if self.on_change:
                self.on_change(value)

    def face(self, w: int, h: int) -> pygame.Surface:
        # 7.css: a select uses the same element gradient as buttons
        return button_face(w, h, "glass", "normal")

    def _update_face_t(self):
        htarget = 1.0 if self.hover else 0.0
        prev = getattr(self, "hover_t", 0.0)
        hrate = 14.0 if htarget > prev else 3.5
        self.hover_t = prev + (htarget - prev) * \
            min(1.0, self.app.dt * hrate)
        ptarget = 1.0 if self.open else 0.0
        pprev = getattr(self, "press_t", 0.0)
        prate = 18.0 if ptarget > pprev else 12.0
        self.press_t = pprev + (ptarget - pprev) * \
            min(1.0, self.app.dt * prate)

    def draw(self, surf):
        w, h = self.rect.size
        self._update_face_t()
        face = self.face(w, h).copy()
        if self.hover_t > 0.02:
            ov = button_face(w, h, "glass", "hover").copy()
            ov.set_alpha(int(255 * max(0.0, min(1.0, self.hover_t))))
            face.blit(ov, (0, 0))
        if self.press_t > 0.02:
            ov = button_face(w, h, "glass", "pressed").copy()
            ov.set_alpha(int(255 * max(0.0, min(1.0, self.press_t))))
            face.blit(ov, (0, 0))
            # 7.css el-sd-a: inset 1px 1px 0 #0003, inset -1px 1px 0 #0001
            sd = pygame.Surface((w, h), pygame.SRCALPHA)
            sd.fill((0, 0, 0, 51), (1, 1, w - 2, 1))
            sd.fill((0, 0, 0, 51), (1, 1, 1, h - 2))
            sd.fill((0, 0, 0, 26), (w - 2, 1, 1, h - 2))
            sd.set_alpha(int(255 * max(0.0, min(1.0, self.press_t))))
            face.blit(sd, (0, 0))
        surf.blit(face, self.rect.topleft)
        text_surf = TextCache.render(self.value, 16, False, PAL["fg"])
        dink = TextCache.ink(self.value, 16, False)
        ty = self.rect.centery - dink.h // 2 - dink.y
        surf.blit(text_surf, (self.rect.x + 10, ty))
        surf.blit(dropdown_arrow_surface((0, 0, 0)),
                  (self.rect.right - 12, self.rect.centery - 2))
        if self.open:
            # 7.css select:focus: inset 0 0 0 2px #98d1ef plus a 1px
            # dotted #000 outline at -4px offset.
            ring = pygame.Surface((w, h), pygame.SRCALPHA)
            pygame.draw.rect(ring, (152, 209, 239, 255),
                             (2, 2, w - 4, h - 4), 2, border_radius=3)
            d = pygame.Rect(4, 4, w - 8, h - 8)
            for x in range(d.x, d.right - 1, 2):
                ring.set_at((x, d.y), (0, 0, 0, 255))
                ring.set_at((x, d.bottom - 1), (0, 0, 0, 255))
            for y in range(d.y + 1, d.bottom - 1, 2):
                ring.set_at((d.x, y), (0, 0, 0, 255))
                ring.set_at((d.right - 1, y), (0, 0, 0, 255))
            surf.blit(ring, self.rect.topleft)

    def draw_list(self, surf):
        target = 1.0 if self.open else 0.0
        self.open_t = getattr(self, "open_t", 0.0) + \
            (target - getattr(self, "open_t", 0.0)) * \
            min(1.0, self.app.dt * 9.0)
        t = getattr(self, "open_t", 0.0)
        if t <= 0.02:
            return
        line_h = 30
        list_h = min(len(self.options), 6) * line_h + 2
        # Real Win7: the popup sits flush against the open button.
        list_rect = pygame.Rect(
            self.rect.x, self.rect.bottom - 1, self.width, list_h)
        # 7.css listbox: square white panel, 1px #c0c1cd border and a
        # subtle 4px offset drop shadow (4px 4px 3px -2px #999).
        shadow = pygame.Surface((self.width + 8, list_h + 8),
                                pygame.SRCALPHA)
        pygame.draw.rect(shadow, (153, 153, 153, 110),
                         (4, 4, self.width, list_h))
        surf.blit(shadow, (list_rect.x, list_rect.y))
        panel = pygame.Surface((self.width, list_h), pygame.SRCALPHA)
        pygame.draw.rect(panel, (255, 255, 255, 255),
                         (0, 0, self.width, list_h))
        pygame.draw.rect(panel, (192, 193, 205, 255),
                         (0, 0, self.width, list_h), 1)
        mouse = pygame.mouse.get_pos()
        mouse = (mouse[0], mouse[1] + self.app.scroll)
        for i, opt in enumerate(self.options[:6]):
            item = pygame.Rect(1, 1 + i * line_h, self.width - 2, line_h)
            # 7.css: hovered and selected options get a full-width
            # #2a90ff bar with white text.
            hit = item.move(list_rect.topleft).collidepoint(mouse)
            if hit or i == self.index:
                pygame.draw.rect(panel, (42, 144, 255, 255), item)
            color = (255, 255, 255) if (hit or i == self.index) \
                else (34, 34, 34)
            ts = TextCache.render(opt, 16, False, color)
            oink = TextCache.ink(opt, 16, False)
            panel.blit(ts, (item.x + 8,
                            item.centery - oink.h // 2 - oink.y))
        if t < 0.98:
            panel.set_alpha(int(255 * t))
        # ease-out-back: the popup overshoots by ~1px and settles, like
        # a real Win7 menu unrolling.
        since = getattr(self, "open_since", 0)
        p = min(1.0, (pygame.time.get_ticks() - since) / 170.0)
        c1 = 1.70158
        e = 1.0 + (c1 + 1.0) * (p - 1.0) ** 3 + c1 * (p - 1.0) ** 2
        surf.blit(panel, (list_rect.x, list_rect.y + int((1.0 - e) * -16)))

    def list_rect(self) -> pygame.Rect:
        list_h = min(len(self.options), 6) * 30 + 2
        return pygame.Rect(self.rect.x, self.rect.bottom - 1, self.width,
                           list_h)

    def handle(self, event, pos) -> bool:
        if event.type == pygame.MOUSEMOTION:
            self.hover = self.rect.collidepoint(pos)
            return False
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.open:
                if self.list_rect().collidepoint(pos):
                    # pos[1] carries the float scroll offset, so floor
                    # division yields a float -> must coerce to int or
                    # options[float] raises TypeError (real crash).
                    idx = int((pos[1] - (self.list_rect().y + 1)) // 30)
                    if 0 <= idx < len(self.options):
                        old = self.value
                        self.index = idx
                        if self.on_change and self.value != old:
                            self.on_change(self.value)
                self.open = False
                return True
            if self.rect.collidepoint(pos):
                self.open = True
                self.open_since = pygame.time.get_ticks()
                return True
        return False


class Checkbox:
    def __init__(self, app, label, checked=False, on_toggle=None):
        self.app = app
        self.label = label
        self.checked = checked
        self.on_toggle = on_toggle
        self.rect = pygame.Rect(0, 0, 200, 26)
        self.hover = False

    def draw(self, surf):
        box = pygame.Rect(self.rect.x, self.rect.y, 20, 20)
        # 7.css: the box tint fades over 0.4s, the check mark itself
        # appears instantly (no transition on ::after)
        target = 1.0 if self.hover else 0.0
        prev = getattr(self, "hover_t", 0.0)
        rate = 5.0 if target > prev else 2.5
        self.hover_t = prev + (target - prev) * min(1.0, self.app.dt * rate)
        tq = round(max(0.0, min(1.0, self.hover_t)) * 8) / 8
        if tq <= 0.0:
            face = checkbox_face(box.w, box.h, "normal")
        elif tq >= 1.0:
            face = checkbox_face(box.w, box.h, "hover")
        else:
            face = checkbox_face(box.w, box.h, "normal").copy()
            ov = checkbox_face(box.w, box.h, "hover").copy()
            ov.set_alpha(int(255 * tq))
            face.blit(ov, (0, 0))
        surf.blit(face, box.topleft)
        if self.checked:
            chk = aa_check_surface(box.w, box.h, (74, 95, 151))
            p = min(1.0, (pygame.time.get_ticks() -
                          getattr(self, "pop_since", 0)) / 200.0)
            if p < 1.0:
                # the tick springs in with a tiny overshoot
                c1 = 1.70158
                s = 1.0 + (c1 + 1.0) * (p - 1.0) ** 3 + c1 * (p - 1.0) ** 2
                w2 = max(2, int(chk.get_width() * s))
                h2 = max(2, int(chk.get_height() * s))
                chk = pygame.transform.smoothscale(chk, (w2, h2))
                surf.blit(chk, (box.centerx - w2 // 2,
                                box.centery - h2 // 2))
            else:
                surf.blit(chk, box.topleft)
        ts = TextCache.render(self.label, 17, False, PAL["fg"])
        cink = TextCache.ink(self.label, 17, False)
        surf.blit(ts, (box.right + 8, box.centery - cink.h // 2 - cink.y))

    def handle(self, event, pos) -> bool:
        if event.type == pygame.MOUSEMOTION:
            self.hover = self.rect.collidepoint(pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(pos):
                self.checked = not self.checked
                self.pop_since = pygame.time.get_ticks()
                if self.on_toggle:
                    self.on_toggle(self.checked)
                return True
        return False


class TogglePill:
    def __init__(self, app, label, checked=False):
        self.app = app
        self.label = label
        self.checked = checked
        self.rect = pygame.Rect(0, 0, 84, 30)
        self.hover = False

    def draw(self, surf):
        # 7.css element model: hover overlay fades in fast, out slow;
        # the checked green face crossfades on top.
        htarget = 1.0 if self.hover else 0.0
        prev = getattr(self, "hover_t", 0.0)
        hrate = 14.0 if htarget > prev else 3.5
        self.hover_t = prev + (htarget - prev) * \
            min(1.0, self.app.dt * hrate)
        target = 1.0 if self.checked else 0.0
        prev = getattr(self, "anim_t", target)
        trate = 14.0 if target > prev else 4.0
        self.anim_t = prev + (target - prev) * \
            min(1.0, self.app.dt * trate)
        t = getattr(self, "anim_t", target)
        face = button_face(*self.rect.size, "glass", "normal").copy()
        if self.hover_t > 0.02:
            ov = button_face(*self.rect.size, "glass", "hover").copy()
            ov.set_alpha(int(255 * max(0.0, min(1.0, self.hover_t))))
            face.blit(ov, (0, 0))
        if t > 0.02:
            gf = button_face(*self.rect.size, "green", "pressed").copy()
            gf.set_alpha(int(255 * max(0.0, min(1.0, t))))
            face.blit(gf, (0, 0))
        surf.blit(face, self.rect.topleft)
        color = (255, 255, 255) if self.checked else PAL["fg_soft"]
        ts = TextCache.render(self.label, 16, self.checked, color)
        pink_ink = TextCache.ink(self.label, 16, self.checked)
        surf.blit(ts, (self.rect.x + (self.rect.w - ts.get_width()) // 2,
                       self.rect.centery - pink_ink.h // 2 - pink_ink.y))

    def handle(self, event, pos) -> bool:
        if event.type == pygame.MOUSEMOTION:
            self.hover = self.rect.collidepoint(pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(pos):
                self.checked = not self.checked
                return True
        return False


class ProgressBar:
    def __init__(self, app, width=380, height=26):
        self.app = app
        self.width = width
        self.height = height
        self.rect = pygame.Rect(0, 0, width, height)
        self.value = 0.0
        self.shimmer = 0.0
        self._track: dict = {}
        self._fills: dict = {}
        self._stripes: dict = {}

    def set_progress(self, done: int, total: int):
        self.value = (done / total) if total > 0 else 0.0

    def track(self, w: int, h: int) -> pygame.Surface:
        key = (w, h)
        if key not in self._track:
            sw, sh = w * SS, h * SS
            rr = 3 * SS
            surf = pygame.Surface((sw, sh), pygame.SRCALPHA)
            p1, p2 = 3.0 / 15.0, 6.0 / 15.0
            for y in range(sh):
                t = y / max(1, sh - 1)
                if t <= p1:
                    c = mix((243, 243, 243), (252, 252, 252), t / p1)
                elif t <= p2:
                    c = mix((252, 252, 252), (219, 219, 219),
                            (t - p1) / (p2 - p1))
                elif t <= 0.62:
                    c = mix((219, 219, 219), (202, 202, 202),
                            (t - p2) / (0.62 - p2))
                else:
                    c = mix((202, 202, 202), (213, 213, 213),
                            (t - 0.62) / 0.38)
                i_left, i_right = row_insets(y, sh, sw, rr)
                span = sw - i_left - i_right
                if span > 0:
                    surf.fill((*c, 255), (i_left, y, span, 1))
            surf = pygame.transform.smoothscale(surf, (w, h))
            pygame.draw.rect(surf, (142, 143, 143, 255), (0, 0, w, h), 1,
                             border_radius=3)
            pygame.draw.rect(surf, (243, 243, 243, 120),
                             (1, 1, w - 2, h - 2), 1, border_radius=2)
            self._track[key] = surf
        return self._track[key]

    def fill_surface(self, fw: int, fh: int) -> pygame.Surface:
        key = (fw, fh)
        hit = self._fills.get(key)
        if hit is not None:
            return hit
        sw, sh = max(2, fw * SS), max(2, fh * SS)
        rr = 2 * SS
        fill = pygame.Surface((sw, sh), pygame.SRCALPHA)
        green = (11, 216, 44)
        p1, p2 = 3.0 / 15.0, 6.0 / 15.0
        for y in range(sh):
            t = y / max(1, sh - 1)
            c = green
            if t <= p1:
                c = mix(c, mix((243, 243, 243), (252, 252, 252), t / p1),
                        0.69)
            elif t <= p2:
                c = mix(c, mix((252, 252, 252), (219, 219, 219),
                               (t - p1) / (p2 - p1)), 0.69)
            if t > 0.65:
                c = mix(c, (255, 255, 255), 0.33 * (t - 0.65) / 0.35)
            i_left, i_right = row_insets(y, sh, sw, rr)
            span = sw - i_left - i_right
            if span > 0:
                fill.fill((*c, 255), (i_left, y, span, 1))
        fill = pygame.transform.smoothscale(fill, (fw, fh))
        self._fills[key] = fill
        if len(self._fills) > 48:
            self._fills.pop(next(iter(self._fills)))
        return fill

    def _stripe_tile(self, fh: int) -> pygame.Surface:
        """Win7-style marching diagonal highlight stripes for the fill."""
        key = fh
        hit = self._stripes.get(key)
        if hit is not None:
            return hit
        surf = pygame.Surface((24, max(2, fh)), pygame.SRCALPHA)
        for start in range(-max(2, fh), 24 + max(2, fh), 24):
            pygame.draw.line(surf, (255, 255, 255, 36),
                             (start, 0), (start + fh, fh), 7)
        self._stripes[key] = surf
        return surf

    def draw(self, surf):
        w, h = self.rect.size
        surf.blit(self.track(w, h), self.rect.topleft)
        fill_w = int((w - 4) * max(0.0, min(1.0, self.value)))
        if fill_w > 2:
            fill_h = h - 4
            fill = self.fill_surface(fill_w, fill_h)
            surf.blit(fill, (self.rect.x + 2, self.rect.y + 2))
            if self.app.is_running:
                self.shimmer = (self.shimmer + 0.02) % 1.6
                sx = self.rect.x + 2 + int((fill_w + 40) * self.shimmer) - 40
                shim = pygame.Surface((40, fill_h), pygame.SRCALPHA)
                for x in range(40):
                    a = int(80 * (1.0 - abs(x - 20) / 20))
                    shim.fill((255, 255, 255, a), (x, 0, 1, fill_h))
                clip = self.rect.clip(pygame.Rect(sx, self.rect.y + 2, 40,
                                                  fill_h))
                if clip.w > 0:
                    surf.blit(shim, (sx, self.rect.y + 2),
                              area=pygame.Rect(clip.x - sx, 0, clip.w, fill_h))
                tile = self._stripe_tile(fill_h)
                period = tile.get_width()
                off = int(pygame.time.get_ticks() * 0.03) % period
                outer = surf.get_clip()
                surf.set_clip(pygame.Rect(self.rect.x + 2, self.rect.y + 2,
                                          fill_w, fill_h))
                x = self.rect.x + 2 - period + off
                while x < self.rect.right - 2:
                    surf.blit(tile, (x, self.rect.y + 2))
                    x += period
                surf.set_clip(outer)
                # Aero breathing glow over the green fill
                pulse = 0.5 + 0.5 * math.sin(
                    pygame.time.get_ticks() * 0.006)
                glow = pygame.Surface((max(1, fill_w), fill_h),
                                      pygame.SRCALPHA)
                glow.fill((255, 255, 255, int(30 * pulse)))
                surf.blit(glow, (self.rect.x + 2, self.rect.y + 2))


class Modal:
    def __init__(self, app, title, body, buttons):
        self.app = app
        self.title = title
        self.body = body
        self.buttons = []
        self.result = None
        for label, value, kind in buttons:
            btn = GlassButton(app, label, size=(120, 32), kind=kind)
            btn.on_click = (lambda v=value: self._finish(v))
            self.buttons.append(btn)
        self.surface = None
        self.finished = False

    def _finish(self, value):
        self.result = value
        self.finished = True

    def layout(self, w, h):
        panel_w = 480
        lines = wrap_text(self.body, 17, panel_w - 60)
        panel_h = 120 + len(lines) * 23 + 60
        panel = pygame.Rect(0, 0, panel_w, panel_h)
        panel.center = (w // 2, h // 2)
        self.panel = panel
        self.lines = lines
        btn_w = 120
        gap = 12
        total = len(self.buttons) * btn_w + (len(self.buttons) - 1) * gap
        x = panel.centerx - total // 2
        for btn in self.buttons:
            btn.rect = pygame.Rect(x, panel.bottom - 48, btn_w, 32)
            x += btn_w + gap

    def draw(self, surf):
        w, h = surf.get_size()
        self.layout(w, h)
        self.appear_t = min(1.0, getattr(self, "appear_t", 0.0)
                            + self.app.dt * 3.6)
        t = self.appear_t
        dy = int((1.0 - (1.0 - t) ** 3) * 48)
        if dy:
            self.panel.y += dy
            for btn in self.buttons:
                btn.rect.y += dy
        dim = pygame.Surface((w, h), pygame.SRCALPHA)
        dim.fill((24, 44, 66, int(120 * t)))
        surf.blit(dim, (0, 0))
        panel = self.panel
        shadow = pygame.Surface((panel.w + 24, panel.h + 24), pygame.SRCALPHA)
        pygame.draw.rect(shadow, (16, 44, 80, 80),
                         (12, 10, panel.w, panel.h + 8), border_radius=18)
        surf.blit(shadow, (panel.x - 12, panel.y - 10))
        face = glass_face_surface(panel.w, panel.h, top=(255, 255, 255),
                                  bottom=(224, 239, 250), edge=PAL["border"],
                                  radius=12, glossy=True, shadow=8,
                                  alpha=246)
        surf.blit(face, panel.topleft)
        tx = panel.x + 24
        ty = panel.y + 20
        ts = TextCache.render(self.title, 22, True, PAL["title_dark"])
        surf.blit(ts, (tx, ty))
        ly = panel.y + 58
        for line in self.lines:
            surf.blit(TextCache.render(line, 17, False, PAL["fg"]),
                      (panel.x + 24, ly))
            ly += 23
        for btn in self.buttons:
            btn.draw(surf)


class FolderBrowser:
    def __init__(self, app, start_dir):
        self.app = app
        self.path = os.path.abspath(start_dir or os.path.expanduser("~"))
        self.entries: list = []
        self.scroll = 0
        self.error = ""
        self.selected = None
        self.result = None
        self.finished = False
        # Buttons must exist before the first handle() call: events can
        # arrive between opening the browser and its first draw.
        self.btn_up = GlassButton(self.app, "Up", size=(80, 30))
        self.btn_up.on_click = self.up
        self.btn_use = GlassButton(self.app, "Use this folder",
                                   size=(160, 32), kind="green")
        self.btn_use.on_click = lambda: self._finish(self.path)
        self.btn_cancel = GlassButton(self.app, "Cancel", size=(110, 32))
        self.btn_cancel.on_click = lambda: self._finish(None)
        self.rescan()

    def rescan(self):
        self.entries = []
        self.error = ""
        try:
            for name in sorted(os.listdir(self.path), key=str.lower):
                full = os.path.join(self.path, name)
                if os.path.isdir(full):
                    self.entries.append(name)
        except Exception as exc:
            self.error = str(exc)

    def up(self):
        parent = os.path.dirname(self.path)
        if parent != self.path:
            self.path = parent
            self.scroll = 0
            self.rescan()

    def draw(self, surf):
        w, h = surf.get_size()
        self.appear_t = min(1.0, getattr(self, "appear_t", 0.0)
                            + self.app.dt * 3.6)
        t = self.appear_t
        dim = pygame.Surface((w, h), pygame.SRCALPHA)
        dim.fill((24, 44, 66, int(120 * t)))
        surf.blit(dim, (0, 0))
        panel = pygame.Rect(0, 0, 640, 520)
        panel.center = (w // 2, h // 2)
        panel.y += int((1.0 - (1.0 - t) ** 3) * 48)
        self.panel = panel
        shadow = pygame.Surface((panel.w + 24, panel.h + 24), pygame.SRCALPHA)
        pygame.draw.rect(shadow, (16, 44, 80, 80),
                         (12, 10, panel.w, panel.h + 8), border_radius=18)
        surf.blit(shadow, (panel.x - 12, panel.y - 10))
        face = glass_face_surface(panel.w, panel.h, top=(255, 255, 255),
                                  bottom=(224, 239, 250), edge=PAL["border"],
                                  radius=12, glossy=True, shadow=8,
                                  alpha=246)
        surf.blit(face, panel.topleft)
        ts = TextCache.render("Choose a folder", 22, True, PAL["title_dark"])
        surf.blit(ts, (panel.x + 24, panel.y + 18))
        path_rect = pygame.Rect(panel.x + 24, panel.y + 52, panel.w - 48, 30)
        pygame.draw.rect(surf, (255, 255, 255), path_rect, border_radius=4)
        pygame.draw.rect(surf, hexc(PAL["input_border"]), path_rect, 1,
                         border_radius=4)
        shown = self.path
        while shown and FontBank.get(16).size(shown)[0] > path_rect.w - 16:
            shown = shown[6:] if shown.startswith("...") else shown[1:]
        surf.blit(TextCache.render("..." + shown if shown != self.path else
                                   shown, 16, False, PAL["fg"]),
                  (path_rect.x + 8, path_rect.y + 7))
        self.btn_up.rect = pygame.Rect(panel.x + 24, panel.y + 92, 80, 30)
        self.btn_use.rect = pygame.Rect(panel.right - 200, panel.bottom - 46,
                                        160, 32)
        self.btn_cancel.rect = pygame.Rect(panel.right - 320,
                                           panel.bottom - 46, 110, 32)
        list_rect = pygame.Rect(panel.x + 24, panel.y + 130, panel.w - 48,
                                panel.h - 190)
        self.list_rect = list_rect
        pygame.draw.rect(surf, (255, 255, 255), list_rect, border_radius=6)
        pygame.draw.rect(surf, hexc(PAL["border"]), list_rect, 1,
                         border_radius=6)
        mouse = pygame.mouse.get_pos()
        row_h = 26
        max_rows = (list_rect.h - 8) // row_h
        self.max_rows = max_rows
        self.scroll = max(0, min(self.scroll,
                                 max(0, len(self.entries) - max_rows)))
        for i in range(max_rows):
            idx = i + self.scroll
            if idx >= len(self.entries):
                break
            row = pygame.Rect(list_rect.x + 4,
                              list_rect.y + 4 + i * row_h,
                              list_rect.w - 8, row_h)
            hover = row.collidepoint(mouse)
            if idx == self.selected:
                pygame.draw.rect(surf, with_alpha(hexc(PAL["cyan"]), 90), row,
                                 border_radius=4)
            elif hover:
                pygame.draw.rect(surf, with_alpha(hexc(PAL["cyan"]), 40), row,
                                 border_radius=4)
            icon = icon_surface("btn_folder.png", 18)
            surf.blit(icon, (row.x + 4, row.y + (row_h - 18) // 2))
            surf.blit(TextCache.render(self.entries[idx], 16, False,
                                       PAL["fg"]),
                      (row.x + 28, row.y + (row_h - 16) // 2))
        if self.error:
            surf.blit(TextCache.render(self.error, 15, False,
                                       hexc(PAL["danger"])),
                      (list_rect.x + 6, list_rect.y + 6))
        if len(self.entries) > max_rows:
            bar_h = max(20, int(list_rect.h * max_rows /
                                max(1, len(self.entries))))
            bar_y = list_rect.y + int((list_rect.h - bar_h) * self.scroll /
                                      max(1, len(self.entries) - max_rows))
            pygame.draw.rect(surf, with_alpha(hexc(PAL["border"]), 180),
                             (list_rect.right - 6, bar_y, 4, bar_h),
                             border_radius=2)
        self.btn_up.draw(surf)
        self.btn_use.draw(surf)
        self.btn_cancel.draw(surf)

    def _finish(self, value):
        self.result = value
        self.finished = True

    def handle(self, event, pos) -> bool:
        for btn in (self.btn_up, self.btn_use, self.btn_cancel):
            if btn.handle(event, pos):
                return True
        if event.type == pygame.MOUSEBUTTONDOWN:
            if event.button == 1 and self.list_rect.collidepoint(pos):
                idx = (pos[1] - (self.list_rect.y + 4)) // 26 + self.scroll
                if 0 <= idx < len(self.entries):
                    self.selected = idx
                    return True
            elif event.button == 3 and self.list_rect.collidepoint(pos):
                idx = (pos[1] - (self.list_rect.y + 4)) // 26 + self.scroll
                if 0 <= idx < len(self.entries):
                    self.path = os.path.join(self.path, self.entries[idx])
                    self.selected = None
                    self.scroll = 0
                    self.rescan()
                    return True
            elif event.button == 4:
                self.scroll = max(0, self.scroll - 3)
                return True
            elif event.button == 5:
                self.scroll = min(max(0, len(self.entries) - self.max_rows),
                                  self.scroll + 3)
                return True
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.selected is not None and self.list_rect.collidepoint(pos):
                idx = (pos[1] - (self.list_rect.y + 4)) // 26 + self.scroll
                if idx == self.selected:
                    self.path = os.path.join(self.path,
                                             self.entries[idx])
                    self.selected = None
                    self.scroll = 0
                    self.rescan()
                    return True
            self.selected = None
        return False


# --------------------------------------------------------------------------- #
# Application                                                                  #
# --------------------------------------------------------------------------- #

class ForgeApp:
    CONTENT_W = 1240
    PAD = 20

    def __init__(self):
        pygame.init()
        pygame.display.set_caption(APP_TITLE)
        if sys.platform != "win32":
            pygame.display.set_icon(app_icon())
        self.flags = pygame.RESIZABLE
        self.window = pygame.display.set_mode((1280, 900), self.flags)
        apply_native_window_icon()
        self.W, self.H = self.window.get_size()
        self.clock = pygame.time.Clock()
        self.running = True
        self.scroll = 0.0
        self.scroll_target = 0.0
        self.start_ticks = pygame.time.get_ticks()
        self.dt = 0.0
        self._scroll_drag = False
        self._scroll_grab = 0
        self.content_h = 0
        self.wide = self.W >= 1060
        self._bg_cache: dict = {}
        self.bg = None
        try:
            pygame.scrap.init()
        except Exception:
            pass

        self._init_state()
        self._build_widgets()
        self.layout()

        self.is_running = False
        self.stop_event = threading.Event()
        self.worker_thread = None
        self._ui_queue: deque = deque()
        self._queue_lock = threading.Lock()
        self.modal: Modal | None = None
        self.browser: FolderBrowser | None = None
        self.content_surf = None
        self._ascii_trans_table = bytes(
            (b if 32 <= b < 127 else 63) for b in range(256)
        )

    # ------------------------------------------------------------------ #
    # State                                                               #
    # ------------------------------------------------------------------ #

    def _init_state(self):
        self.output_dir = os.path.join(os.path.expanduser("~"),
                                       "BulkRandomFiles")
        self.file_count = "1000"
        self.size_mode = "fixed"
        self.fixed_size = "512"
        self.min_size = "10"
        self.max_size = "1024"
        self.size_unit = "KB"
        self.custom_ext = ""
        self.preset_ext_checked = {ext: ext in (".bin", ".txt")
                                   for ext in PRESET_EXTENSIONS}
        self.naming_index = 0
        self.file_prefix = "rand_file"
        self.subfolder_split = True
        self.files_per_folder = "1000"
        self.thread_count = str(min(32, (os.cpu_count() or 4) * 2))
        self.random_mode_index = 0

        self.status_text = "Engine idle - ready to generate."
        self.stat_files = "0 / 0"
        self.stat_data = "0.00 MB"
        self.stat_speed = "0.0 MB/s"
        self.stat_time = "0.0s"

    def _build_widgets(self):
        self.hero_bolt = icon_surface("hero-bolt.png", 44)
        self.section_icons = {
            "dest": icon_surface("section-folder.png", 22),
            "types": icon_surface("section-file.png", 22),
            "content": icon_surface("section-bolt.png", 22),
            "exec": icon_surface("section-chart.png", 22),
        }
        self.kpi_icons = {
            "files": icon_surface("kpi_files.png", 30),
            "data": icon_surface("kpi_data.png", 30),
            "speed": icon_surface("kpi_speed.png", 30),
            "time": icon_surface("kpi_time.png", 30),
        }

        self.btn_browse = GlassButton(
            self, "Browse...", size=(110, 30),
            icon=icon_surface("btn_browse.png", 18))
        self.btn_browse.on_click = self._browse_folder
        self.btn_open = GlassButton(
            self, "Open", size=(80, 30),
            icon=icon_surface("btn_folder.png", 18))
        self.btn_open.on_click = self._open_output_folder

        self.preset_btns = []
        for label, cnt, sz, un, icon_name in PRESET_BUTTONS:
            btn = GlassButton(self, label, size=(170, 32),
                              icon=icon_surface(icon_name, 18))
            btn.on_click = (
                lambda c=cnt, s=sz, u=un: self._apply_preset(c, s, u))
            self.preset_btns.append(btn)

        self.entry_dir = TextEntry(self, self.output_dir, width=440)
        self.entry_count = TextEntry(self, self.file_count, width=120,
                                     numeric=True)
        self.entry_fixed = TextEntry(self, self.fixed_size, width=100,
                                     numeric=True)
        self.entry_min = TextEntry(self, self.min_size, width=90,
                                   numeric=True)
        self.entry_max = TextEntry(self, self.max_size, width=90,
                                   numeric=True)
        self.entry_custom_ext = TextEntry(self, self.custom_ext, width=200)
        self.entry_prefix = TextEntry(self, self.file_prefix, width=160)
        self.entry_per_folder = TextEntry(self, self.files_per_folder,
                                          width=90, numeric=True)
        self.entry_threads = TextEntry(self, self.thread_count, width=90,
                                       numeric=True)

        self.drop_unit = Dropdown(self, list(UNITS), index=1, width=90,
                                  on_change=self._on_unit_change)
        self.drop_mode = Dropdown(self, list(RANDOM_MODES), width=430)
        self.drop_naming = Dropdown(self, list(NAMING_PATTERNS), width=260)

        self.ext_pills = []
        for ext in PRESET_EXTENSIONS:
            pill = TogglePill(self, ext, self.preset_ext_checked[ext])
            self.ext_pills.append(pill)

        self.chk_subfolder = Checkbox(self, "Split into subfolders",
                                      self.subfolder_split)

        self.btn_start = GlassButton(
            self, "Generate files", size=(220, 42), kind="green",
            icon=icon_surface("btn_play.png", 22), text_size=19)
        self.btn_start.on_click = self._start_generation
        self.btn_stop = GlassButton(
            self, "Stop", size=(140, 42), kind="red",
            icon=icon_surface("btn_stop.png", 22), text_size=19)
        self.btn_stop.on_click = self._stop_generation
        self.btn_stop.set_enabled(False)

        self.progress_bar = ProgressBar(self, width=420, height=26)

        self.radio_fixed_pos = pygame.Rect(0, 0, 16, 16)
        self.radio_random_pos = pygame.Rect(0, 0, 16, 16)

    # ------------------------------------------------------------------ #
    # Layout                                                              #
    # ------------------------------------------------------------------ #

    def layout(self):
        w = self.W
        self.wide = w >= 1060
        content_w = min(self.CONTENT_W, w - self.PAD * 2)
        x0 = (w - content_w) // 2
        self.x0 = x0
        self.content_w = content_w

        y = 24
        self.hero_rect = pygame.Rect(0, 0, w, 142)
        self.title_pos = (x0 + 82, 28)
        self.subtitle_pos = (x0 + 82, 78)
        presets_y = 104
        plink = TextCache.ink("Quick presets:", 17, True)
        self.presets_label_pos = (x0 + 24, presets_y + 16 - plink.h // 2
                                  - plink.y)
        pw = min(170, max(140, (w - 214) // 3))
        px = x0 + 150
        for btn in self.preset_btns:
            btn.rect = pygame.Rect(px, presets_y, pw, btn.size[1])
            px += pw + 20

        y = 142 + 34

        def card(x, y, cw, ch):
            return pygame.Rect(x, y, cw, ch)

        ch1, ch2, ch3, ch4 = 336, 396, 396, 380
        if self.wide:
            col_w = (content_w - 28) // 2
            self.card_dest = card(x0, y, col_w, ch1)
            self.card_types = card(x0 + col_w + 28, y, col_w, ch1)
            y2 = y + ch1 + 28
            self.card_content = card(x0, y2, col_w, ch2)
            self.card_exec = card(x0 + col_w + 28, y2, col_w, ch4)
        else:
            self.card_dest = card(x0, y, content_w, ch1)
            self.card_types = card(x0, y + ch1 + 28, content_w, 252)
            self.card_content = card(x0, y + ch1 + 308, content_w, ch3)
            self.card_exec = card(x0, y + ch1 + ch3 + 340, content_w, ch4)

        c = self.card_dest
        roomy = c.w >= 604
        self.lbl_dir_pos = (c.x + 28, c.y + 72)
        self.btn_open.rect = pygame.Rect(c.right - 108, c.y + 104, 80, 30)
        self.btn_browse.rect = pygame.Rect(c.right - 232, c.y + 104, 110, 30)
        self.entry_dir.rect = pygame.Rect(c.x + 28, c.y + 104,
                                          self.btn_browse.rect.x - c.x - 44, 30)
        if roomy:
            self.lbl_count_pos = (c.x + 28, c.y + 154)
            self.entry_count.rect = pygame.Rect(c.x + 28, c.y + 186, 120, 30)
            self.lbl_size_pos = (c.x + 200, c.y + 154)
            self.radio_fixed_pos.topleft = (c.x + 200, c.y + 190)
            self.radio_random_pos.topleft = (c.x + 340, c.y + 190)
            self.entry_fixed.rect = pygame.Rect(c.x + 200, c.y + 214, 100, 30)
            self.drop_unit.rect = pygame.Rect(c.x + 310, c.y + 214, 90, 30)
            self.entry_min.rect = pygame.Rect(c.x + 406, c.y + 214, 90, 30)
            self.entry_max.rect = pygame.Rect(c.x + 502, c.y + 214, 90, 30)
            self.lbl_total_pos = (c.x + 28, c.y + 274)
            self.est_size_pos = (c.x + 148, c.y + 274)
        else:
            self.lbl_count_pos = (c.x + 28, c.y + 146)
            self.entry_count.rect = pygame.Rect(c.x + 28, c.y + 178, 120, 30)
            self.radio_fixed_pos.topleft = (c.x + 180, c.y + 186)
            self.radio_random_pos.topleft = (c.x + 310, c.y + 186)
            self.lbl_size_pos = (c.x + 28, c.y + 220)
            self.entry_fixed.rect = pygame.Rect(c.x + 28, c.y + 244, 100, 30)
            self.drop_unit.rect = pygame.Rect(c.x + 134, c.y + 244, 90, 30)
            self.entry_min.rect = pygame.Rect(c.x + 230, c.y + 244, 90, 30)
            self.entry_max.rect = pygame.Rect(c.x + 326, c.y + 244, 90, 30)
            self.lbl_total_pos = (c.x + 28, c.y + 286)
            self.est_size_pos = (c.x + 148, c.y + 286)

        c = self.card_types
        pill_x = c.x + 28
        pill_y = c.y + 80
        for pill in self.ext_pills:
            pill.rect = pygame.Rect(pill_x, pill_y, 76, 28)
            pill_x += 84
            if pill_x + 76 > c.right - 28:
                pill_x = c.x + 28
                pill_y += 44
        self.lbl_custom_pos = (c.x + 28, pill_y + 56)
        self.entry_custom_ext.rect = pygame.Rect(c.x + 140, pill_y + 52, 200,
                                                 30)
        self.custom_hint_pos = (c.x + 352, pill_y + 58)

        c = self.card_content
        self.lbl_mode_pos = (c.x + 28, c.y + 72)
        self.drop_mode.rect = pygame.Rect(c.x + 28, c.y + 104,
                                          min(430, c.w - 56), 30)
        self.lbl_naming_pos = (c.x + 28, c.y + 152)
        self.drop_naming.rect = pygame.Rect(c.x + 28, c.y + 184,
                                            min(430, c.w - 56), 30)
        self.lbl_prefix_pos = (c.x + 28, c.y + 232)
        self.entry_prefix.rect = pygame.Rect(c.x + 28, c.y + 264, 160, 30)
        self.lbl_threads_pos = (c.x + 204, c.y + 232)
        self.entry_threads.rect = pygame.Rect(c.x + 204, c.y + 264, 90, 30)
        if c.w >= 540:
            self.lbl_per_folder_pos = (c.x + 352, c.y + 232)
            self.entry_per_folder.rect = pygame.Rect(c.x + 352, c.y + 264,
                                                     90, 30)
            self.chk_subfolder.rect = pygame.Rect(c.x + 28, c.y + 338,
                                                  240, 26)
        else:
            self.lbl_per_folder_pos = (c.x + 28, c.y + 312)
            self.entry_per_folder.rect = pygame.Rect(c.x + 28, c.y + 334,
                                                     90, 30)
            self.chk_subfolder.rect = pygame.Rect(c.x + 140, c.y + 336,
                                                  240, 26)

        c = self.card_exec
        self.btn_start.rect = pygame.Rect(c.x + 28, c.y + 60, 220, 42)
        self.btn_stop.rect = pygame.Rect(c.x + 272, c.y + 60, 140, 42)
        self.progress_bar.rect = pygame.Rect(c.x + 28, c.y + 128,
                                             min(380, c.w - 56), 26)
        self.status_pos = (c.x + 28, c.y + 166)
        kpi_y = c.y + 208
        kx = c.x + 28
        tile_w = min(136, (c.w - 56 - 24) // 4)
        self.kpi_rects = []
        for key in ("files", "data", "speed", "time"):
            rect = pygame.Rect(kx, kpi_y, tile_w, 92)
            self.kpi_rects.append((key, rect))
            kx += tile_w + 8

        self.content_h = max(self.card_content.bottom,
                             self.card_exec.bottom,
                             self.card_types.bottom,
                             self.card_dest.bottom) + 28
        max_scroll = max(0, self.content_h + 24 - self.H)
        self.scroll_target = max(0.0, min(self.scroll_target, max_scroll))
        self.scroll = max(0.0, min(self.scroll, max_scroll))
        self._bg_cache.clear()
        self.bg = None
        self.content_surf = None

    def _ensure_backgrounds(self):
        if self.bg is None or self.bg.get_size() != (self.W, self.H):
            key = (self.W, self.H)
            if key in self._bg_cache:
                self.bg = self._bg_cache[key]
            else:
                self.bg = bg_gradient_surface(self.W, self.H)
                self._bg_cache[key] = self.bg
                if len(self._bg_cache) > 3:
                    self._bg_cache.pop(next(iter(self._bg_cache)))

    # ------------------------------------------------------------------ #
    # Drawing                                                             #
    # ------------------------------------------------------------------ #

    def _scrollbar_geometry(self):
        """Windows 7 style scrollbar: 17px wide with arrow buttons at
        both ends of the track."""
        if self.browser is not None or self.modal is not None:
            return None
        max_scroll = max(0, self.content_h + 24 - self.H)
        if max_scroll <= 0:
            return None
        sbw = 17
        arrow_h = 17
        top_arrow = pygame.Rect(self.W - sbw, 0, sbw, arrow_h)
        bottom_arrow = pygame.Rect(self.W - sbw, self.H - arrow_h, sbw,
                                   arrow_h)
        track = pygame.Rect(self.W - sbw, arrow_h, sbw,
                            self.H - arrow_h * 2)
        ratio = max(0.08, min(1.0, self.H / (self.content_h + 24)))
        bar_h = max(26, int(track.h * ratio))
        bar_y = track.y + int((track.h - bar_h) * self.scroll / max_scroll)
        return track, bar_y, bar_h, max_scroll, top_arrow, bottom_arrow

    def _retarget_scroll(self, target: float):
        """Start/extend a fixed-duration ease-out scroll tween (wheel,
        scrollbar arrows and track clicks all glide smoothly)."""
        self.scroll_target = max(0.0, target)
        now = pygame.time.get_ticks()
        self._tween_start = self.scroll
        remaining = abs(self.scroll_target - self._tween_start)
        self._tween_dur = max(140.0, min(340.0, remaining * 1.7))
        self._tween_t0 = now
        self._tween_t1 = now + self._tween_dur

    def _animate_scroll(self, dt: float):
        max_scroll = max(0, self.content_h + 24 - self.H)
        self.scroll_target = max(0.0, min(self.scroll_target, max_scroll))
        now = pygame.time.get_ticks()
        t1 = getattr(self, "_tween_t1", None)
        if t1 is not None and now < t1:
            # cubic ease-out over the whole distance: constant energy,
            # gentle stop - no fast-then-crawl stutter.
            f = (now - self._tween_t0) / max(1.0, self._tween_dur)
            e = 1.0 - (1.0 - f) ** 3
            self.scroll = self._tween_start + \
                (self.scroll_target - self._tween_start) * e
        elif abs(self.scroll_target - self.scroll) > 0.1:
            # catch-up path (resize, programmatic changes, drag end)
            diff = self.scroll_target - self.scroll
            self.scroll += diff * min(1.0, dt * 10.0)
            if abs(self.scroll_target - self.scroll) < 0.1:
                self.scroll = self.scroll_target
                self._tween_t1 = None
        else:
            self.scroll = self.scroll_target
            self._tween_t1 = None
        self.scroll = max(0.0, min(self.scroll, max_scroll))

    def _button_glow(self, size):
        """Soft cyan pulsing glow ring (Windows 7 default-button
        pulse, #34deff)."""
        if not hasattr(self, "_glow_cache"):
            self._glow_cache = {}
        key = tuple(size)
        hit = self._glow_cache.get(key)
        if hit is not None:
            return hit
        w, h = size
        surf = pygame.Surface((w + 8, h + 8), pygame.SRCALPHA)
        for i, a in ((6, 24), (4, 40), (2, 56)):
            pygame.draw.rect(surf, (52, 222, 255, a),
                             (4 - i, 4 - i, w + i * 2, h + i * 2),
                             2, border_radius=9 + i)
        self._glow_cache[key] = surf
        return surf

    def _aurora_surface(self, w, h):
        """Pre-rendered diagonal light streaks that drift through the
        hero band (Aero light-play)."""
        aw = max(64, w // 2)
        if getattr(self, "_aurora", None) is not None and \
                self._aurora.get_width() == aw:
            return self._aurora
        surf = pygame.Surface((aw, h), pygame.SRCALPHA)
        slope = int(h * 0.35)
        streaks = (
            (int(aw * 0.10), int(aw * 0.22), 74),
            (int(aw * 0.42), int(aw * 0.16), 54),
            (int(aw * 0.68), int(aw * 0.26), 36),
        )
        for x0, ww, a in streaks:
            for xx in range(ww):
                tt = 1.0 - abs(xx - ww / 2) / max(1, ww / 2)
                aa = int(a * tt * tt)
                x = x0 + xx
                pygame.draw.line(surf, (255, 255, 255, aa),
                                 (x, 0), (x - slope, h))
        self._aurora = surf
        return surf

    def _content_surface(self):
        want = (self.W, self.content_h + 24)
        if self.content_surf is None or \
                self.content_surf.get_size() != want:
            self.content_surf = pygame.Surface(want, pygame.SRCALPHA)
        self.content_surf.fill((0, 0, 0, 0))
        return self.content_surf

    def draw(self):
        self.dt = self.clock.get_time() / 1000.0
        self._ensure_backgrounds()
        surf = self.window
        surf.blit(self.bg, (0, 0))

        csurf = self._content_surface()

        band = glass_face_surface(
            self.W, self.hero_rect.h, top=PAL["band_top"],
            bottom=PAL["band_bottom"], edge=PAL["border"], radius=0,
            glossy=True, alpha=242)
        csurf.blit(band, (0, 0))
        wg = getattr(self, "_wgrad", None)
        if wg is None or wg.get_width() != self.W:
            wg = pygame.Surface((self.W, self.hero_rect.h), pygame.SRCALPHA)
            for x in range(self.W):
                t = x / max(1, self.W - 1)
                if t < 0.5:
                    f = t / 0.5
                    v = int(255 - 255 * f)
                    a = int(102 - 76 * f)
                else:
                    f = (t - 0.5) / 0.5
                    v = int(255 * f)
                    a = int(26 + 25 * f)
                wg.fill((v, v, v, a), (x, 0, 1, self.hero_rect.h))
            self._wgrad = wg
        csurf.blit(wg, (0, 0))
        aurora = self._aurora_surface(self.W, self.hero_rect.h)
        aw = aurora.get_width()
        xo = int((pygame.time.get_ticks() * 0.06) % (self.W + aw)) - aw
        csurf.blit(aurora, (xo, 0))
        csurf.blit(aurora, (xo + aw, 0))
        soft = aurora.copy()
        soft.set_alpha(120)
        xo2 = int((pygame.time.get_ticks() * 0.028) % (self.W + aw)) - aw
        csurf.blit(soft, (xo2, 0))
        csurf.blit(soft, (xo2 + aw, 0))

        halo = title_halo("Bulk File Forge", 33, True).copy()
        pulse = 0.5 + 0.5 * math.sin(pygame.time.get_ticks() * 0.0022)
        halo.set_alpha(int(95 + 50 * pulse))
        csurf.blit(halo, (self.title_pos[0] - 3, self.title_pos[1] - 2))
        tt = TextCache.render("Bulk File Forge", 33, True,
                              PAL["title_dark"])
        csurf.blit(tt, self.title_pos)
        tink = TextCache.ink("Bulk File Forge", 33, True)
        csurf.blit(self.hero_bolt,
                   (self.x0 + 24, self.title_pos[1] + tink.y
                    + (tink.h - self.hero_bolt.get_height()) // 2))
        st = TextCache.render(
            "Generate thousands of test files in seconds - pick a folder, "
            "set a size, press Start.", 17, False, PAL["fg_soft"])
        csurf.blit(st, self.subtitle_pos)
        csurf.blit(TextCache.render("Quick presets:", 17, True, PAL["fg"]),
                   self.presets_label_pos)

        for btn in self.preset_btns:
            btn.draw(csurf)
        section_order = (
            ("dest", "Where & how much", self.card_dest),
            ("types", "File types", self.card_types),
            ("content", "File contents & names", self.card_content),
            ("exec", "Start & progress", self.card_exec),
        )
        for key, title, card_rect in section_order:
            face = card_face_surface(card_rect.w, card_rect.h)
            csurf.blit(face, card_rect.topleft)
            csurf.blit(self.section_icons[key],
                       (card_rect.x + 24, card_rect.y + 14))
            t = TextCache.render(title, 19, True, PAL["title_dark"])
            sink = TextCache.ink(title, 19, True)
            csurf.blit(t, (card_rect.x + 54,
                           card_rect.y + 25 - sink.h // 2 - sink.y))

        self._draw_dest_card(csurf)
        self._draw_types_card(csurf)
        self._draw_content_card(csurf)
        self._draw_exec_card(csurf)

        for entry in (self.entry_dir, self.entry_count, self.entry_fixed,
                      self.entry_min, self.entry_max, self.entry_custom_ext,
                      self.entry_prefix, self.entry_per_folder,
                      self.entry_threads):
            entry.draw(csurf)
        for dd in (self.drop_unit, self.drop_mode, self.drop_naming):
            dd.draw(csurf)
        for pill in self.ext_pills:
            pill.draw(csurf)
        self.chk_subfolder.draw(csurf)
        self.progress_bar.draw(csurf)
        self._draw_radios(csurf)
        for btn in (self.btn_browse, self.btn_open, self.btn_start,
                    self.btn_stop):
            btn.draw(csurf)
        if self.is_running:
            pulse = 0.5 + 0.5 * math.sin(pygame.time.get_ticks() * 0.005)
            glow = self._button_glow(self.btn_start.rect.size)
            glow = glow.copy()
            glow.set_alpha(int(45 + 55 * pulse))
            csurf.blit(glow, (self.btn_start.rect.x - 4,
                              self.btn_start.rect.y - 4))
        for dd in (self.drop_unit, self.drop_mode, self.drop_naming):
            dd.draw_list(csurf)

        surf.blit(csurf, (0, -int(round(self.scroll))))

        geo = self._scrollbar_geometry()
        if geo is not None:
            track, bar_y, bar_h, max_scroll, top_arrow, bottom_arrow = geo
            mouse = pygame.mouse.get_pos()
            surf.blit(scrollbar_track_surface(track.w, track.h),
                      track.topleft)
            thumb_rect = pygame.Rect(track.x, bar_y, track.w, bar_h)
            if self._scroll_drag:
                tstate = "active"
            elif thumb_rect.inflate(4, 0).collidepoint(mouse):
                tstate = "hot"
            else:
                tstate = "normal"
            thumb = win7_scroll_thumb(track.w, bar_h, tstate)
            surf.blit(thumb, (track.x, bar_y))
            for arrow, up in ((top_arrow, True), (bottom_arrow, False)):
                astate = "hover" if arrow.collidepoint(mouse) else "normal"
                if astate == "hover":
                    af = pygame.Surface((arrow.w, arrow.h), pygame.SRCALPHA)
                    for x in range(arrow.w):
                        c = (234, 246, 253) \
                            if x < arrow.w * 0.45 else (190, 230, 253)
                        af.fill((*c, 255), (x, 0, 1, arrow.h))
                    af.blit(win7_rim_surface(arrow.w, arrow.h,
                                             (60, 127, 177), radius=2),
                            (0, 0))
                    ac = (13, 13, 13)
                else:
                    af = glass_face_surface(
                        arrow.w, arrow.h, top=(252, 252, 252),
                        bottom=(217, 220, 224), edge=(160, 166, 172),
                        radius=2, glossy=False)
                    ac = (64, 64, 64)
                surf.blit(af, arrow.topleft)
                surf.blit(scroll_arrow_surface(up, ac),
                          (arrow.centerx - 6, arrow.centery - 4))

        if self.browser is not None:
            self.browser.draw(surf)
        if self.modal is not None:
            self.modal.draw(surf)

        age = (pygame.time.get_ticks() - self.start_ticks) / 1000.0
        if age < 0.7:
            fade = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
            fade.fill((10, 30, 55, int(235 * (1.0 - age / 0.7))))
            surf.blit(fade, (0, 0))
        # Frutiger Aero welcome: right after the fade-in one soft light
        # band glides diagonally across the whole glass window.
        if 0.55 <= age < 1.85:
            p = min(1.0, (age - 0.55) / 1.3)
            e = 1.0 - (1.0 - p) ** 3
            band = welcome_sweep_band(self.H)
            bx = int(-band.get_width() +
                     e * (self.W + band.get_width()))
            surf.blit(band, (bx, 0))

        pygame.display.flip()

    def _draw_radios(self, surf):
        mouse = pygame.mouse.get_pos()
        mouse = (mouse[0], mouse[1] + self.scroll)
        for idx, (rect, label, selected) in enumerate((
            (self.radio_fixed_pos, "Fixed size",
             self.size_mode == "fixed"),
            (self.radio_random_pos, "Random range",
             self.size_mode == "range"),
        )):
            # 7.css: the radio tint fades over 0.4s
            attr = "radio_t_%d" % idx
            target = 1.0 if rect.collidepoint(mouse) else 0.0
            prev = getattr(self, attr, 0.0)
            rate = 5.0 if target > prev else 2.5
            t = prev + (target - prev) * min(1.0, self.dt * rate)
            setattr(self, attr, t)
            tq = round(max(0.0, min(1.0, t)) * 8) / 8
            if tq <= 0.0:
                face = radio_face(rect.w, "normal")
            elif tq >= 1.0:
                face = radio_face(rect.w, "hover")
            else:
                face = radio_face(rect.w, "normal").copy()
                ov = radio_face(rect.w, "hover").copy()
                ov.set_alpha(int(255 * tq))
                face.blit(ov, (0, 0))
            surf.blit(face, (rect.centerx - rect.w // 2,
                             rect.centery - rect.h // 2))
            if selected:
                d = max(10, int(rect.w * 0.6))
                dot = radio_dot_surface(d)
                surf.blit(dot, (rect.centerx - d // 2,
                                rect.centery - d // 2))
            ts = TextCache.render(label, 16, True, PAL["fg"])
            rink = TextCache.ink(label, 16, True)
            surf.blit(ts, (rect.right + 8,
                           rect.centery - rink.h // 2 - rink.y))

    def _draw_dest_card(self, surf):
        c = self.card_dest
        surf.blit(TextCache.render("Save location:", 17, True, PAL["fg"]),
                  self.lbl_dir_pos)
        surf.blit(TextCache.render("How many files:", 17, True, PAL["fg"]),
                  self.lbl_count_pos)
        surf.blit(TextCache.render("Size of each file:", 17, True, PAL["fg"]),
                  self.lbl_size_pos)
        surf.blit(TextCache.render("Total size:", 17, True, PAL["fg"]),
                  self.lbl_total_pos)
        surf.blit(TextCache.render(self._estimate_text(), 17, True,
                                   hexc(PAL["cyan_dark"])),
                  self.est_size_pos)

    def _draw_types_card(self, surf):
        c = self.card_types
        surf.blit(TextCache.render("Extra types:", 17, True, PAL["fg"]),
                  self.lbl_custom_pos)
        surf.blit(TextCache.render("e.g. .iso, .tmp, .bak", 15, False,
                                   PAL["fg_soft"]),
                  self.custom_hint_pos)

    def _draw_content_card(self, surf):
        c = self.card_content
        surf.blit(TextCache.render("Contents:", 17, True, PAL["fg"]),
                  self.lbl_mode_pos)
        surf.blit(TextCache.render("File name pattern:", 17, True, PAL["fg"]),
                  self.lbl_naming_pos)
        surf.blit(TextCache.render("File prefix:", 17, True, PAL["fg"]),
                  self.lbl_prefix_pos)
        surf.blit(TextCache.render("Parallel workers:", 17, True, PAL["fg"]),
                  self.lbl_threads_pos)
        surf.blit(TextCache.render("Max files per folder:", 17, True,
                                   PAL["fg"]),
                  self.lbl_per_folder_pos)

    def _draw_exec_card(self, surf):
        c = self.card_exec
        surf.blit(TextCache.render(self.status_text, 16, False,
                                   PAL["fg_soft"]),
                  self.status_pos)
        kpis = (
            ("files", "Files created", self.stat_files),
            ("data", "Data written", self.stat_data),
            ("speed", "Speed", self.stat_speed),
            ("time", "Elapsed", self.stat_time),
        )
        vals = {k: v for k, _, v in kpis}
        prev_vals = getattr(self, "_kpi_vals", None)
        flashes = getattr(self, "_kpi_flash", None)
        if flashes is None or prev_vals is None:
            flashes, prev_vals = {}, vals
        for k, v in vals.items():
            if prev_vals.get(k) != v:
                flashes[k] = 1.0
            flashes[k] = max(0.0, flashes.get(k, 0.0) - self.dt * 1.8)
        self._kpi_vals, self._kpi_flash = vals, flashes
        caps = [TextCache.render(cap, 14, False, PAL["fg_soft"])
                for _, cap, _ in kpis]
        # Keep the four tiles uniform: captions sit beside the icons
        # only when every caption fits inside its tile (Segoe UI is
        # wider than the fallback font, so measure instead of guess).
        beside = all(
            rect.w >= 128 and cap.get_width() <= rect.w - 58
            for (_, rect), cap in zip(self.kpi_rects, caps))
        for (key, rect), (kpi_key, caption, value), cap in zip(
                self.kpi_rects, kpis, caps):
            tile = glass_face_surface(
                rect.w, rect.h, top=(255, 255, 255), bottom=(230, 242, 250),
                edge=PAL["border"], radius=8, glossy=True, shadow=0,
                alpha=236)
            surf.blit(tile, rect.topleft)
            fl = flashes.get(kpi_key, 0.0)
            if fl > 0.02:
                glow = pygame.Surface(rect.size, pygame.SRCALPHA)
                pygame.draw.rect(glow, (64, 174, 240, int(80 * fl)),
                                 (0, 0, rect.w, rect.h), 2, border_radius=8)
                pygame.draw.rect(glow, (198, 230, 249, int(34 * fl)),
                                 (2, 2, rect.w - 4, rect.h - 4),
                                 border_radius=6)
                surf.blit(glow, rect.topleft)
            cap_ink = TextCache.ink(caption, 14, False)
            if rect.w < 128:
                surf.blit(cap, (rect.x + 12, rect.y + 14))
                vy = rect.y + 42
            elif beside:
                surf.blit(self.kpi_icons[kpi_key], (rect.x + 10, rect.y + 10))
                surf.blit(cap, (rect.x + 48, rect.y + 25 - cap_ink.h // 2
                                - cap_ink.y))
                vy = rect.y + 50
            else:
                surf.blit(self.kpi_icons[kpi_key], (rect.x + 10, rect.y + 8))
                surf.blit(cap, (rect.x + 12, rect.y + 40))
                vy = rect.y + 62
            size = 20
            vs = TextCache.render(value, size, True, PAL["title_dark"])
            while size > 13 and vs.get_width() > rect.w - 24:
                size -= 1
                vs = TextCache.render(value, size, True, PAL["title_dark"])
            surf.blit(vs, (rect.x + 12, vy))

    # ------------------------------------------------------------------ #
    # Events                                                              #
    # ------------------------------------------------------------------ #

    def handle_event(self, event):
        if self.modal is not None:
            if event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
                pos = event.pos
                for btn in self.modal.buttons:
                    btn.handle(event, pos)
                if self.modal.finished:
                    result, modal = self.modal.result, self.modal
                    self.modal = None
                    if getattr(self, "_modal_callback", None):
                        cb = self._modal_callback
                        self._modal_callback = None
                        cb(result)
            elif event.type == pygame.KEYDOWN and \
                    event.key == pygame.K_ESCAPE:
                self.modal = None
            return

        if self.browser is not None:
            if event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
                self.browser.handle(event, event.pos)
                if self.browser.finished:
                    chosen = self.browser.result
                    if chosen:
                        self.output_dir = chosen
                        self.entry_dir.value = chosen
                    self.browser = None
            elif event.type == pygame.KEYDOWN and \
                    event.key == pygame.K_ESCAPE:
                self.browser.result = None
                self.browser.finished = True
            return

        if self._scroll_drag:
            if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                self._scroll_drag = False
            elif event.type == pygame.MOUSEMOTION:
                geo = self._scrollbar_geometry()
                if geo is not None:
                    track, bar_y, bar_h, max_scroll, ta, ba = geo
                    target = ((event.pos[1] - self._scroll_grab - track.y)
                              / max(1, track.h - bar_h)) * max_scroll
                    target = max(0.0, min(max_scroll, target))
                    self.scroll_target = target
                    self.scroll = target
                return
            elif event.type == pygame.MOUSEWHEEL:
                return

        pos = event.pos if hasattr(event, "pos") else pygame.mouse.get_pos()
        cpos = (pos[0], pos[1] + self.scroll)
        dds = (self.drop_unit, self.drop_mode, self.drop_naming)

        open_dd = next((dd for dd in dds if dd.open), None)
        if open_dd is not None and event.type in (
                pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
            open_dd.handle(event, cpos)
            return

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            geo = self._scrollbar_geometry()
            if geo is not None and event.pos[0] >= self.W - 17:
                track, bar_y, bar_h, max_scroll, top_arrow, bottom_arrow = geo
                if top_arrow.collidepoint(event.pos):
                    self._retarget_scroll(self.scroll_target - 140)
                    return
                if bottom_arrow.collidepoint(event.pos):
                    self._retarget_scroll(self.scroll_target + 140)
                    return
                if track.y <= event.pos[1] <= track.bottom:
                    if bar_y <= event.pos[1] <= bar_y + bar_h:
                        self._scroll_grab = event.pos[1] - bar_y
                        self._scroll_drag = True
                    else:
                        page = max(120.0, self.H - 140.0)
                        if event.pos[1] < bar_y:
                            self._retarget_scroll(self.scroll_target
                                                  - page)
                        else:
                            self._retarget_scroll(self.scroll_target
                                                  + page)
                    return

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            clicked_widget = False
            for entry in (self.entry_dir, self.entry_count, self.entry_fixed,
                          self.entry_min, self.entry_max,
                          self.entry_custom_ext, self.entry_prefix,
                          self.entry_per_folder, self.entry_threads):
                if entry.rect.collidepoint(cpos):
                    entry.focused = True
                    clicked_widget = True
                else:
                    entry.focused = False
            for dd in dds:
                if dd.rect.collidepoint(cpos):
                    clicked_widget = True
            if self.radio_fixed_pos.inflate(130, 12).collidepoint(cpos):
                self.size_mode = "fixed"
                clicked_widget = True
            if self.radio_random_pos.inflate(150, 12).collidepoint(cpos):
                self.size_mode = "range"
                clicked_widget = True
            if not clicked_widget:
                for entry in (self.entry_dir, self.entry_count,
                              self.entry_fixed, self.entry_min,
                              self.entry_max, self.entry_custom_ext,
                              self.entry_prefix, self.entry_per_folder,
                              self.entry_threads):
                    entry.focused = False

        if event.type == pygame.MOUSEWHEEL:
            if not any(dd.open for dd in dds):
                self._retarget_scroll(self.scroll_target - event.y * 90)
            return

        for widget in (self.entry_dir, self.entry_count, self.entry_fixed,
                       self.entry_min, self.entry_max, self.entry_custom_ext,
                       self.entry_prefix, self.entry_per_folder,
                       self.entry_threads):
            if widget.handle(event, cpos):
                self._on_value_changed()
                return
        for dd in dds:
            if dd.handle(event, cpos):
                self._on_value_changed()
                return
        for pill in self.ext_pills:
            if pill.handle(event, cpos):
                return
        if self.chk_subfolder.handle(event, cpos):
            return
        for btn in (self.btn_browse, self.btn_open, self.btn_start,
                    self.btn_stop):
            if btn.handle(event, cpos):
                return
        for btn in self.preset_btns:
            if btn.handle(event, cpos):
                return

    def _on_value_changed(self):
        self.file_count = self.entry_count.value
        self.fixed_size = self.entry_fixed.value
        self.min_size = self.entry_min.value
        self.max_size = self.entry_max.value
        self.custom_ext = self.entry_custom_ext.value
        self.file_prefix = self.entry_prefix.value
        self.files_per_folder = self.entry_per_folder.value
        self.thread_count = self.entry_threads.value
        self.output_dir = self.entry_dir.value

    def _on_unit_change(self, value):
        self.size_unit = value

    # ------------------------------------------------------------------ #
    # Actions                                                             #
    # ------------------------------------------------------------------ #

    def _apply_preset(self, count, size, unit):
        self.entry_count.value = str(count)
        self.entry_fixed.value = str(size)
        self.drop_unit.set(unit)
        self.size_mode = "fixed"
        self._on_value_changed()

    def _browse_folder(self):
        self.browser = FolderBrowser(self, self.output_dir)

    def _open_output_folder(self):
        path = self.output_dir.strip()
        if not path:
            return
        os.makedirs(path, exist_ok=True)
        try:
            if sys.platform == "win32":
                os.startfile(path)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
        except Exception as exc:
            self._show_modal("Error", f"Could not open folder:\n{exc}",
                             (("OK", None, "glass"),))

    def _collect_extensions(self) -> list:
        exts = [ext for ext, pill in zip(PRESET_EXTENSIONS, self.ext_pills)
                if pill.checked]
        raw_custom = self.entry_custom_ext.value.strip()
        if raw_custom:
            for item in raw_custom.split(","):
                cleaned = item.strip()
                if cleaned:
                    if not cleaned.startswith("."):
                        cleaned = "." + cleaned
                    if cleaned not in exts:
                        exts.append(cleaned)
        return exts

    def _get_unit_multiplier(self) -> int:
        return {
            "B": 1,
            "KB": 1024,
            "MB": 1024 ** 2,
            "GB": 1024 ** 3,
        }[self.size_unit]

    def _validate_inputs(self) -> dict:
        out_dir = self.entry_dir.value.strip()
        if not out_dir:
            raise ValueError("Please specify a valid output directory.")

        try:
            count = int(self.entry_count.value)
            if count <= 0:
                raise ValueError
        except ValueError:
            raise ValueError("Number of files must be a positive integer.")

        try:
            if self.size_mode == "fixed":
                val = float(self.entry_fixed.value)
                if val < 0:
                    raise ValueError
                min_val = max_val = val
            else:
                min_val = float(self.entry_min.value)
                max_val = float(self.entry_max.value)
                if min_val < 0 or max_val < min_val:
                    raise ValueError
        except ValueError:
            raise ValueError(
                "Please enter valid non-negative file sizes (Min <= Max).")

        extensions = self._collect_extensions()
        if not extensions:
            raise ValueError(
                "Select at least one file extension or enter a custom one.")

        try:
            folder_limit = int(self.entry_per_folder.value)
            if folder_limit <= 0:
                raise ValueError
        except ValueError:
            raise ValueError(
                "Max files per folder must be a positive integer.")

        try:
            thread_count = int(self.entry_threads.value)
            if not (1 <= thread_count <= 128):
                raise ValueError
        except ValueError:
            raise ValueError("Worker threads must be between 1 and 128.")

        mult = self._get_unit_multiplier()
        return {
            "out_dir": out_dir,
            "count": count,
            "min_bytes": int(min_val * mult),
            "max_bytes": int(max_val * mult),
            "extensions": extensions,
            "random_mode": self.drop_mode.value,
            "naming_pattern": self.drop_naming.value,
            "prefix": self.entry_prefix.value.strip() or "file",
            "use_subfolders": self.chk_subfolder.checked,
            "folder_limit": folder_limit,
            "thread_count": thread_count,
        }

    def _estimate_text(self) -> str:
        try:
            count = int(self.entry_count.value)
        except ValueError:
            count = 0
        mult = self._get_unit_multiplier()
        if self.size_mode == "fixed":
            try:
                avg = float(self.entry_fixed.value) * mult
            except ValueError:
                avg = 0.0
        else:
            try:
                lo = float(self.entry_min.value) * mult
                hi = float(self.entry_max.value) * mult
                avg = (lo + hi) / 2
            except ValueError:
                avg = 0.0
        return "~" + self._format_bytes(count * avg)

    def _show_modal(self, title, body, buttons, callback=None):
        self.modal = Modal(self, title, body, buttons)
        self._modal_callback = callback

    def _ask_yes_no(self, title, body, callback):
        self._modal_callback = callback
        self.modal = Modal(
            self, title, body,
            (("Yes", True, "green"), ("No", False, "glass")))

    def _start_generation(self):
        if self.is_running:
            return

        try:
            config = self._validate_inputs()
        except ValueError as err:
            self._show_modal("Invalid Configuration", str(err),
                             (("OK", None, "glass"),))
            return

        avg_bytes = (config["min_bytes"] + config["max_bytes"]) / 2
        total_est = config["count"] * avg_bytes
        if total_est > 50 * (1024 ** 3):
            self._ask_yes_no(
                "Large Disk Usage Warning",
                f"You are about to generate approximately "
                f"{self._format_bytes(total_est)} "
                f"across {config['count']:,} files.\n\nDo you want to "
                f"proceed?",
                lambda ok: self._begin_generation(config) if ok else None,
            )
            return

        self._begin_generation(config)

    def _begin_generation(self, config: dict):
        self.is_running = True
        self.stop_event.clear()
        self.btn_start.set_enabled(False)
        self.btn_stop.set_enabled(True)
        self.progress_bar.set_progress(0, config["count"])
        self.stat_files = f"0 / {config['count']:,}"
        self.stat_data = "0.00 MB"
        self.stat_speed = "0.0 MB/s"
        self.stat_time = "0.0s"
        self.status_text = "Engine idle - ready to generate."

        self.worker_thread = threading.Thread(
            target=self._generation_worker,
            args=(config,),
            daemon=True,
        )
        self.worker_thread.start()

    def _stop_generation(self):
        if self.is_running:
            self.stop_event.set()
            self.status_text = "Stopping... finishing active writes..."
            self.btn_stop.set_enabled(False)

    def _post_ui(self, fn):
        with self._queue_lock:
            self._ui_queue.append(fn)

    def drain_ui_queue(self):
        while True:
            with self._queue_lock:
                if not self._ui_queue:
                    return
                fn = self._ui_queue.popleft()
            try:
                fn()
            except Exception:
                pass

    # ------------------------------------------------------------------ #
    # Generation engine (ported verbatim from the tkinter edition)        #
    # ------------------------------------------------------------------ #

    def _format_bytes(self, num: float) -> str:
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if num < 1024 or unit == "TB":
                return f"{num:.2f} {unit}" if unit != "B" else \
                    f"{int(num)} B"
            num /= 1024.0
        return f"{num:.2f} TB"

    def _generate_filename(
        self, index: int, total: int, pattern: str, prefix: str, ext: str
    ) -> str:
        pad = max(4, len(str(total)))
        if pattern.startswith("Prefix + index"):
            base = f"{prefix}_{index:0{pad}d}"
        elif pattern.startswith("Unique ID"):
            base = str(uuid.uuid4())
        elif pattern.startswith("Random name"):
            chars = string.ascii_letters + string.digits
            base = "".join(random.choices(chars, k=16))
        elif pattern.startswith("Date + index"):
            ts = int(time.time() * 1000)
            base = f"{prefix}_{ts}_{index:0{pad}d}"
        else:
            base = f"{prefix}_{index:0{pad}d}"
        return f"{base}{ext}"

    def _build_chunk_producer(self, mode: str):
        pool_size = 16 * 1024 * 1024

        if mode.startswith("Random bytes (secure"):
            return lambda n, ext: os.urandom(n)

        elif mode.startswith("Random bytes (fast"):
            return lambda n, ext: random.randbytes(n)

        elif mode.startswith("Readable text"):
            table = self._ascii_trans_table
            return lambda n, ext: os.urandom(n).translate(table)

        elif mode.startswith("Fake structured data"):
            pools = {}
            levels = ("INFO", "WARN", "DEBUG", "ERROR")
            services = ("auth-api", "worker-01", "db-shard", "cache-node",
                        "gateway")

            for target_ext in (".json", ".csv", ".xml", ".default"):
                lines = []
                cur = 0
                while cur < pool_size:
                    if target_ext == ".json":
                        rec = (
                            f'{{"id":{random.randint(1, 9999999)},'
                            f'"service":"{random.choice(services)}",'
                            f'"latency_ms":{random.uniform(0.5, 450.0):.2f},'
                            f'"ok":{random.choice(["true", "false"])}\n'
                        )
                    elif target_ext == ".csv":
                        rec = (
                            f"{random.randint(100000, 999999)},"
                            f"{random.choice(services)},"
                            f"{random.choice(levels)},"
                            f"{random.uniform(10.0, 9999.9):.2f}\n"
                        )
                    elif target_ext == ".xml":
                        rec = (
                            f'<event id="{random.randint(1, 999999)}" '
                            f'level="{random.choice(levels)}">'
                            f"{random.getrandbits(64):016x}</event>\n"
                        )
                    else:
                        rec = (
                            f"2026-12-01T{random.randint(0,23):02d}:"
                            f"{random.randint(0,59):02d}:"
                            f"{random.randint(0,59):02d}Z "
                            f"[{random.choice(levels)}] "
                            f"[{random.choice(services)}] "
                            f"tx={random.getrandbits(64):016x} status=200\n"
                        )
                    lines.append(rec)
                    cur += len(rec)
                pools[target_ext] = memoryview(
                    "".join(lines).encode("utf-8")[:pool_size]
                )

            def structured_chunk(n: int, ext: str):
                mv = pools.get(ext, pools[".default"])
                if n < pool_size:
                    offset = random.randint(0, pool_size - n)
                    return mv[offset : offset + n]
                return mv[:n]

            return structured_chunk

        elif mode.startswith("Zero-filled"):
            zero_mv = memoryview(bytearray(pool_size))
            return lambda n, ext: zero_mv[:n] if n <= pool_size else zero_mv

        else:
            seed_mv = memoryview(os.urandom(pool_size))
            return lambda n, ext: seed_mv[:n] if n <= pool_size else seed_mv

    def _generation_worker(self, config: dict):
        start_time = time.perf_counter()
        total_files = config["count"]
        out_dir = config["out_dir"]
        chunk_size = 8 * 1024 * 1024

        bytes_written = 0
        files_created = 0
        last_file_name = ""
        stats_lock = threading.Lock()
        first_error = None

        try:
            os.makedirs(out_dir, exist_ok=True)

            use_subfolders = (
                config["use_subfolders"] and total_files >
                config["folder_limit"]
            )
            if use_subfolders:
                num_batches = (total_files - 1) // config["folder_limit"] + 1
                for b_idx in range(1, num_batches + 1):
                    os.makedirs(
                        os.path.join(out_dir, f"batch_{b_idx:04d}"),
                        exist_ok=True,
                    )

            chunk_producer = self._build_chunk_producer(config["random_mode"])

            def create_single_file(idx: int):
                nonlocal bytes_written, files_created, last_file_name, \
                    first_error
                if self.stop_event.is_set() or first_error is not None:
                    return

                try:
                    if use_subfolders:
                        batch_idx = (idx - 1) // config["folder_limit"] + 1
                        target_dir = os.path.join(
                            out_dir, f"batch_{batch_idx:04d}")
                    else:
                        target_dir = out_dir

                    ext = random.choice(config["extensions"])
                    filename = self._generate_filename(
                        idx, total_files, config["naming_pattern"],
                        config["prefix"], ext
                    )
                    filepath = os.path.join(target_dir, filename)

                    if config["min_bytes"] == config["max_bytes"]:
                        target_size = config["min_bytes"]
                    else:
                        target_size = random.randint(
                            config["min_bytes"], config["max_bytes"]
                        )

                    remaining = target_size
                    local_written = 0

                    with open(
                        filepath,
                        "wb",
                        buffering=min(chunk_size, max(4096, target_size)),
                    ) as f:
                        while remaining > 0:
                            if self.stop_event.is_set():
                                break
                            to_write = min(chunk_size, remaining)
                            data = chunk_producer(to_write, ext)
                            f.write(data)
                            written_now = len(data)
                            remaining -= written_now
                            local_written += written_now

                            if target_size > chunk_size * 2:
                                with stats_lock:
                                    bytes_written += local_written
                                    last_file_name = filename
                                local_written = 0

                    with stats_lock:
                        bytes_written += local_written
                        if not self.stop_event.is_set():
                            files_created += 1
                            last_file_name = filename

                except Exception as exc:
                    with stats_lock:
                        if first_error is None:
                            first_error = str(exc)
                    self.stop_event.set()

            with ThreadPoolExecutor(
                    max_workers=config["thread_count"]) as executor:
                window_size = config["thread_count"] * 64
                next_idx = 1

                while next_idx <= total_files and \
                        not self.stop_event.is_set():
                    end_idx = min(total_files, next_idx + window_size - 1)
                    futures = [
                        executor.submit(create_single_file, i)
                        for i in range(next_idx, end_idx + 1)
                    ]
                    next_idx = end_idx + 1

                    while any(not f.done() for f in futures):
                        if self.stop_event.is_set():
                            break
                        time.sleep(0.1)
                        with stats_lock:
                            snap_files = files_created
                            snap_bytes = bytes_written
                            snap_name = last_file_name
                        self._post_ui_update(
                            snap_files, total_files, snap_bytes, start_time,
                            snap_name
                        )

            elapsed = max(0.001, time.perf_counter() - start_time)
            was_stopped = self.stop_event.is_set() and first_error is None
            self._post_ui(
                lambda fc=files_created, tf=total_files, bw=bytes_written,
                el=elapsed, ws=was_stopped, err=first_error:
                self._on_generation_finished(fc, tf, bw, el, ws, err))

        except Exception as exc:
            elapsed = max(0.001, time.perf_counter() - start_time)
            self._post_ui(
                lambda fc=files_created, tf=total_files, bw=bytes_written,
                el=elapsed, err=str(exc):
                self._on_generation_finished(fc, tf, bw, el, False, err))

    def _post_ui_update(self, files_done, total_files, bytes_written,
                        start_time, current_name):
        elapsed = max(0.001, time.perf_counter() - start_time)
        mb_written = bytes_written / (1024 ** 2)
        speed_mbs = mb_written / elapsed

        def _update():
            self.progress_bar.set_progress(files_done, total_files)
            self.status_text = f"Writing: {current_name}"
            self.stat_files = f"{files_done:,} / {total_files:,}"
            self.stat_data = self._format_bytes(bytes_written)
            self.stat_speed = f"{speed_mbs:,.1f} MB/s"
            self.stat_time = f"{elapsed:.1f}s"

        self._post_ui(_update)

    def _on_generation_finished(self, files_created, total_files,
                                bytes_written, elapsed, was_stopped,
                                error_msg):
        self.is_running = False
        self.btn_start.set_enabled(True)
        self.btn_stop.set_enabled(False)
        self.progress_bar.set_progress(files_created, total_files)

        mb_written = bytes_written / (1024 ** 2)
        speed_mbs = mb_written / elapsed
        self.stat_files = f"{files_created:,} / {total_files:,}"
        self.stat_data = self._format_bytes(bytes_written)
        self.stat_speed = f"{speed_mbs:,.1f} MB/s"
        self.stat_time = f"{elapsed:.2f}s"

        if error_msg:
            self.status_text = f"Generation failed: {error_msg}"
        elif was_stopped:
            self.status_text = f"Stopped - {files_created:,} files written."
        else:
            self.status_text = "Done! Files are ready in the output folder."

    # ------------------------------------------------------------------ #
    # Main loop                                                           #
    # ------------------------------------------------------------------ #

    def run(self):
        while self.running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.running = False
                elif event.type == pygame.VIDEORESIZE:
                    self.W = max(900, event.w)
                    self.H = max(640, event.h)
                    self.window = pygame.display.set_mode(
                        (self.W, self.H), self.flags)
                    apply_native_window_icon()
                    self.layout()
                else:
                    self.handle_event(event)

            self.drain_ui_queue()
            self._animate_scroll(self.clock.get_time() / 1000.0)
            self.draw()
            self.clock.tick(60)

        pygame.quit()


def main():
    os.environ.setdefault("SDL_VIDEO_CENTERED", "1")
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "VulcanoSoftware.BulkFileForge")
        except Exception:
            pass
    ForgeApp().run()


if __name__ == "__main__":
    main()
