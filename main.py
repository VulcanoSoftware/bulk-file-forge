#!/usr/bin/env python3
"""Bulk File Forge — pygame Frutiger Aero edition.

A Windows 7 / Frutiger Aero style GUI (pygame) for bulk-generating test files.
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

APP_TITLE = "Bulk File Forge — file generator"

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
    ("10 000 × 512 KB", 10000, 512, "KB", "preset_bolt.png"),
    ("100 × 100 MB", 100, 100, "MB", "preset_box.png"),
    ("1 × 10 GB stress", 1, 10, "GB", "preset_flame.png"),
)

PRESET_EXTENSIONS = (
    ".bin", ".txt", ".json", ".csv", ".log", ".dat", ".xml",
)

PAL = {
    "bg_top": (128, 182, 230),
    "bg_bottom": (206, 235, 250),
    "card": (244, 250, 254),
    "card_top": (252, 254, 255),
    "card_bottom": (214, 235, 250),
    "border": (124, 163, 200),
    "edge_hi": (255, 255, 255),
    "edge_lo": (108, 150, 188),
    "fg": (30, 52, 74),
    "fg_soft": (88, 112, 134),
    "cyan": (30, 143, 213),
    "cyan_dark": (18, 108, 168),
    "emerald": (58, 167, 87),
    "emerald_dark": (38, 124, 60),
    "danger": (216, 74, 58),
    "danger_dark": (168, 48, 36),
    "input_bg": (255, 255, 255),
    "input_border": (146, 177, 202),
    "glass_top": (232, 245, 253),
    "glass_bottom": (178, 209, 233),
    "band_top": (192, 222, 246),
    "band_bottom": (142, 182, 222),
    "title_dark": (24, 44, 66),
    "accent_stripe": (30, 143, 213),
    "progress_track": (214, 229, 241),
    "progress_fill_a": (126, 205, 74),
    "progress_fill_b": (72, 158, 52),
    "progress_fill_gloss": (255, 255, 255),
    "shadow": (40, 70, 100),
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
) -> pygame.Surface:
    """Per-pixel Aero glass face with edge ring, gradient body, rim light and
    an optional baked drop shadow. Rendered at SS then smoothscaled down.
    Results are cached globally (identical params produce identical pixels)."""
    top = tuple(top)
    bottom = tuple(bottom)
    edge = tuple(edge)
    key = ("glass", w, h, top, bottom, edge, radius, glossy, shadow)
    hit = _FACE_CACHE.get(key)
    if hit is not None:
        return hit

    sw, sh = max(2, w * SS), max(2, h * SS)
    hr = radius * SS
    shadow_px = shadow * SS
    full_w = sw + shadow_px * 2
    full_h = sh + shadow_px * 2 + (shadow_px // 2 if shadow else 0)
    surf = pygame.Surface((max(2, full_w), max(2, full_h)), pygame.SRCALPHA)

    shadow_color = with_alpha(PAL["shadow"], 60)
    for y in range(full_h):
        by = y - shadow_px
        i_left = corner_inset(by, sh, hr)
        i_right = corner_inset(sh - 1 - by, sh, hr)
        fade = 1.0 - min(1.0, abs(y - (shadow_px + sh / 2)) / max(1.0, sh))
        alpha = int(60 * max(0.25, fade))
        x0 = shadow_px - i_left
        x1 = shadow_px + sw - i_right
        if x1 > x0:
            surf.fill(
                (shadow_color[0], shadow_color[1], shadow_color[2], alpha),
                (x0, y, x1 - x0, 1),
            )

    body = pygame.Surface((sw, sh), pygame.SRCALPHA)
    mid = mix(top, bottom, 0.5)
    for y in range(sh):
        t = y / max(1, sh - 1)
        if t < 0.5:
            c = mix(top, mid, t / 0.5)
        else:
            c = mix(mid, bottom, (t - 0.5) / 0.5)
        i_left = corner_inset(y, sh, hr)
        i_right = corner_inset(sh - 1 - y, sh, hr)
        span = sw - i_left - i_right
        if span > 0:
            body.fill((*c, 255), (i_left, y, span, 1))

    edge_dark = with_alpha(mix(edge, (18, 38, 58), 0.32), 240)
    edge_hi = with_alpha(PAL["edge_hi"], 235)
    edge_soft = with_alpha(mix(edge, (255, 255, 255), 0.30), 215)
    edge_lo = with_alpha(edge, 215)
    for y in range(sh):
        i_left = corner_inset(y, sh, hr)
        i_right = corner_inset(sh - 1 - y, sh, hr)
        if sw - i_left - i_right < 2:
            continue
        body.set_at((i_left, y), edge_dark)
        body.set_at((sw - 1 - i_right, y), edge_dark)
        i2l, i2r = i_left + 1, i_right + 1
        if sw - i2l - i2r < 2:
            continue
        if y <= 1:
            c = edge_hi
        elif y >= sh - 2:
            c = edge_lo
        else:
            c = edge_soft
        body.set_at((i2l, y), c)
        body.set_at((sw - 1 - i2r, y), c)

    if glossy and sh > 16:
        gloss_h = int(sh * 0.45)
        gloss = pygame.Surface((sw, gloss_h), pygame.SRCALPHA)
        rr = min(hr, max(2, gloss_h // 2))
        for y in range(gloss_h):
            a = int(90 * (1.0 - y / max(1, gloss_h)))
            i_left = corner_inset(y, gloss_h, rr)
            i_right = corner_inset(gloss_h - 1 - y, gloss_h, rr)
            span = sw - i_left - i_right
            if span > 0:
                gloss.fill((255, 255, 255, a), (i_left, y, span, 1))
        body.blit(gloss, (0, 1))

    surf.blit(body, (shadow_px, shadow_px))
    if SS > 1:
        surf = pygame.transform.smoothscale(
            surf, (max(1, full_w // SS), max(1, full_h // SS))
        )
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
        shadow=6,
    )


def band_surface(w: int, h: int) -> pygame.Surface:
    """Explorer-style glass hero band: gradient glass, horizon gloss,
    soft light streaks and a soft bottom shadow zone."""
    sw, sh = max(2, w * SS), max(2, h * SS)
    zone = sh + 4 * SS
    surf = pygame.Surface((sw, zone), pygame.SRCALPHA)
    for y in range(sh):
        t = y / max(1, sh - 1)
        c = mix(hexc(PAL["band_top"]), hexc(PAL["band_bottom"]), t)
        surf.fill((*c, 255), (0, y, sw, 1))
    horizon = int(sh * 0.48)
    for y in range(horizon):
        a = int(85 * (1.0 - y / max(1, horizon)))
        surf.fill((255, 255, 255, a), (0, y, sw, 1))
    surf.fill((255, 255, 255, 50), (0, horizon, sw, SS))
    for y in range(horizon, sh):
        t = (y - horizon) / max(1, sh - horizon)
        surf.fill((255, 255, 255, int(26 * (1.0 - t))), (0, y, sw, 1))
    streaks = pygame.Surface((sw, sh), pygame.SRCALPHA)
    for k, (frac, alpha) in enumerate(((0.16, 13), (0.36, 9), (0.62, 7))):
        y0 = int(sh * frac)
        x0 = int(sw * (0.04 + 0.20 * k))
        ln = int(sw * 0.32)
        half = max(1, ln // 2)
        band_h = max(SS, int(sh * 0.05))
        for i in range(ln):
            x = x0 + i
            if x >= sw:
                break
            a = int(alpha * (1.0 - abs(i - half) / half))
            if a > 0:
                streaks.fill((255, 255, 255, a), (x, y0, 1, band_h))
    surf.blit(streaks, (0, 0))
    surf.fill(with_alpha(hexc(PAL["edge_hi"]), 210), (0, 0, sw, SS))
    surf.fill(with_alpha(hexc(PAL["edge_lo"]), 190), (0, sh - SS, sw, SS))
    for i in range(4 * SS):
        a = int(46 * (1.0 - i / (4 * SS)))
        surf.fill((PAL["shadow"][0], PAL["shadow"][1], PAL["shadow"][2], a),
                  (0, sh + i, sw, 1))
    surf = pygame.transform.smoothscale(surf, (max(1, w), max(1, h + 4)))
    return surf


def bg_gradient_surface(w: int, h: int) -> pygame.Surface:
    """Win7-style aurora wallpaper: sky gradient, soft glow blobs and
    flowing translucent ribbons (deterministic; cached by the caller)."""
    rng = random.Random(20250202)
    surf = pygame.Surface((w, h))
    top = hexc(PAL["bg_top"])
    bottom = hexc(PAL["bg_bottom"])
    for y in range(h):
        surf.fill(mix(top, bottom, y / max(1, h - 1)), (0, y, w, 1))

    fx = pygame.Surface((w, h), pygame.SRCALPHA)

    def glow(cx, cy, r, color, alpha):
        steps = max(8, min(60, r // 8))
        for i in range(steps, 0, -1):
            rad = max(1, int(r * i / steps))
            a = int(alpha * (1.0 - i / steps) ** 1.6)
            if a <= 0:
                continue
            pygame.draw.circle(fx, (*color, a), (cx, cy), rad)

    glow(int(w * 0.82), int(h * 0.08), int(w * 0.40), (255, 255, 255), 90)
    glow(int(w * 0.10), int(h * 0.45), int(w * 0.28), (110, 225, 185), 50)
    glow(int(w * 0.60), int(h * 0.98), int(w * 0.36), (150, 200, 255), 60)
    surf.blit(fx, (0, 0))

    rw, rh = max(2, w // 2), max(2, h // 2)
    ribbons = pygame.Surface((rw, rh), pygame.SRCALPHA)
    for idx in range(5):
        base_y = rh * (0.18 + 0.16 * idx)
        amp = rh * (0.055 + 0.018 * (idx % 3))
        freq = 0.7 + 0.35 * (idx % 3)
        phase = rng.uniform(0, 6.28)
        drift = rng.uniform(-rh * 0.05, rh * 0.05)
        thick = max(2, int(rh * rng.uniform(0.020, 0.050)))
        col = (255, 255, 255) if idx % 2 == 0 else (208, 244, 255)
        alpha = rng.randint(10, 22)
        pts_top, pts_bot = [], []
        for x in range(-2, rw + 3, 4):
            yv = (base_y + drift * (x / max(1.0, rw))
                  + amp * math.sin(x / max(1.0, rw) * math.pi * freq + phase))
            pts_top.append((x, yv))
            pts_bot.append((x, yv + thick))
        pygame.draw.polygon(ribbons, (*col, alpha), pts_top + pts_bot[::-1])
    ribbons = pygame.transform.smoothscale(ribbons, (max(1, w), max(1, h)))
    surf.blit(ribbons, (0, 0))
    return surf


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
        surf = fallback_app_icon(size or 24)
    if size is not None and surf.get_size() != (size, size):
        surf = pygame.transform.smoothscale(surf, (size, size))
    _icon_cache[key] = surf
    return surf


def fallback_app_icon(size: int = 24) -> pygame.Surface:
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    pygame.draw.rect(
        surf, hexc(PAL["cyan"]), (size // 8, size // 8,
                                  size - size // 4, size - size // 4),
        border_radius=max(2, size // 5),
    )
    return surf


def app_icon() -> pygame.Surface:
    return icon_surface("app_icon.png", 32)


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


def draw_text(surf, text, pos, size=14, bold=False, color=(30, 52, 74)):
    surf.blit(TextCache.render(text, size, bold, tuple(color)), pos)


_GLOW_CACHE: dict = {}
_GLOW_ORDER: deque = deque()


def draw_text_glow(surf, text, pos, size, bold=True, color=(24, 44, 66),
                   glow=(255, 255, 255), glow_alpha=125):
    """Dark text over a soft, pre-blurred white halo (Aero headline look)."""
    key = (text, size, bold, tuple(glow))
    halo = _GLOW_CACHE.get(key)
    if halo is None:
        base = FontBank.get(size, bold).render(text, True, glow)
        w, h = base.get_size()
        tmp = pygame.Surface((w + 12, h + 12), pygame.SRCALPHA)
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1),
                       (-1, -1), (1, -1), (-1, 1), (1, 1)):
            tmp.blit(base, (6 + dx, 6 + dy))
        up = pygame.transform.smoothscale(
            tmp, (tmp.get_width() * 2, tmp.get_height() * 2))
        halo = pygame.transform.smoothscale(up, tmp.get_size())
        halo.set_alpha(glow_alpha)
        _GLOW_CACHE[key] = halo
        _GLOW_ORDER.append(key)
        while len(_GLOW_ORDER) > 16:
            _GLOW_CACHE.pop(_GLOW_ORDER.popleft(), None)
    surf.blit(halo, (pos[0] - 6, pos[1] - 6))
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


# --------------------------------------------------------------------------- #
# Widgets                                                                      #
# --------------------------------------------------------------------------- #

def button_face(w: int, h: int, kind: str, state: str) -> pygame.Surface:
    key = ("btn", w, h, kind, state)
    hit = _FACE_CACHE.get(key)
    if hit is not None:
        return hit
    base = GlassButton.kinds[kind]
    if state == "disabled":
        top = mix(base["top"], (240, 244, 248), 0.55)
        bottom = mix(base["bottom"], (240, 244, 248), 0.55)
        edge = mix(base["edge"], (208, 216, 224), 0.6)
    elif state == "hover":
        top = mix(base["top"], (255, 255, 255), 0.5)
        bottom = mix(base["bottom"], (255, 255, 255), 0.28)
        edge = mix(base["edge"], PAL["cyan"], 0.4)
    elif state == "pressed":
        top = mix(base["bottom"], (0, 0, 0), 0.05)
        bottom = mix(base["top"], (0, 0, 0), 0.02)
        edge = mix(base["edge"], (0, 0, 0), 0.15)
    else:
        top, bottom, edge = base["top"], base["bottom"], base["edge"]
    face = glass_face_surface(w, h, top=top, bottom=bottom, edge=edge,
                              radius=8, glossy=True, shadow=0)
    return _cache_face(key, face)


def glow_ring_surface(w: int, h: int, color, radius: int = 8) -> pygame.Surface:
    """Soft outer glow halo (Win7 hover glow) for a w x h rounded rect."""
    key = ("glow", w, h, tuple(color), radius)
    hit = _FACE_CACHE.get(key)
    if hit is not None:
        return hit
    pad = 5
    surf = pygame.Surface((w + pad * 2, h + pad * 2), pygame.SRCALPHA)
    for i in range(pad, 0, -1):
        d = pad - i
        a = min(150, int(120 * (1.0 - d / pad) ** 1.6) + 12)
        pygame.draw.rect(
            surf, (*color, a),
            (pad - i, pad - i, w + i * 2, h + i * 2),
            width=1, border_radius=radius + i,
        )
    return _cache_face(key, surf)


class GlassButton:
    kinds = {
        "glass": {"top": (252, 254, 255), "bottom": (198, 222, 242),
                  "edge": (140, 175, 208), "text": (24, 44, 66)},
        "green": {"top": (150, 214, 118), "bottom": (58, 150, 56),
                  "edge": (40, 110, 44), "text": (255, 255, 255)},
        "red": {"top": (242, 148, 132), "bottom": (196, 62, 48),
                "edge": (140, 46, 36), "text": (255, 255, 255)},
    }

    def __init__(self, app, label, size=(160, 34), kind="glass",
                 icon=None, icon_disabled=None, on_click=None,
                 text_size=15, bold=True):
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
            return (150, 162, 174)
        return self.kinds[self.kind]["text"]

    def draw(self, surf):
        if not self.visible:
            return
        w, h = self.rect.size
        if not self.enabled:
            state = "disabled"
        elif self.pressed:
            state = "pressed"
        elif self.hover:
            state = "hover"
        else:
            state = "normal"
        face = self.face(w, h, state)
        shadow_off = 1 if state == "pressed" else 0
        if state == "hover":
            glow_col = {"glass": (80, 170, 240), "green": (90, 200, 90),
                        "red": (240, 120, 100)}[self.kind]
            glow = glow_ring_surface(w, h, glow_col)
            surf.blit(glow, (self.rect.x - 5, self.rect.y - 5 + shadow_off))
        surf.blit(face, (self.rect.x, self.rect.y + shadow_off))
        icon = None
        if self.icon is not None:
            icon = self.icon if self.enabled else (
                self.icon_disabled or self.icon)
        text_surf = TextCache.render(self.label, self.text_size, self.bold,
                                     self.text_color())
        total_w = text_surf.get_width()
        if icon is not None:
            total_w += icon.get_width() + 8
        x = self.rect.x + (w - total_w) // 2
        y = self.rect.y + (h - text_surf.get_height()) // 2 + shadow_off
        if icon is not None:
            iy = self.rect.y + (h - icon.get_height()) // 2 + shadow_off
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
        self.caret = len(value)
        self.blink = 0.0
        self._face: dict = {}

    def face(self, w: int, h: int) -> pygame.Surface:
        key = (w, h, self.focused)
        if key in self._face:
            return self._face[key]
        sw, sh = w * SS, h * SS
        surf = pygame.Surface((sw, sh), pygame.SRCALPHA)
        rr = 4 * SS
        for y in range(sh):
            t = y / max(1, sh - 1)
            c = mix((233, 240, 246), (255, 255, 255), t)
            i_left, i_right = row_insets(y, sh, sw, rr)
            span = sw - i_left - i_right
            if span > 0:
                surf.fill((*c, 255), (i_left, y, span, 1))
        border = with_alpha(hexc(PAL["cyan"]), 255) if self.focused \
            else with_alpha(hexc(PAL["input_border"]), 255)
        for y in range(sh):
            i_left, i_right = row_insets(y, sh, sw, rr)
            if sw - i_left - i_right < 2:
                continue
            surf.set_at((i_left, y), border)
            surf.set_at((sw - 1 - i_right, y), border)
        if self.focused:
            glow = with_alpha(hexc(PAL["cyan"]), 90)
            for y in range(sh):
                i_left, i_right = row_insets(y, sh, sw, rr)
                for x in (i_left - 1, sw - i_right):
                    if 0 <= x < sw:
                        surf.set_at((x, y), glow)
        surf = pygame.transform.smoothscale(surf, (w, h))
        self._face[key] = surf
        return surf

    def draw(self, surf):
        w, h = self.rect.size
        surf.blit(self.face(w, h), self.rect.topleft)
        text_surf = TextCache.render(self.value, 15, False, PAL["fg"])
        max_text_w = w - 16
        shown = self.value
        if text_surf.get_width() > max_text_w:
            while shown and FontBank.get(15).size(shown)[0] > max_text_w:
                shown = shown[1:]
            text_surf = TextCache.render("…" + shown, 15, False, PAL["fg"])
        ty = self.rect.y + (h - text_surf.get_height()) // 2
        surf.blit(text_surf, (self.rect.x + 8, ty))
        if self.focused:
            self.blink += self.app.clock.get_time() / 1000.0
            if (self.blink % 1.0) < 0.55:
                cw = FontBank.get(15).size(self.value[:self.caret])[0]
                cx = min(self.rect.x + 8 + cw, self.rect.right - 6)
                pygame.draw.line(
                    surf, hexc(PAL["cyan_dark"]),
                    (cx, self.rect.y + 6), (cx, self.rect.bottom - 6), 2,
                )

    def handle(self, event, pos) -> bool:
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
        self._face: dict = {}

    @property
    def value(self) -> str:
        return self.options[self.index]

    def set(self, value: str):
        if value in self.options and value != self.value:
            self.index = self.options.index(value)
            if self.on_change:
                self.on_change(value)

    def face(self, w: int, h: int) -> pygame.Surface:
        key = (w, h)
        if key not in self._face:
            self._face[key] = glass_face_surface(
                w, h, top=(250, 253, 255), bottom=(210, 231, 246),
                edge=PAL["input_border"], radius=6, glossy=True, shadow=0)
        return self._face[key]

    def draw(self, surf):
        w, h = self.rect.size
        surf.blit(self.face(w, h), self.rect.topleft)
        text_surf = TextCache.render(self.value, 14, False, PAL["fg"])
        ty = self.rect.y + (h - text_surf.get_height()) // 2
        surf.blit(text_surf, (self.rect.x + 10, ty))
        ax = self.rect.right - 22
        ay = self.rect.centery
        pygame.draw.polygon(
            surf, hexc(PAL["cyan_dark"]),
            [(ax, ay - 2), (ax + 10, ay - 2), (ax + 5, ay + 5)],
        )

    def draw_list(self, surf):
        if not self.open:
            return
        line_h = 30
        list_h = min(len(self.options), 6) * line_h + 8
        list_rect = pygame.Rect(
            self.rect.x, self.rect.bottom + 2, self.width, list_h)
        panel = glass_face_surface(
            self.width, list_h, top=(252, 254, 255),
            bottom=(228, 240, 250), edge=PAL["border"], radius=8,
            glossy=False, shadow=4)
        surf.blit(panel, list_rect.topleft)
        mouse = pygame.mouse.get_pos()
        mouse = (mouse[0], mouse[1] + self.app.scroll)
        for i, opt in enumerate(self.options[:6]):
            item = pygame.Rect(list_rect.x + 4,
                               list_rect.y + 4 + i * line_h,
                               self.width - 8, line_h)
            if item.collidepoint(mouse):
                pygame.draw.rect(surf, with_alpha(hexc(PAL["cyan"]), 70),
                                 item, border_radius=5)
            color = PAL["cyan_dark"] if i == self.index else PAL["fg"]
            ts = TextCache.render(opt, 14, i == self.index, color)
            surf.blit(ts, (item.x + 8,
                           item.y + (line_h - ts.get_height()) // 2))
        if len(self.options) > 6:
            ts = TextCache.render("…", 14, False, PAL["fg_soft"])
            surf.blit(ts, (list_rect.centerx - 4, list_rect.bottom - 18))

    def list_rect(self) -> pygame.Rect:
        list_h = min(len(self.options), 6) * 30 + 8
        return pygame.Rect(self.rect.x, self.rect.bottom + 2, self.width,
                           list_h)

    def handle(self, event, pos) -> bool:
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.open:
                if self.list_rect().collidepoint(pos):
                    idx = (pos[1] - (self.list_rect().y + 4)) // 30
                    if 0 <= idx < len(self.options):
                        old = self.value
                        self.index = idx
                        if self.on_change and self.value != old:
                            self.on_change(self.value)
                self.open = False
                return True
            if self.rect.collidepoint(pos):
                self.open = True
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
        state = "hover" if self.hover else "normal"
        face = button_face(box.w, box.h, "glass", state)
        surf.blit(face, box.topleft)
        if self.checked:
            pygame.draw.lines(
                surf, hexc(PAL["emerald_dark"]), False,
                [(box.x + 4, box.y + 10), (box.x + 8, box.y + 15),
                 (box.x + 16, box.y + 5)], 3,
            )
        ts = TextCache.render(self.label, 15, False, PAL["fg"])
        surf.blit(ts, (box.right + 8, self.rect.y + (26 - ts.get_height()) // 2))

    def handle(self, event, pos) -> bool:
        if event.type == pygame.MOUSEMOTION:
            self.hover = self.rect.collidepoint(pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(pos):
                self.checked = not self.checked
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
        state = "pressed" if self.checked else (
            "hover" if self.hover else "normal")
        kind = "green" if self.checked else "glass"
        face = button_face(*self.rect.size, kind, state)
        surf.blit(face, self.rect.topleft)
        color = (255, 255, 255) if self.checked else PAL["fg_soft"]
        ts = TextCache.render(self.label, 14, self.checked, color)
        surf.blit(ts, (self.rect.x + (self.rect.w - ts.get_width()) // 2,
                       self.rect.y + (self.rect.h - ts.get_height()) // 2))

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

    def set_progress(self, done: int, total: int):
        self.value = (done / total) if total > 0 else 0.0

    def track(self, w: int, h: int) -> pygame.Surface:
        key = (w, h)
        if key not in self._track:
            sw, sh = w * SS, h * SS
            rr = 5 * SS
            surf = pygame.Surface((sw, sh), pygame.SRCALPHA)
            for y in range(sh):
                t = y / max(1, sh - 1)
                c = mix((226, 238, 247), (244, 250, 254), t)
                i_left, i_right = row_insets(y, sh, sw, rr)
                span = sw - i_left - i_right
                if span > 0:
                    surf.fill((*c, 255), (i_left, y, span, 1))
            for y in range(sh):
                i_left, i_right = row_insets(y, sh, sw, rr)
                if sw - i_left - i_right < 2:
                    continue
                surf.set_at((i_left, y), with_alpha(hexc(PAL["border"]), 255))
                surf.set_at((sw - 1 - i_right, y),
                            with_alpha(hexc(PAL["border"]), 255))
            surf = pygame.transform.smoothscale(surf, (w, h))
            self._track[key] = surf
        return self._track[key]

    def fill_surface(self, fw: int, fh: int) -> pygame.Surface:
        key = (fw, fh)
        hit = self._fills.get(key)
        if hit is not None:
            return hit
        sw, sh = max(2, fw * SS), max(2, fh * SS)
        rr = 4 * SS
        fill = pygame.Surface((sw, sh), pygame.SRCALPHA)
        for y in range(sh):
            t = y / max(1, sh - 1)
            if t < 0.4:
                c = mix((230, 255, 210), hexc(PAL["progress_fill_a"]), t / 0.4)
            elif t < 0.72:
                c = mix(hexc(PAL["progress_fill_a"]),
                        hexc(PAL["progress_fill_b"]), (t - 0.4) / 0.32)
            else:
                c = mix(hexc(PAL["progress_fill_b"]),
                        mix(hexc(PAL["progress_fill_b"]), (0, 0, 0), 0.12),
                        (t - 0.72) / 0.28)
            i_left, i_right = row_insets(y, sh, sw, rr)
            span = sw - i_left - i_right
            if span > 0:
                fill.fill((*c, 255), (i_left, y, span, 1))
        gloss_h = int(sh * 0.42)
        gloss = pygame.Surface((sw, gloss_h), pygame.SRCALPHA)
        for y in range(gloss_h):
            a = int(110 * (1.0 - y / max(1, gloss_h)))
            gloss.fill((255, 255, 255, a), (2 * SS, y,
                                            max(0, sw - 4 * SS), 1))
        fill.blit(gloss, (0, 0))
        fill = pygame.transform.smoothscale(fill, (fw, fh))
        self._fills[key] = fill
        if len(self._fills) > 48:
            self._fills.pop(next(iter(self._fills)))
        return fill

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


class Sparkline:
    def __init__(self, app, width=180, height=44):
        self.app = app
        self.width = width
        self.height = height
        self.rect = pygame.Rect(0, 0, width, height)
        self.samples: deque = deque(maxlen=80)

    def reset(self):
        self.samples.clear()

    def push(self, value: float):
        self.samples.append(value)

    def draw(self, surf):
        bg = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        bg.fill((255, 255, 255, 110))
        pygame.draw.rect(bg, with_alpha(hexc(PAL["border"]), 200),
                         (0, 0, self.width, self.height), 1, border_radius=6)
        surf.blit(bg, self.rect.topleft)
        ts = TextCache.render("MB/s", 11, False, PAL["fg_soft"])
        surf.blit(ts, (self.rect.x + 8, self.rect.y + 5))
        if len(self.samples) < 2:
            base_y = self.rect.bottom - 3
            for x in range(self.rect.x + 4, self.rect.right - 4, 8):
                pygame.draw.line(surf, with_alpha(hexc(PAL["border"]), 120),
                                 (x, base_y), (min(x + 4, self.rect.right - 4),
                                               base_y), 1)
            return
        peak = max(self.samples) or 1.0
        pts = []
        n = len(self.samples)
        for i, v in enumerate(self.samples):
            x = self.rect.x + 2 + (self.width - 6) * i / (n - 1)
            y = self.rect.bottom - 3 - (self.height - 10) * (v / peak)
            pts.append((x, max(self.rect.y + 2, y)))
        pygame.draw.lines(surf, hexc(PAL["cyan"]), False, pts, 2)
        if len(pts) >= 2:
            pygame.draw.polygon(
                surf, with_alpha(hexc(PAL["cyan"]), 45),
                pts + [(pts[-1][0], self.rect.bottom - 2),
                       (pts[0][0], self.rect.bottom - 2)],
            )


class Modal:
    def __init__(self, app, title, body, buttons, icon=None):
        self.app = app
        self.title = title
        self.body = body
        self.icon = icon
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
        lines = wrap_text(self.body, 15, panel_w - 60)
        panel_h = 120 + len(lines) * 21 + 60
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
        dim = pygame.Surface((w, h), pygame.SRCALPHA)
        dim.fill((24, 44, 66, 90))
        surf.blit(dim, (0, 0))
        panel = self.panel
        face = glass_face_surface(panel.w, panel.h, top=(250, 253, 255),
                                  bottom=(222, 238, 250), edge=PAL["border"],
                                  radius=12, glossy=True, shadow=8)
        surf.blit(face, panel.topleft)
        tx = panel.x + 24
        ty = panel.y + 20
        if self.icon is not None:
            surf.blit(self.icon, (tx, ty - 2))
            tx += self.icon.get_width() + 10
        ts = TextCache.render(self.title, 18, True, PAL["title_dark"])
        surf.blit(ts, (tx, ty))
        ly = panel.y + 56
        for line in self.lines:
            surf.blit(TextCache.render(line, 15, False, PAL["fg"]),
                      (panel.x + 24, ly))
            ly += 21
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
        dim = pygame.Surface((w, h), pygame.SRCALPHA)
        dim.fill((24, 44, 66, 90))
        surf.blit(dim, (0, 0))
        panel = pygame.Rect(0, 0, 640, 520)
        panel.center = (w // 2, h // 2)
        self.panel = panel
        face = glass_face_surface(panel.w, panel.h, top=(250, 253, 255),
                                  bottom=(222, 238, 250), edge=PAL["border"],
                                  radius=12, glossy=True, shadow=8)
        surf.blit(face, panel.topleft)
        ts = TextCache.render("Choose a folder", 18, True, PAL["title_dark"])
        surf.blit(ts, (panel.x + 24, panel.y + 18))
        path_rect = pygame.Rect(panel.x + 24, panel.y + 52, panel.w - 48, 30)
        pygame.draw.rect(surf, (255, 255, 255), path_rect, border_radius=4)
        pygame.draw.rect(surf, hexc(PAL["input_border"]), path_rect, 1,
                         border_radius=4)
        shown = self.path
        while shown and FontBank.get(14).size(shown)[0] > path_rect.w - 16:
            shown = shown[4:] if shown.startswith("…") else shown[1:]
        surf.blit(TextCache.render("…" + shown if shown != self.path else
                                   shown, 14, False, PAL["fg"]),
                  (path_rect.x + 8, path_rect.y + 7))
        self.btn_up = GlassButton(self.app, "↑ Up", size=(80, 30))
        self.btn_up.rect = pygame.Rect(panel.x + 24, panel.y + 92, 80, 30)
        self.btn_up.on_click = self.up
        self.btn_use = GlassButton(self.app, "Use this folder", size=(160, 32),
                                   kind="green")
        self.btn_use.rect = pygame.Rect(panel.right - 200, panel.bottom - 46,
                                        160, 32)
        self.btn_use.on_click = lambda: self._finish(self.path)
        self.btn_cancel = GlassButton(self.app, "Cancel", size=(110, 32))
        self.btn_cancel.rect = pygame.Rect(panel.right - 320,
                                           panel.bottom - 46, 110, 32)
        self.btn_cancel.on_click = lambda: self._finish(None)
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
            surf.blit(TextCache.render(self.entries[idx], 14, False,
                                       PAL["fg"]),
                      (row.x + 28, row.y + (row_h - 16) // 2))
        if self.error:
            surf.blit(TextCache.render(self.error, 13, False,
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

KPI_ACCENTS = {
    "files": (58, 167, 87),
    "data": (30, 143, 213),
    "speed": (232, 148, 44),
    "time": (148, 96, 210),
}


class ForgeApp:
    CONTENT_W = 1240
    PAD = 20

    def __init__(self):
        pygame.init()
        pygame.display.set_caption(APP_TITLE)
        pygame.display.set_icon(app_icon())
        self.flags = pygame.RESIZABLE
        self.window = pygame.display.set_mode((1280, 900), self.flags)
        self.W, self.H = self.window.get_size()
        self.clock = pygame.time.Clock()
        self.running = True
        self.scroll = 0
        self.content_h = 0
        self.wide = self.W >= 1060
        self._band_cache: dict = {}
        self._bg_cache: dict = {}
        self.bg = None
        self.band = None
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

        self.status_text = "Engine idle — ready to generate."
        self.stat_files = "0 / 0"
        self.stat_data = "0.00 MB"
        self.stat_speed = "0.0 MB/s"
        self.stat_time = "0.0s"

    def _build_widgets(self):
        self.hero_bolt = icon_surface("hero_bolt.png", 44)
        self.section_icons = {
            "dest": icon_surface("section_folder.png", 22),
            "types": icon_surface("section_file.png", 22),
            "content": icon_surface("section_bolt.png", 22),
            "exec": icon_surface("section_chart.png", 22),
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
            self, "▶ Generate files", size=(220, 42), kind="green",
            icon=icon_surface("btn_play.png", 22),
            icon_disabled=icon_surface("btn_play_disabled.png", 22),
            text_size=17)
        self.btn_start.on_click = self._start_generation
        self.btn_stop = GlassButton(
            self, "■ Stop", size=(140, 42), kind="red",
            icon=icon_surface("btn_stop.png", 22),
            icon_disabled=icon_surface("btn_stop_disabled.png", 22),
            text_size=17)
        self.btn_stop.on_click = self._stop_generation
        self.btn_stop.set_enabled(False)

        self.progress_bar = ProgressBar(self, width=420, height=26)
        self.sparkline = Sparkline(self, width=200, height=48)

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
        bolt_x = x0
        self.title_pos = (x0 + 54, 30)
        self.subtitle_pos = (x0 + 54, 68)
        presets_y = 100
        self.presets_label_pos = (x0 + 2, presets_y + 8)
        px = x0 + 130
        for btn in self.preset_btns:
            btn.rect = pygame.Rect(px, presets_y, btn.size[0], btn.size[1])
            px += btn.size[0] + 12

        y = 142 + 22

        def card(x, y, cw, ch):
            return pygame.Rect(x, y, cw, ch)

        ch1, ch2, ch3, ch4 = 300, 340, 340, 340
        if self.wide:
            col_w = (content_w - 20) // 2
            self.card_dest = card(x0, y, col_w, ch1)
            self.card_types = card(x0 + col_w + 20, y, col_w, ch1)
            y2 = y + ch1 + 20
            self.card_content = card(x0, y2, col_w, ch2)
            self.card_exec = card(x0 + col_w + 20, y2, col_w, ch4)
        else:
            self.card_dest = card(x0, y, content_w, ch1)
            self.card_types = card(x0, y + ch1 + 20, content_w, 220)
            self.card_content = card(x0, y + ch1 + 240, content_w, ch3)
            self.card_exec = card(x0, y + ch1 + ch3 + 260, content_w, ch4)

        c = self.card_dest
        self.lbl_dir_pos = (c.x + 24, c.y + 48)
        self.entry_dir.rect = pygame.Rect(c.x + 24, c.y + 70, c.w - 270, 30)
        self.btn_browse.rect = pygame.Rect(self.entry_dir.rect.right + 10,
                                           c.y + 70, 110, 30)
        self.btn_open.rect = pygame.Rect(self.btn_browse.rect.right + 10,
                                         c.y + 70, 80, 30)
        self.lbl_count_pos = (c.x + 24, c.y + 122)
        self.entry_count.rect = pygame.Rect(c.x + 24, c.y + 144, 120, 30)
        self.lbl_size_pos = (c.x + 190, c.y + 122)
        self.radio_fixed_pos.topleft = (c.x + 190, c.y + 148)
        self.radio_random_pos.topleft = (c.x + 330, c.y + 148)
        self.entry_fixed.rect = pygame.Rect(c.x + 190, c.y + 172, 100, 30)
        self.drop_unit.rect = pygame.Rect(c.x + 300, c.y + 172, 90, 30)
        self.entry_min.rect = pygame.Rect(c.x + 396, c.y + 172, 90, 30)
        self.entry_max.rect = pygame.Rect(c.x + 492, c.y + 172, 90, 30)
        self.lbl_total_pos = (c.x + 24, c.y + 226)
        self.est_size_pos = (c.x + 130, c.y + 226)

        c = self.card_types
        pill_x = c.x + 24
        pill_y = c.y + 52
        for pill in self.ext_pills:
            pill.rect = pygame.Rect(pill_x, pill_y, 76, 28)
            pill_x += 80
            if pill_x + 76 > c.right - 24:
                pill_x = c.x + 24
                pill_y += 36
        self.lbl_custom_pos = (c.x + 24, pill_y + 42)
        self.entry_custom_ext.rect = pygame.Rect(c.x + 130, pill_y + 38, 200,
                                                 30)
        self.custom_hint_pos = (c.x + 340, pill_y + 44)

        c = self.card_content
        self.lbl_mode_pos = (c.x + 24, c.y + 46)
        self.drop_mode.rect = pygame.Rect(c.x + 24, c.y + 68, 430, 30)
        self.lbl_naming_pos = (c.x + 24, c.y + 116)
        self.drop_naming.rect = pygame.Rect(c.x + 24, c.y + 138, 430, 30)
        self.lbl_prefix_pos = (c.x + 24, c.y + 196)
        self.entry_prefix.rect = pygame.Rect(c.x + 24, c.y + 218, 160, 30)
        self.lbl_threads_pos = (c.x + 220, c.y + 196)
        self.entry_threads.rect = pygame.Rect(c.x + 220, c.y + 218, 90, 30)
        self.lbl_per_folder_pos = (c.x + 350, c.y + 198)
        self.entry_per_folder.rect = pygame.Rect(c.x + 350, c.y + 218, 90, 30)
        self.chk_subfolder.rect = pygame.Rect(c.x + 24, c.y + 278, 240, 26)

        c = self.card_exec
        self.btn_start.rect = pygame.Rect(c.x + 24, c.y + 46, 220, 42)
        self.btn_stop.rect = pygame.Rect(c.x + 260, c.y + 46, 140, 42)
        self.progress_bar.rect = pygame.Rect(c.x + 24, c.y + 106, 380, 26)
        self.status_pos = (c.x + 24, c.y + 140)
        kpi_y = c.y + 176
        kx = c.x + 24
        self.kpi_rects = []
        for key in ("files", "data", "speed", "time"):
            rect = pygame.Rect(kx, kpi_y, 136, 92)
            self.kpi_rects.append((key, rect))
            kx += 142
        if self.wide:
            self.sparkline.rect = pygame.Rect(c.x + 420, c.y + 98, 166, 44)
        else:
            self.sparkline.rect = pygame.Rect(c.right - 224, c.y + 106, 200,
                                              48)

        self.content_h = max(self.card_content.bottom,
                             self.card_exec.bottom,
                             self.card_types.bottom,
                             self.card_dest.bottom) + 24
        max_scroll = max(0, self.content_h + 260 - self.H)
        self.scroll = max(0, min(self.scroll, max_scroll))
        self._band_cache.clear()
        self._bg_cache.clear()
        self.bg = None
        self.band = None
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
        if self.band is None or self.band.get_width() != self.W:
            key = ("band", self.W)
            if key in self._band_cache:
                self.band = self._band_cache[key]
            else:
                self.band = band_surface(self.W, 142)
                self._band_cache[key] = self.band

    # ------------------------------------------------------------------ #
    # Drawing                                                             #
    # ------------------------------------------------------------------ #

    def _content_surface(self):
        want = (self.W, self.content_h + 260)
        if self.content_surf is None or \
                self.content_surf.get_size() != want:
            self.content_surf = pygame.Surface(want, pygame.SRCALPHA)
        self.content_surf.fill((0, 0, 0, 0))
        return self.content_surf

    def draw(self):
        self._ensure_backgrounds()
        surf = self.window
        surf.blit(self.bg, (0, 0))
        surf.blit(self.band, (0, 0))

        surf.blit(self.hero_bolt, (self.x0, 28))
        draw_text_glow(surf, "⚡ Bulk File Forge", self.title_pos, 28,
                       True, PAL["title_dark"])
        st = TextCache.render(
            "Generate thousands of test files in seconds — pick a folder, "
            "set a size, press Start.", 15, False, PAL["fg_soft"])
        surf.blit(st, self.subtitle_pos)
        surf.blit(TextCache.render("Quick presets:", 15, True, PAL["fg"]),
                  self.presets_label_pos)

        for btn in self.preset_btns:
            btn.draw(surf)

        csurf = self._content_surface()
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
            t = TextCache.render(title, 17, True, PAL["title_dark"])
            csurf.blit(t, (card_rect.x + 54, card_rect.y + 15))
            pygame.draw.rect(
                csurf, hexc(PAL["accent_stripe"]),
                (card_rect.x + 24, card_rect.y + 44, 44, 4),
                border_radius=2,
            )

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
        self.sparkline.draw(csurf)
        self._draw_radios(csurf)
        for btn in (self.btn_browse, self.btn_open, self.btn_start,
                    self.btn_stop):
            btn.draw(csurf)
        for dd in (self.drop_unit, self.drop_mode, self.drop_naming):
            dd.draw_list(csurf)

        surf.blit(csurf, (0, -self.scroll))

        if self.browser is not None:
            self.browser.draw(surf)
        if self.modal is not None:
            self.modal.draw(surf)

        pygame.display.flip()

    def _draw_radios(self, surf):
        for rect, label, selected in (
            (self.radio_fixed_pos, "Fixed size", self.size_mode == "fixed"),
            (self.radio_random_pos, "Random range",
             self.size_mode == "range"),
        ):
            pygame.draw.circle(surf, (255, 255, 255), rect.center, 9)
            pygame.draw.circle(surf, hexc(PAL["input_border"]), rect.center,
                               9, 2)
            if selected:
                pygame.draw.circle(surf, hexc(PAL["cyan"]), rect.center, 5)
                pygame.draw.circle(surf, with_alpha(hexc(PAL["cyan"]), 70),
                                   rect.center, 11, 1)
            surf.blit(TextCache.render(label, 14, True, PAL["fg"]),
                      (rect.right + 8, rect.y - 2))

    def _draw_dest_card(self, surf):
        c = self.card_dest
        surf.blit(TextCache.render("Save location:", 15, True, PAL["fg"]),
                  self.lbl_dir_pos)
        surf.blit(TextCache.render("How many files:", 15, True, PAL["fg"]),
                  self.lbl_count_pos)
        surf.blit(TextCache.render("Size of each file:", 15, True, PAL["fg"]),
                  self.lbl_size_pos)
        surf.blit(TextCache.render("Total size:", 15, True, PAL["fg"]),
                  self.lbl_total_pos)
        surf.blit(TextCache.render(self._estimate_text(), 15, True,
                                   hexc(PAL["cyan_dark"])),
                  self.est_size_pos)

    def _draw_types_card(self, surf):
        c = self.card_types
        surf.blit(TextCache.render("Extra types:", 15, True, PAL["fg"]),
                  self.lbl_custom_pos)
        surf.blit(TextCache.render("e.g. .iso, .tmp, .bak", 13, False,
                                   PAL["fg_soft"]),
                  self.custom_hint_pos)

    def _draw_content_card(self, surf):
        c = self.card_content
        surf.blit(TextCache.render("Contents:", 15, True, PAL["fg"]),
                  self.lbl_mode_pos)
        surf.blit(TextCache.render("File name pattern:", 15, True, PAL["fg"]),
                  self.lbl_naming_pos)
        surf.blit(TextCache.render("File prefix:", 15, True, PAL["fg"]),
                  self.lbl_prefix_pos)
        surf.blit(TextCache.render("Parallel workers:", 15, True, PAL["fg"]),
                  self.lbl_threads_pos)
        surf.blit(TextCache.render("Max files per folder:", 13, False,
                                   PAL["fg_soft"]),
                  self.lbl_per_folder_pos)

    def _draw_exec_card(self, surf):
        c = self.card_exec
        surf.blit(TextCache.render(self.status_text, 14, False,
                                   PAL["fg_soft"]),
                  self.status_pos)
        kpis = (
            ("files", "Files created", self.stat_files),
            ("data", "Data written", self.stat_data),
            ("speed", "Speed", self.stat_speed),
            ("time", "Elapsed", self.stat_time),
        )
        for (key, rect), (kpi_key, caption, value) in zip(
                self.kpi_rects, kpis):
            tile = glass_face_surface(
                rect.w, rect.h, top=(252, 254, 255), bottom=(216, 236, 250),
                edge=PAL["border"], radius=8, glossy=True, shadow=3)
            surf.blit(tile, rect.topleft)
            icon = self.kpi_icons[kpi_key]
            surf.blit(icon, (rect.x + 10, rect.y + 10))
            surf.blit(TextCache.render(caption, 12, False, PAL["fg_soft"]),
                      (rect.x + 48, rect.y + 14))
            vs = TextCache.render(value, 17, True, PAL["title_dark"])
            surf.blit(vs, (rect.x + 12, rect.y + 50))
            pygame.draw.rect(
                surf, with_alpha(KPI_ACCENTS[kpi_key], 170),
                (rect.x + 12, rect.bottom - 9, rect.w - 24, 3),
                border_radius=2,
            )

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
                max_scroll = max(0, self.content_h + 260 - self.H)
                self.scroll = max(0, min(max_scroll,
                                         self.scroll - int(event.y * 40)))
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
            if btn.handle(event, pos):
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

    def _show_modal(self, title, body, buttons, icon=None, callback=None):
        self.modal = Modal(self, title, body, buttons, icon)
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
        self.sparkline.reset()
        self.progress_bar.set_progress(0, config["count"])
        self.stat_files = f"0 / {config['count']:,}"
        self.stat_data = "0.00 MB"
        self.stat_speed = "0.0 MB/s"
        self.stat_time = "0.0s"
        self.status_text = "Engine idle — ready to generate."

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
            self.sparkline.push(speed_mbs)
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
        self.sparkline.push(speed_mbs)

        self.stat_files = f"{files_created:,} / {total_files:,}"
        self.stat_data = self._format_bytes(bytes_written)
        self.stat_speed = f"{speed_mbs:,.1f} MB/s"
        self.stat_time = f"{elapsed:.2f}s"

        if error_msg:
            self.status_text = f"Generation failed: {error_msg}"
        elif was_stopped:
            self.status_text = f"Stopped — {files_created:,} files written."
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
                    self.W, self.H = event.w, event.h
                    self.window = pygame.display.set_mode(
                        (self.W, self.H), self.flags)
                    self.layout()
                else:
                    self.handle_event(event)

            self.drain_ui_queue()
            self.draw()
            self.clock.tick(60)

        pygame.quit()


def main():
    os.environ.setdefault("SDL_VIDEO_CENTERED", "1")
    ForgeApp().run()


if __name__ == "__main__":
    main()
