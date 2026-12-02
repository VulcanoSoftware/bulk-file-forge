import os
import sys
import time
import uuid
import random
import string
import threading
import subprocess
import base64
import struct
import zlib
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter import font as tkfont


def _hex_to_rgb(color: str) -> tuple:
    return tuple(int(color[i : i + 2], 16) for i in (1, 3, 5))


def _mix(c1: tuple, c2: tuple, t: float) -> tuple:
    return tuple(int(round(a + (b - a) * t)) for a, b in zip(c1, c2))


def _mix_hex(c1: str, c2: str, t: float) -> str:
    a = _hex_to_rgb(c1)
    b = _hex_to_rgb(c2)
    return "#%02x%02x%02x" % tuple(int(round(x + (y - x) * t)) for x, y in zip(a, b))


def _point_in_poly(px: float, py: float, pts: tuple) -> bool:
    inside = False
    j = len(pts) - 2
    for i in range(0, len(pts), 2):
        xi, yi = pts[i], pts[i + 1]
        xj, yj = pts[j], pts[j + 1]
        if (yi > py) != (yj > py) and px < (xj - xi) * (py - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


_BOLT_POINTS = (
    0.58, 0.04, 0.24, 0.56, 0.47, 0.56,
    0.36, 0.96, 0.76, 0.40, 0.52, 0.40, 0.70, 0.04,
)


def _glyph_bolt(x, y, s):
    return _point_in_poly(x / s, y / s, _BOLT_POINTS)


def _glyph_folder(x, y, s):
    u, v = x / s, y / s
    tab = 0.14 <= u <= 0.46 and 0.20 <= v <= 0.34
    body = 0.14 <= u <= 0.86 and 0.30 <= v <= 0.80
    return tab or body


def _glyph_file(x, y, s):
    u, v = x / s, y / s
    if not (0.24 <= u <= 0.76 and 0.12 <= v <= 0.88):
        return False
    return not (u > 0.60 and v < 0.26 and (u - 0.60) + (0.26 - v) > 0.14)


def _glyph_chart(x, y, s):
    u, v = x / s, y / s
    if v > 0.86 or v < 0.10:
        return False
    if 0.16 <= u <= 0.30:
        return v >= 0.54
    if 0.43 <= u <= 0.57:
        return v >= 0.34
    if 0.70 <= u <= 0.84:
        return v >= 0.16
    return False


def _png_photo_data(width: int, height: int, pixel_fn) -> str:
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        for x in range(width):
            raw.extend(pixel_fn(x, y))

    def _chunk(tag: bytes, payload: bytes) -> bytes:
        return (
            struct.pack(">I", len(payload))
            + tag
            + payload
            + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)
        )

    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", header)
        + _chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + _chunk(b"IEND", b"")
    )
    return base64.b64encode(png).decode("ascii")

def _glass_face_data(w: int, h: int, top: str, bottom: str, edge: str, radius: int, glossy: bool, shadow: bool = False) -> str:
    """Renders a Windows 7 style glossy glass button face as base64 PNG data."""
    top_rgb = _hex_to_rgb(top)
    bot_rgb = _hex_to_rgb(bottom)
    edge_rgb = _hex_to_rgb(edge)
    white = (255, 255, 255)
    shadow_rgb = (60, 92, 124)
    lit = _mix(top_rgb, white, 0.55 if glossy else 0.2)
    drop = 3 if shadow else 0
    r = float(max(2, min(radius, (w - 2) // 2, (h - 2 - drop) // 2)))
    bw = w / 2.0 - r
    bh = (h - drop) / 2.0 - r

    def rect_d(px, py, dy):
        qx = abs(px) - bw
        qy = abs(py - dy) - bh
        ox = qx if qx > 0.0 else 0.0
        oy = qy if qy > 0.0 else 0.0
        return (ox * ox + oy * oy) ** 0.5 + min(max(qx, qy), 0.0) - r

    def pixel(x, y):
        px = x + 0.5 - w / 2.0
        py = y + 0.5 - h / 2.0
        d = rect_d(px, py, 0.0)
        alpha = max(0.0, min(1.0, 0.5 - d))
        if alpha <= 0.0:
            if shadow:
                ds = rect_d(px, py, 1.2)
                if ds < 3.2:
                    a = int(70 * max(0.0, 1.0 - max(0.0, ds) / 3.2))
                    if a > 0:
                        return (shadow_rgb[0], shadow_rgb[1], shadow_rgb[2], a)
            return (0, 0, 0, 0)
        yn = (y + 0.5) / (h - drop)
        if glossy:
            if yn < 0.5:
                col = _mix(lit, top_rgb, yn * 2.0)
            else:
                col = _mix(top_rgb, bot_rgb, (yn - 0.5) * 2.0)
        else:
            col = _mix(top_rgb, bot_rgb, yn)
        edge_band = max(0.0, min(1.0, 0.5 - abs(d + 0.5)))
        rim_band = max(0.0, min(1.0, 0.5 - abs(d + 1.6)))
        col = _mix(col, edge_rgb, edge_band)
        col = _mix(col, white, rim_band * (0.55 if glossy else 0.35))
        return (col[0], col[1], col[2], int(alpha * 255))

    return _png_photo_data(w, h, pixel)


def _band_row_colors(h: int) -> list:
    """Vertical gloss gradient rows for the Explorer style glass band."""
    rows = []
    for y in range(h):
        yn = (y + 0.5) / h
        if yn < 0.14:
            col = _mix_hex("#f2f9fe", "#e0effb", yn / 0.14)
        elif yn < 0.60:
            col = _mix_hex("#e0effb", "#cfe5f7", (yn - 0.14) / 0.46)
        else:
            col = _mix_hex("#cfe5f7", "#bdd9f1", min(1.0, (yn - 0.60) / 0.10))
        rows.append(col)
    return rows


def _corner_inset(dy: float, r: float) -> float:
    if dy >= r:
        return 0.0
    return r - (r * r - (r - dy) * (r - dy)) ** 0.5


def _render_icon_data(accent_hex: str, glyph, size: int = 28) -> str:
    base = _hex_to_rgb(accent_hex)
    hi = _mix(base, (255, 255, 255), 0.45)
    lo = _mix(base, (0, 0, 0), 0.35)
    radius = size // 3

    def base_pixel(x, y):
        r, g, b = _mix(hi, lo, (x + y) / (2 * (size - 1)))
        if glyph(x, y, size):
            r = g = b = 255
        a = 255
        near_x = min(x, size - 1 - x)
        near_y = min(y, size - 1 - y)
        if near_x < radius and near_y < radius:
            dx2 = radius - near_x - 0.5
            dy2 = radius - near_y - 0.5
            if dx2 * dx2 + dy2 * dy2 > radius * radius:
                a = 0
        return (r, g, b, a)

    def pixel(x, y):
        rs = gs = bs = total_a = 0
        for sx in (0.25, 0.75):
            for sy in (0.25, 0.75):
                r, g, b, a = base_pixel(x + sx - 0.5, y + sy - 0.5)
                rs += r * a
                gs += g * a
                bs += b * a
                total_a += a
        if total_a == 0:
            return (0, 0, 0, 0)
        return (
            int(rs / total_a),
            int(gs / total_a),
            int(bs / total_a),
            int(total_a / 4),
        )

    return _png_photo_data(size, size, pixel)


class RoundedCard(tk.Canvas):
    """
    Custom Canvas-based card container with smooth rounded corners,
    subtle glowing border, top accent stripe, and auto-resizing inner frame.
    """

    def __init__(
        self,
        parent,
        bg_outer: str,
        bg_card: str,
        border_color: str,
        accent_color: str,
        radius: int = 16,
        pad_x: int = 18,
        pad_y: int = 16,
    ):
        super().__init__(
            parent,
            bg=bg_outer,
            highlightthickness=0,
            bd=0,
        )
        self.bg_outer = bg_outer
        self.bg_card = bg_card
        self.border_color = border_color
        self.accent_color = accent_color
        self.radius = radius
        self.pad_x = pad_x
        self.pad_y = pad_y
        self._row_cache = {}

        self.inner = tk.Frame(self, bg=bg_card)
        self._win_id = self.create_window(
            (pad_x, pad_y), window=self.inner, anchor="nw"
        )

        self.bind("<Configure>", self._on_canvas_configure)
        self.inner.bind("<Configure>", self._on_inner_configure)

    def _on_inner_configure(self, _event=None):
        req_h = self.inner.winfo_reqheight() + (self.pad_y * 2)
        if self.winfo_height() != req_h:
            self.configure(height=req_h)
        self._redraw()

    def _on_canvas_configure(self, event):
        inner_w = max(10, event.width - (self.pad_x * 2))
        self.itemconfigure(self._win_id, width=inner_w)
        self._redraw()

    def _round_rect_points(self, x1, y1, x2, y2, r):
        return [
            x1 + r, y1,
            x2 - r, y1,
            x2, y1,
            x2, y1 + r,
            x2, y2 - r,
            x2, y2,
            x2 - r, y2,
            x1 + r, y2,
            x1, y2,
            x1, y2 - r,
            x1, y1 + r,
            x1, y1,
        ]

    def _redraw(self):
        self.delete("card_bg")
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 20 or h < 20:
            return

        r = min(self.radius, w // 4, h // 4)

        # Soft Aero drop shadow behind the card
        self.create_polygon(
            self._round_rect_points(4, 5, w, h + 1, r),
            smooth=True,
            fill=_mix_hex(self.bg_outer, "#1c3a55", 0.15),
            outline="",
            tags="card_bg",
        )

        rows = self._row_cache.get(h)
        if rows is None:
            shade = _mix_hex(self.bg_card, "#24425e", 0.5)
            rows = []
            for y in range(h):
                col = self.bg_card
                g = max(0.0, 1.0 - y / 10.0)
                if g > 0:
                    col = _mix_hex(col, "#ffffff", g * 0.5)
                s = max(0.0, 1.0 - (h - 1 - y) / 14.0)
                if s > 0:
                    col = _mix_hex(col, shade, s * 0.12)
                rows.append(col)
            self._row_cache[h] = rows

        # Glossy glass body, row by row so the gloss stays smooth
        for y in range(1, h - 1):
            inset = 1.0 + max(
                _corner_inset(y + 0.5, r),
                _corner_inset(h - 1 - y - 0.5, r),
            )
            x1 = inset
            x2 = w - 1 - inset
            if x2 <= x1:
                continue
            self.create_rectangle(
                x1, y, x2, y + 1, fill=rows[y], outline="", tags="card_bg"
            )

        # Crisp glass border
        pts = self._round_rect_points(1, 1, w - 2, h - 2, r)
        self.create_polygon(
            pts,
            smooth=True,
            fill="",
            outline=self.border_color,
            width=1.5,
            tags="card_bg",
        )
        # Glowing top accent highlight bar
        bar_w = min(110, max(50, w // 4))
        self.create_line(
            self.pad_x,
            2,
            self.pad_x + bar_w,
            2,
            fill=self.accent_color,
            width=3,
            capstyle="round",
            tags="card_bg",
        )
        self.tag_lower("card_bg")


class NeonProgressBar(tk.Canvas):
    """
    Custom sleek neon progress bar with gradient-like dual tone fill,
    percentage overlay, and smooth visual updates.
    """

    def __init__(self, parent, bg_card: str, trough: str, fill_primary: str, fill_glow: str):
        super().__init__(
            parent,
            height=28,
            bg=bg_card,
            highlightthickness=0,
            bd=0,
        )
        self.trough = trough
        self.fill_primary = fill_primary
        self.fill_glow = fill_glow
        self._value = 0.0
        self._maximum = 100.0
        self.bind("<Configure>", lambda e: self._draw())

    def set_progress(self, value: float, maximum: float):
        self._value = max(0.0, value)
        self._maximum = max(1.0, maximum)
        self._draw()

    def _fill_pill(self, x1, y1, x2, y2, color, cap_w):
        cap = max(2, min((y2 - y1) // 2, cap_w))
        self.create_oval(x1, y1, x1 + cap * 2, y2, fill=color, outline="")
        self.create_oval(x2 - cap * 2, y1, x2, y2, fill=color, outline="")
        if x1 + cap < x2 - cap:
            self.create_rectangle(x1 + cap, y1, x2 - cap, y2, fill=color, outline="")

    def _draw(self):
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 10:
            return

        r = h // 2
        # Recessed glass trough
        self.create_rectangle(r, 2, w - r, h - 2, fill=self.trough, outline="")
        self.create_oval(2, 2, h - 2, h - 2, fill=self.trough, outline="")
        self.create_oval(w - h + 2, 2, w - 2, h - 2, fill=self.trough, outline="")
        self.create_line(r, 3, w - r, 3, fill=_mix_hex(self.trough, "#000000", 0.10))

        ratio = min(1.0, self._value / self._maximum)
        fill_w = int((w - 4) * ratio)

        if fill_w > 6:
            end_x = min(w - 2, 2 + fill_w)
            mid_y = h // 2 + 1
            lit = _mix_hex(self.fill_primary, "#ffffff", 0.42)
            self._fill_pill(2, 2, end_x, mid_y, lit, fill_w // 2)
            self._fill_pill(2, mid_y, end_x, h - 2, self.fill_primary, fill_w // 2)
            self.create_line(
                4,
                mid_y - 1,
                max(4, end_x - 3),
                mid_y - 1,
                fill=_mix_hex(self.fill_primary, "#ffffff", 0.6),
            )
            cap_g = min(h - 4, fill_w)
            self.create_oval(
                max(2, end_x - cap_g), 2, end_x, h - 2,
                fill=self.fill_glow, outline=""
            )

        pct = ratio * 100.0
        self.create_text(
            w // 2,
            h // 2,
            text=f"{pct:5.1f}%",
            fill="#173f66",
            font=("Segoe UI", 11, "bold"),
        )


class ThroughputSparkline(tk.Canvas):
    """
    Real-time live throughput sparkline chart showing MB/s history over time.
    """

    def __init__(self, parent, bg_card: str, line_color: str, fill_color: str, border_color: str):
        super().__init__(
            parent,
            height=72,
            bg=bg_card,
            highlightthickness=1,
            highlightbackground=border_color,
            bd=0,
        )
        self.line_color = line_color
        self.fill_color = fill_color
        self.samples = deque([0.0] * 40, maxlen=40)
        self.bind("<Configure>", lambda e: self._draw())

    def push(self, mbs: float):
        self.samples.append(max(0.0, mbs))
        self._draw()

    def reset(self):
        self.samples = deque([0.0] * 40, maxlen=40)
        self._draw()

    def _draw(self):
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 20 or h < 10:
            return

        # Subtle grid line
        self.create_line(0, h // 2, w, h // 2, fill="#b9d4e8", dash=(3, 3))

        peak = max(max(self.samples), 10.0)
        n = len(self.samples)
        step_x = w / max(1, n - 1)

        pts = []
        for i, val in enumerate(self.samples):
            x = i * step_x
            y = h - 4 - ((val / peak) * (h - 10))
            pts.extend([x, y])

        if len(pts) >= 4:
            poly_pts = [0, h] + pts + [w, h]
            self.create_polygon(poly_pts, fill=self.fill_color, outline="")
            self.create_line(pts, fill=self.line_color, width=2, smooth=True)


class ForgeButton(tk.Canvas):
    """Windows 7 style glass button with a per-pixel rendered gloss face, a PNG icon, hover state, and a dimmed disabled state."""

    def __init__(
        self,
        parent,
        text: str,
        command=None,
        icon=None,
        icon_disabled=None,
        bg_outer: str = "#ffffff",
        face=("#eaf5fd", "#c9e2f6"),
        face_hover=None,
        face_disabled=("#e6eef5", "#d2dfea"),
        text_color: str = "#123c63",
        text_color_disabled: str = "#7e93a5",
        edge: str = "#8fb8d9",
        edge_disabled: str = "#b9c9d6",
        font=("Segoe UI", 12, "bold"),
        radius: int = 12,
        pad_x: int = 16,
        pad_y: int = 9,
        icon_gap: int = 8,
    ):
        self._font_obj = tkfont.Font(font=font)
        text_w = self._font_obj.measure(text)
        icon_w = icon.width() if icon is not None else 0
        icon_h = icon.height() if icon is not None else 0
        req_w = pad_x * 2 + text_w + (icon_gap + icon_w if icon is not None else 0)
        req_h = pad_y * 2 + max(self._font_obj.metrics("linespace"), icon_h)

        super().__init__(
            parent,
            width=req_w,
            height=req_h,
            bg=bg_outer,
            highlightthickness=0,
            bd=0,
        )
        self._command = command
        self._text = text
        self._icon = icon
        self._icon_disabled = icon_disabled if icon_disabled is not None else icon
        self._face = face
        self._face_hover = face_hover if face_hover is not None else face
        self._face_disabled = face_disabled
        self._text_color = text_color
        self._text_color_disabled = text_color_disabled
        self._edge = edge
        self._edge_disabled = edge_disabled
        self._font = font
        self._radius = radius
        self._icon_gap = icon_gap
        self._req_w = req_w
        self._req_h = req_h
        self._hover = False
        self._enabled = True
        self._face_cache = {}

        self.bind("<Button-1>", self._on_click)
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<Configure>", lambda e: self._draw())
        self._draw()

    def _set_hover(self, hover: bool):
        if self._enabled and hover != self._hover:
            self._hover = hover
            self._draw()

    def _on_click(self, _event=None):
        if self._enabled and self._command is not None:
            self._command()

    def set_enabled(self, enabled: bool):
        """Toggles between the glossy active look and the flat disabled look."""
        if self._enabled != enabled:
            self._enabled = enabled
            self.configure(cursor="hand2" if enabled else "arrow")
            self._draw()

    def _get_face(self, w: int, h: int):
        if self._enabled:
            top, bottom = self._face_hover if self._hover else self._face
            edge = self._edge
            glossy = True
            key = (w, h, "hover" if self._hover else "normal")
        else:
            top, bottom = self._face_disabled
            edge = self._edge_disabled
            glossy = False
            key = (w, h, "disabled")
        face = self._face_cache.get(key)
        if face is None:
            radius = max(6, min(self._radius, w // 2, h // 2))
            face = tk.PhotoImage(
                master=self,
                data=_glass_face_data(w, h, top, bottom, edge, radius, glossy, shadow=True),
            )
            if len(self._face_cache) > 40:
                self._face_cache.clear()
            self._face_cache[key] = face
        return face

    def _draw(self):
        w = max(self._req_w, self.winfo_width())
        h = max(self._req_h, self.winfo_height())
        face = self._get_face(w, h)
        self.delete("all")
        self.create_image(0, 0, image=face, anchor="nw")

        if self._enabled:
            fg = self._text_color
            icon = self._icon
        else:
            fg = self._text_color_disabled
            icon = self._icon_disabled

        content_w = self._font_obj.measure(self._text)
        if icon is not None:
            content_w += icon.width() + self._icon_gap

        x = max(6, (w - content_w) / 2)
        cy = h / 2
        if icon is not None:
            self.create_image(x, cy, image=icon, anchor="w")
            x += icon.width() + self._icon_gap
        self.create_text(
            x,
            cy,
            text=self._text,
            anchor="w",
            fill=fg,
            font=self._font,
        )


class BulkRandomFileGeneratorApp:
    """
    Ultra-fast, fully responsive, luxurious obsidian-neon Tkinter GUI for generating
    millions of files or multi-gigabyte datasets with customizable formats & entropy.
    """

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Bulk File Forge — file generator")
        self.root.geometry("1280x900")
        self.root.minsize(420, 560)

        # Runtime & Concurrency State
        self.is_running = False
        self.stop_event = threading.Event()
        self.worker_thread = None
        self._layout_mode = ""

        # Precompute C-speed 256-byte translation table for instant ASCII generation
        ascii_chars = (string.ascii_letters + string.digits + " \n").encode("ascii")
        self._ascii_trans_table = bytes(
            ascii_chars[i % len(ascii_chars)] for i in range(256)
        )

        # Luxurious Obsidian & Cyberpunk Neon Palette
        self.colors = {
            "bg": "#cfe6f7",             # Aero sky desktop
            "card": "#f4fafe",           # Frosted white glass
            "card_alt": "#e2f0fb",       # Deeper glass tile
            "border": "#a9cce6",         # Glass edge
            "input_bg": "#ffffff",       # White recessed field
            "fg": "#163a5f",             # Deep sea ink
            "fg_muted": "#4d7396",       # Faded denim
            "cyan": "#1e8fd5",           # Aero blue
            "cyan_hover": "#3aa6e8",
            "indigo": "#5b74c9",         # Periwinkle glass
            "indigo_hover": "#7a90db",
            "emerald": "#3aa757",        # Aero green
            "emerald_hover": "#4dbd6e",
            "emerald_glow": "#7fd99a",
            "purple": "#8a6fd1",         # Soft violet
            "amber": "#e8a13a",
            "danger": "#d84a3a",         # Glossy alarm red
            "danger_hover": "#e85f4f",
            "spark_fill": "#cfe7f8",     # Translucent blue chart fill
        }

        # Interface iconography: PNG assets with a procedural fallback
        self._assets_dir = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "assets"
        )

        self._img_refs = []
        self._section_icons = {}
        for key, accent, glyph, asset in (
            ("dest", self.colors["cyan"], _glyph_folder, "section_folder.png"),
            ("types", self.colors["indigo"], _glyph_file, "section_file.png"),
            ("rand", self.colors["purple"], _glyph_bolt, "section_bolt.png"),
            ("exec", self.colors["emerald"], _glyph_chart, "section_chart.png"),
        ):
            img = self._load_icon(asset)
            if img is None:
                img = tk.PhotoImage(data=_render_icon_data(accent, glyph))
                self._img_refs.append(img)
            self._section_icons[key] = img

        self._app_icon = self._load_icon("app_icon.png")
        if self._app_icon is None:
            self._app_icon = tk.PhotoImage(
                data=_render_icon_data(self.colors["cyan"], _glyph_bolt, size=64)
            )
        self._img_refs.append(self._app_icon)
        self.root.iconphoto(True, self._app_icon)

        # Aero glass caption on Windows 10/11 (ignored elsewhere)
        if sys.platform == "win32":
            try:
                import ctypes

                hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
                for attr, rgb in ((35, 0x00F9ECD8), (34, 0x00D8B892)):
                    value = ctypes.c_uint(rgb)
                    ctypes.windll.dwmapi.DwmSetWindowAttribute(
                        hwnd, attr, ctypes.byref(value), ctypes.sizeof(value)
                    )
            except Exception:
                pass

        self._setup_styles()
        self._init_variables()
        self._build_ui()
        self._update_estimated_size()

    def _load_icon(self, name: str):
        """Loads a PNG icon from the assets folder; returns None when unavailable."""
        path = os.path.join(self._assets_dir, name)
        try:
            img = tk.PhotoImage(file=path)
        except tk.TclError:
            return None
        self._img_refs.append(img)
        return img

    def _setup_styles(self):
        """Configures modern dark ttk widget styling."""
        self.root.configure(bg=self.colors["bg"])
        self.root.option_add("*TCombobox*Listbox.font", ("Segoe UI", 11))
        style = ttk.Style(self.root)
        style.theme_use("clam")

        style.configure("TFrame", background=self.colors["bg"])
        style.configure("Card.TFrame", background=self.colors["card"])
        style.configure(
            "Vertical.TScrollbar",
            background=self.colors["card_alt"],
            troughcolor=self.colors["bg"],
            bordercolor=self.colors["border"],
            arrowcolor=self.colors["fg_muted"],
            lightcolor=self.colors["card"],
            darkcolor=self.colors["border"],
        )

        style.configure(
            "TLabel",
            background=self.colors["card"],
            foreground=self.colors["fg"],
            font=("Segoe UI", 12),
        )
        style.configure(
            "Muted.TLabel",
            background=self.colors["card"],
            foreground=self.colors["fg_muted"],
            font=("Segoe UI", 11),
        )
        style.configure(
            "TCheckbutton",
            background=self.colors["card"],
            foreground=self.colors["fg"],
            font=("Segoe UI", 11),
            focuscolor=self.colors["card"],
        )
        style.map(
            "TCheckbutton",
            background=[("active", self.colors["card"])],
            foreground=[("active", self.colors["cyan"])],
        )
        style.configure(
            "TRadiobutton",
            background=self.colors["card"],
            foreground=self.colors["fg"],
            font=("Segoe UI", 11, "bold"),
            focuscolor=self.colors["card"],
        )
        style.map(
            "TRadiobutton",
            background=[("active", self.colors["card"])],
            foreground=[("active", self.colors["cyan"])],
        )
        style.configure(
            "TCombobox",
            fieldbackground=self.colors["input_bg"],
            background=self.colors["border"],
            foreground=self.colors["fg"],
            arrowcolor=self.colors["cyan"],
            bordercolor=self.colors["border"],
            lightcolor=self.colors["border"],
            darkcolor=self.colors["border"],
            padding=5,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", self.colors["input_bg"])],
            selectbackground=[("readonly", self.colors["indigo"])],
            selectforeground=[("readonly", self.colors["fg"])],
        )

    def _init_variables(self):
        """Initializes Tkinter state variables."""
        default_dir = os.path.join(os.path.expanduser("~"), "BulkRandomFiles")
        self.output_dir_var = tk.StringVar(value=default_dir)

        self.file_count_var = tk.StringVar(value="1000")
        self.size_mode_var = tk.StringVar(value="fixed")
        self.fixed_size_var = tk.StringVar(value="512")
        self.min_size_var = tk.StringVar(value="10")
        self.max_size_var = tk.StringVar(value="1024")
        self.size_unit_var = tk.StringVar(value="KB")
        self.estimated_total_var = tk.StringVar(value="~500.00 MB")

        self.preset_extensions = {
            ".bin": tk.BooleanVar(value=True),
            ".txt": tk.BooleanVar(value=True),
            ".json": tk.BooleanVar(value=False),
            ".csv": tk.BooleanVar(value=False),
            ".log": tk.BooleanVar(value=False),
            ".dat": tk.BooleanVar(value=False),
            ".xml": tk.BooleanVar(value=False),
        }
        self.custom_ext_var = tk.StringVar(value="")

        self.naming_pattern_var = tk.StringVar(value="Prefix + index (file_0001)")
        self.file_prefix_var = tk.StringVar(value="rand_file")
        self.subfolder_split_var = tk.BooleanVar(value=True)
        self.files_per_folder_var = tk.StringVar(value="1000")
        default_threads = str(min(32, (os.cpu_count() or 4) * 2))
        self.thread_count_var = tk.StringVar(value=default_threads)

        self.random_mode_var = tk.StringVar(
            value="Random bytes (secure, realistic data)"
        )

        # Live Telemetry Variables
        self.status_text_var = tk.StringVar(value="Engine idle — ready to generate.")
        self.stat_files_var = tk.StringVar(value="0 / 0")
        self.stat_data_var = tk.StringVar(value="0.00 MB")
        self.stat_speed_var = tk.StringVar(value="0.0 MB/s")
        self.stat_time_var = tk.StringVar(value="0.0s")

        for var in (
            self.file_count_var,
            self.size_mode_var,
            self.fixed_size_var,
            self.min_size_var,
            self.max_size_var,
            self.size_unit_var,
        ):
            var.trace_add("write", lambda *_: self._update_estimated_size())

    def _create_entry(self, parent, textvariable, width=14) -> tk.Entry:
        """Creates a recessed white entry with a blue Aero focus glow."""
        entry = tk.Entry(
            parent,
            textvariable=textvariable,
            width=width,
            bg=self.colors["input_bg"],
            fg=self.colors["fg"],
            insertbackground=self.colors["cyan"],
            relief="flat",
            highlightthickness=1,
            highlightbackground=self.colors["border"],
            highlightcolor=self.colors["cyan"],
            font=("Segoe UI", 12),
        )
        entry.bind("<FocusIn>", lambda e: entry.configure(highlightthickness=2))
        entry.bind("<FocusOut>", lambda e: entry.configure(highlightthickness=1))
        return entry

    def _create_section_header(self, parent, title: str, accent: str, icon=None):
        """Builds a clean section header with icon, title, and a small accent stripe."""
        bar = tk.Frame(parent, bg=self.colors["card"])
        bar.pack(fill="x", pady=(0, 12))

        if icon is not None:
            tk.Label(bar, image=icon, bg=self.colors["card"]).pack(
                side="left", padx=(0, 10)
            )

        tk.Label(
            bar,
            text=title,
            bg=self.colors["card"],
            fg=self.colors["fg"],
            font=("Segoe UI", 15, "bold"),
        ).pack(side="left")

        tk.Frame(bar, bg=accent, width=46, height=3).pack(
            side="left", padx=(12, 0), pady=(7, 0)
        )

    def _apply_preset(self, count: str, size: str, unit: str):
        """Applies one-click workload presets."""
        self.size_mode_var.set("fixed")
        self._toggle_size_inputs()
        self.file_count_var.set(count)
        self.fixed_size_var.set(size)
        self.size_unit_var.set(unit)

    def _build_ui(self):
        """Builds the scrollable, responsive, luxurious obsidian interface."""
        wrapper = tk.Frame(self.root, bg=self.colors["bg"])
        wrapper.pack(fill="both", expand=True)

        self.canvas = tk.Canvas(
            wrapper, bg=self.colors["bg"], highlightthickness=0, bd=0
        )
        self.scrollbar = ttk.Scrollbar(
            wrapper, orient="vertical", command=self.canvas.yview
        )
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)

        self.main_container = tk.Frame(self.canvas, bg=self.colors["bg"], padx=20, pady=18)
        self.canvas_window = self.canvas.create_window(
            (0, 0), window=self.main_container, anchor="nw"
        )

        # Mousewheel scrolling
        def _on_mousewheel(event):
            bbox = self.canvas.bbox("all")
            if bbox and bbox[3] > self.canvas.winfo_height():
                delta = -1 * (event.delta // 120) if event.delta else 0
                self.canvas.yview_scroll(delta, "units")

        self.canvas.bind_all("<MouseWheel>", _on_mousewheel)
        self.canvas.bind_all(
            "<Button-4>",
            lambda e: self.canvas.yview_scroll(-1, "units")
            if self.canvas.bbox("all")[3] > self.canvas.winfo_height()
            else None,
        )
        self.canvas.bind_all(
            "<Button-5>",
            lambda e: self.canvas.yview_scroll(1, "units")
            if self.canvas.bbox("all")[3] > self.canvas.winfo_height()
            else None,
        )

        # =====================================================================
        # HERO GLASS BAND (Windows 7 Explorer style)
        # =====================================================================
        self._band_h = 138
        self.hero = tk.Canvas(
            self.main_container,
            bg=self.colors["bg"],
            highlightthickness=0,
            bd=0,
            height=self._band_h,
        )
        self.hero.pack(fill="x", pady=(0, 16))

        self._hero_bolt = self._load_icon("hero_bolt.png")
        if self._hero_bolt is None:
            self._hero_bolt = tk.PhotoImage(
                data=_render_icon_data(self.colors["cyan"], _glyph_bolt, size=32)
            )
            self._img_refs.append(self._hero_bolt)

        preset_specs = [
            (
                "10 000 \u00d7 512 KB", "10000", "512", "KB",
                self.colors["cyan"], "preset_bolt.png",
            ),
            (
                "100 \u00d7 100 MB", "100", "100", "MB",
                self.colors["indigo"], "preset_box.png",
            ),
            (
                "1 \u00d7 10 GB stress", "1", "10", "GB",
                self.colors["purple"], "preset_flame.png",
            ),
        ]
        self._preset_btns = []
        for label, cnt, sz, un, accent_c, icon_name in preset_specs:
            self._preset_btns.append(
                ForgeButton(
                    self.hero,
                    label,
                    command=lambda c=cnt, s=sz, u=un: self._apply_preset(c, s, u),
                    icon=self._load_icon(icon_name),
                    bg_outer="#bdd9f1",
                    face=("#fdfeff", "#d5e9f9"),
                    face_hover=("#ffffff", "#c3e0f7"),
                    text_color=accent_c,
                    edge=self.colors["border"],
                    font=("Segoe UI", 10, "bold"),
                    radius=9,
                    pad_x=12,
                    pad_y=7,
                )
            )

        self.hero.bind("<Configure>", lambda e: self._redraw_hero())
        self._redraw_hero()

        # =====================================================================
        # RESPONSIVE CARDS CONTAINER
        # =====================================================================
        self.cards_grid = tk.Frame(self.main_container, bg=self.colors["bg"])
        self.cards_grid.pack(fill="both", expand=True)

        # ---------------------------------------------------------------------
        # CARD 1: DESTINATION & SCALE
        # ---------------------------------------------------------------------
        self.card_dest = RoundedCard(
            self.cards_grid,
            self.colors["bg"],
            self.colors["card"],
            self.colors["border"],
            self.colors["cyan"],
        )
        c1 = self.card_dest.inner
        self._create_section_header(
            c1,
            "Where & how much",
            self.colors["cyan"],
            icon=self._section_icons["dest"],
        )

        dir_row = tk.Frame(c1, bg=self.colors["card"])
        dir_row.pack(fill="x", pady=(0, 12))
        dir_row.columnconfigure(1, weight=1)

        ttk.Label(dir_row, text="Save location:").grid(
            row=0, column=0, sticky="w", padx=(0, 8)
        )
        dir_entry = self._create_entry(dir_row, self.output_dir_var)
        dir_entry.grid(row=0, column=1, sticky="ew", ipady=5, padx=(0, 8))

        browse_btn = ForgeButton(
            dir_row,
            "Browse",
            command=self._browse_folder,
            icon=self._load_icon("btn_browse.png"),
            bg_outer=self.colors["card"],
            face=("#fdfeff", "#d5e9f9"),
            face_hover=("#ffffff", "#c3e0f7"),
            text_color=self.colors["cyan"],
            edge=self.colors["border"],
            font=("Segoe UI", 11, "bold"),
            radius=8,
            pad_x=12,
            pad_y=7,
        )
        browse_btn.grid(row=0, column=2, sticky="e")

        self.count_mode_frame = tk.Frame(c1, bg=self.colors["card"])
        self.count_mode_frame.pack(fill="x", pady=(0, 12))

        self.count_sub = tk.Frame(self.count_mode_frame, bg=self.colors["card"])
        ttk.Label(self.count_sub, text="How many files:").pack(side="left", padx=(0, 8))
        self._create_entry(self.count_sub, self.file_count_var, width=11).pack(
            side="left", ipady=4
        )

        self.mode_sub = tk.Frame(self.count_mode_frame, bg=self.colors["card"])
        ttk.Radiobutton(
            self.mode_sub,
            text="Fixed Size",
            variable=self.size_mode_var,
            value="fixed",
            command=self._toggle_size_inputs,
        ).pack(side="left", padx=(0, 12))
        ttk.Radiobutton(
            self.mode_sub,
            text="Random Range",
            variable=self.size_mode_var,
            value="range",
            command=self._toggle_size_inputs,
        ).pack(side="left")

        self.size_est_frame = tk.Frame(c1, bg=self.colors["card"])
        self.size_est_frame.pack(fill="x")

        self.size_controls_sub = tk.Frame(self.size_est_frame, bg=self.colors["card"])
        self.size_inputs_frame = tk.Frame(self.size_controls_sub, bg=self.colors["card"])
        self.size_inputs_frame.pack(side="left")

        self.unit_combo = ttk.Combobox(
            self.size_controls_sub,
            textvariable=self.size_unit_var,
            values=["Bytes", "KB", "MB", "GB"],
            state="readonly",
            width=7,
            font=("Segoe UI", 11, "bold"),
        )
        self.unit_combo.pack(side="left", padx=(8, 0), ipady=2)

        self.est_pill = tk.Frame(
            self.size_est_frame,
            bg=self.colors["card_alt"],
            highlightbackground=self.colors["emerald"],
            highlightthickness=1,
            padx=14,
            pady=7,
        )
        tk.Label(
            self.est_pill,
            text="Total size: ",
            bg=self.colors["card_alt"],
            fg=self.colors["fg_muted"],
            font=("Segoe UI", 10, "bold"),
        ).pack(side="left")
        tk.Label(
            self.est_pill,
            textvariable=self.estimated_total_var,
            bg=self.colors["card_alt"],
            fg=self.colors["emerald"],
            font=("Segoe UI", 11, "bold"),
        ).pack(side="left")

        self._toggle_size_inputs()

        # ---------------------------------------------------------------------
        # CARD 2: FILE TYPES & EXTENSIONS
        # ---------------------------------------------------------------------
        self.card_types = RoundedCard(
            self.cards_grid,
            self.colors["bg"],
            self.colors["card"],
            self.colors["border"],
            self.colors["indigo"],
        )
        c2 = self.card_types.inner
        self._create_section_header(
            c2,
            "File types",
            self.colors["indigo"],
            icon=self._section_icons["types"],
        )

        self.ext_pills_frame = tk.Frame(c2, bg=self.colors["card"])
        self.ext_pills_frame.pack(fill="x", pady=(0, 12))
        self._ext_buttons = {}

        for ext in self.preset_extensions:
            btn = tk.Button(
                self.ext_pills_frame,
                text=ext,
                relief="flat",
                padx=14,
                pady=8,
                cursor="hand2",
                font=("Segoe UI", 11, "bold"),
                command=lambda e=ext: self._toggle_ext_pill(e),
            )
            self._ext_buttons[ext] = btn
            self._sync_ext_pill_style(ext)

        custom_row = tk.Frame(c2, bg=self.colors["card"])
        custom_row.pack(fill="x")
        custom_row.columnconfigure(1, weight=1)

        ttk.Label(custom_row, text="Extra types:").grid(
            row=0, column=0, sticky="w", padx=(0, 8)
        )
        self._create_entry(custom_row, self.custom_ext_var).grid(
            row=0, column=1, sticky="ew", ipady=4
        )
        ttk.Label(
            custom_row,
            text="e.g. .iso, .tmp, .bak",
            style="Muted.TLabel",
        ).grid(row=0, column=2, sticky="e", padx=(8, 0))

        # ---------------------------------------------------------------------
        # CARD 3: RANDOMNESS & CONCURRENCY
        # ---------------------------------------------------------------------
        self.card_rand = RoundedCard(
            self.cards_grid,
            self.colors["bg"],
            self.colors["card"],
            self.colors["border"],
            self.colors["purple"],
        )
        c3 = self.card_rand.inner
        self._create_section_header(
            c3,
            "File contents & names",
            self.colors["purple"],
            icon=self._section_icons["rand"],
        )

        rand_row = tk.Frame(c3, bg=self.colors["card"])
        rand_row.pack(fill="x", pady=(0, 12))
        rand_row.columnconfigure(1, weight=1)

        ttk.Label(rand_row, text="Contents:").grid(
            row=0, column=0, sticky="w", padx=(0, 8)
        )
        random_modes = [
            "Random bytes (secure, realistic data)",
            "Random bytes (fast)",
            "Readable text (letters and digits)",
            "Fake structured data (JSON / CSV / XML)",
            "Zero-filled (fastest disk stress)",
            "Repeating pattern (max SSD speed)",
        ]
        ttk.Combobox(
            rand_row,
            textvariable=self.random_mode_var,
            values=random_modes,
            state="readonly",
            font=("Segoe UI", 11),
        ).grid(row=0, column=1, sticky="ew", ipady=3)

        self.naming_frame = tk.Frame(c3, bg=self.colors["card"])
        self.naming_frame.pack(fill="x", pady=(0, 12))

        self.pattern_sub = tk.Frame(self.naming_frame, bg=self.colors["card"])
        self.pattern_sub.columnconfigure(1, weight=1)
        ttk.Label(self.pattern_sub, text="Naming:").grid(
            row=0, column=0, sticky="w", padx=(0, 8)
        )
        ttk.Combobox(
            self.pattern_sub,
            textvariable=self.naming_pattern_var,
            values=[
                "Prefix + index (file_0001)",
                "Unique ID (UUIDv4)",
                "Random name",
                "Date + index",
            ],
            state="readonly",
            font=("Segoe UI", 11),
        ).grid(row=0, column=1, sticky="ew", ipady=3)

        self.prefix_sub = tk.Frame(self.naming_frame, bg=self.colors["card"])
        self.prefix_sub.columnconfigure(1, weight=1)
        ttk.Label(self.prefix_sub, text="Prefix:").grid(
            row=0, column=0, sticky="w", padx=(0, 6)
        )
        self._create_entry(self.prefix_sub, self.file_prefix_var, width=11).grid(
            row=0, column=1, sticky="ew", ipady=4
        )

        self.tuning_frame = tk.Frame(c3, bg=self.colors["card"])
        self.tuning_frame.pack(fill="x")

        self.folder_sub = tk.Frame(self.tuning_frame, bg=self.colors["card"])
        ttk.Checkbutton(
            self.folder_sub,
            text="Split into subfolders",
            variable=self.subfolder_split_var,
        ).pack(side="left")
        ttk.Label(self.folder_sub, text="Max:").pack(side="left", padx=(8, 4))
        self._create_entry(
            self.folder_sub, self.files_per_folder_var, width=6
        ).pack(side="left", ipady=3)

        self.thread_sub = tk.Frame(self.tuning_frame, bg=self.colors["card"])
        ttk.Label(self.thread_sub, text="Parallel workers:").pack(
            side="left", padx=(0, 6)
        )
        self._create_entry(self.thread_sub, self.thread_count_var, width=5).pack(
            side="left", ipady=3
        )

        # ---------------------------------------------------------------------
        # CARD 4: EXECUTION & LIVE TELEMETRY
        # ---------------------------------------------------------------------
        self.card_exec = RoundedCard(
            self.cards_grid,
            self.colors["bg"],
            self.colors["card"],
            self.colors["border"],
            self.colors["emerald"],
        )
        c4 = self.card_exec.inner
        self._create_section_header(
            c4,
            "Start & progress",
            self.colors["emerald"],
            icon=self._section_icons["exec"],
        )

        self.kpi_grid = tk.Frame(c4, bg=self.colors["card"])
        self.kpi_grid.pack(fill="x", pady=(0, 12))

        self.kpi_tiles = []
        kpis = [
            ("Files created", self.stat_files_var, self.colors["fg"], "kpi_files.png"),
            ("Data written", self.stat_data_var, self.colors["cyan"], "kpi_data.png"),
            ("Speed", self.stat_speed_var, self.colors["emerald"], "kpi_speed.png"),
            ("Elapsed", self.stat_time_var, self.colors["purple"], "kpi_time.png"),
        ]
        for caption, var, val_color, icon_name in kpis:
            tile = tk.Frame(
                self.kpi_grid,
                bg=self.colors["card_alt"],
                highlightbackground=self.colors["border"],
                highlightthickness=1,
                padx=12,
                pady=10,
            )
            cap_row = tk.Frame(tile, bg=self.colors["card_alt"])
            cap_row.pack(anchor="w")
            cap_icon = self._load_icon(icon_name)
            if cap_icon is not None:
                tk.Label(cap_row, image=cap_icon, bg=self.colors["card_alt"]).pack(
                    side="left", padx=(0, 6)
                )
            tk.Label(
                cap_row,
                text=caption,
                bg=self.colors["card_alt"],
                fg=self.colors["fg_muted"],
                font=("Segoe UI", 9, "bold"),
            ).pack(side="left")
            tk.Label(
                tile,
                textvariable=var,
                bg=self.colors["card_alt"],
                fg=val_color,
                font=("Segoe UI", 17, "bold"),
            ).pack(anchor="w", pady=(2, 0))
            self.kpi_tiles.append(tile)

        self.sparkline = ThroughputSparkline(
            c4,
            bg_card=self.colors["input_bg"],
            line_color=self.colors["cyan"],
            fill_color=self.colors["spark_fill"],
            border_color=self.colors["border"],
        )
        self.sparkline.pack(fill="x", pady=(0, 12))

        self.progress_bar = NeonProgressBar(
            c4,
            bg_card=self.colors["card"],
            trough=self.colors["card_alt"],
            fill_primary=self.colors["emerald"],
            fill_glow=self.colors["emerald_glow"],
        )
        self.progress_bar.pack(fill="x", pady=(0, 8))

        self.status_lbl = tk.Label(
            c4,
            textvariable=self.status_text_var,
            bg=self.colors["card"],
            fg=self.colors["fg_muted"],
            font=("Segoe UI", 11, "bold"),
            anchor="w",
        )
        self.status_lbl.pack(fill="x", pady=(0, 14))

        self.btn_grid = tk.Frame(c4, bg=self.colors["card"])
        self.btn_grid.pack(fill="x")

        self.start_btn = ForgeButton(
            self.btn_grid,
            "Generate files",
            command=self._start_generation,
            icon=self._load_icon("btn_play.png"),
            icon_disabled=self._load_icon("btn_play_disabled.png"),
            bg_outer=self.colors["card"],
            face=("#8fe3a5", "#2f9e4d"),
            face_hover=("#9cecb1", "#3bb05c"),
            text_color="#ffffff",
            edge="#1d7a38",
            font=("Segoe UI", 12, "bold"),
            pad_x=18,
            pad_y=10,
        )

        self.stop_btn = ForgeButton(
            self.btn_grid,
            "Stop",
            command=self._stop_generation,
            icon=self._load_icon("btn_stop.png"),
            icon_disabled=self._load_icon("btn_stop_disabled.png"),
            bg_outer=self.colors["card"],
            face=("#f0938a", "#cf4030"),
            face_hover=("#f5a49b", "#e04c3a"),
            text_color="#ffffff",
            edge="#a52c1e",
            font=("Segoe UI", 12, "bold"),
            pad_x=16,
            pad_y=10,
        )
        self.stop_btn.set_enabled(False)

        self.open_dir_btn = ForgeButton(
            self.btn_grid,
            "Open Folder",
            command=self._open_output_folder,
            icon=self._load_icon("btn_folder.png"),
            bg_outer=self.colors["card"],
            face=("#fdfeff", "#d3e6f7"),
            face_hover=("#ffffff", "#c2ddf5"),
            text_color=self.colors["fg"],
            edge=self.colors["border"],
            font=("Segoe UI", 11, "bold"),
            pad_x=14,
            pad_y=8,
        )

        # Responsive Resize Hooks
        self.canvas.bind("<Configure>", self._on_viewport_resize)
        self.main_container.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )

    def _toggle_ext_pill(self, ext: str):
        """Toggles extension pill state and updates neon styling."""
        var = self.preset_extensions[ext]
        var.set(not var.get())
        self._sync_ext_pill_style(ext)

    def _sync_ext_pill_style(self, ext: str):
        """Applies glowing neon pill styling when active."""
        active = self.preset_extensions[ext].get()
        btn = self._ext_buttons[ext]
        if active:
            btn.config(
                bg=self.colors["indigo"],
                fg="#ffffff",
                highlightthickness=1,
                highlightbackground=self.colors["cyan"],
                activebackground=self.colors["indigo_hover"],
                activeforeground="#ffffff",
            )
        else:
            btn.config(
                bg=self.colors["input_bg"],
                fg=self.colors["fg_muted"],
                highlightthickness=1,
                highlightbackground=self.colors["border"],
                activebackground=self.colors["card_alt"],
                activeforeground=self.colors["fg"],
            )

    def _reflow_extension_pills(self, avail_width: int):
        """Dynamically wraps extension pills into rows based on available card width."""
        for btn in self._ext_buttons.values():
            btn.grid_forget()

        cols = max(3, min(7, (avail_width - 40) // 96))
        for i in range(cols):
            self.ext_pills_frame.columnconfigure(i, weight=1)

        for idx, ext in enumerate(self.preset_extensions):
            r, c = divmod(idx, cols)
            self._ext_buttons[ext].grid(
                row=r, column=c, sticky="ew", padx=3, pady=3
            )

    def _redraw_hero(self):
        """Paints the glass band, hero text, and preset buttons."""
        c = self.hero
        w = c.winfo_width()
        if w < 40:
            return
        band_h = self._band_h
        body_h = band_h - 4
        c.delete("all")
        for y, col in enumerate(_band_row_colors(body_h)):
            c.create_rectangle(0, y, w, y + 1, fill=col, outline="")
        bgc = self.colors["bg"]
        for i, t in enumerate((0.18, 0.08, 0.03)):
            c.create_rectangle(
                0, body_h + i, w, body_h + i + 1,
                fill=_mix_hex(bgc, "#33608c", t), outline=""
            )
        c.create_rectangle(0, 0, w - 1, body_h - 1, outline="#8fb4d6", width=1)
        c.create_line(1, 1, w - 2, 1, fill="#ffffff")

        tx = 68 if self._hero_bolt is not None else 24
        if self._hero_bolt is not None:
            c.create_image(26, 34, image=self._hero_bolt, anchor="w")
        c.create_text(
            tx, 36,
            text="Bulk File Forge",
            anchor="w",
            fill=self.colors["fg"],
            font=("Segoe UI", 26, "bold"),
        )
        self._subtitle_id = c.create_text(
            tx, 76,
            text="Generate thousands of test files in seconds \u2014 pick a folder, set a size, press Start.",
            anchor="w",
            fill=self.colors["fg_muted"],
            font=("Segoe UI", 11),
            width=max(260, w - 60),
        )
        c.create_text(
            tx, 112,
            text="Quick presets:",
            anchor="w",
            fill=self.colors["fg_muted"],
            font=("Segoe UI", 10, "bold"),
        )
        label_w = tkfont.Font(font=("Segoe UI", 10, "bold")).measure("Quick presets:")
        x = tx + label_w + 14
        for btn in self._preset_btns:
            c.create_window((x, 112), window=btn, anchor="w")
            x += btn._req_w + 8

    def _on_viewport_resize(self, event):
        """
        True multi-breakpoint responsive layout engine:
        - 'wide'   (>= 1060px): 2-column dashboard, horizontal hero, 4-col KPIs
        - 'medium' (620..1059px): 1-column cards, horizontal inner rows, 4-col KPIs
        - 'compact' (< 620px): stacked hero, stacked form rows, 2x2 KPI grid, stacked buttons
        """
        w = event.width
        self.canvas.itemconfig(self.canvas_window, width=w)

        if w >= 1060:
            mode = "wide"
            card_w = (w - 58) // 2
        elif w >= 620:
            mode = "medium"
            card_w = w - 40
        else:
            mode = "compact"
            card_w = w - 40

        self._reflow_extension_pills(card_w)
        self.hero.itemconfigure(self._subtitle_id, width=max(260, w - 60))
        if mode == self._layout_mode:
            return
        self._layout_mode = mode

        # 2. Main Cards Grid Reflow
        for card in (self.card_dest, self.card_types, self.card_rand, self.card_exec):
            card.grid_forget()

        if mode == "wide":
            self.cards_grid.columnconfigure(0, weight=1, uniform="dash")
            self.cards_grid.columnconfigure(1, weight=1, uniform="dash")
            self.card_dest.grid(row=0, column=0, sticky="nsew", padx=(0, 10), pady=(0, 16))
            self.card_types.grid(row=0, column=1, sticky="nsew", padx=(10, 0), pady=(0, 16))
            self.card_rand.grid(row=1, column=0, sticky="nsew", padx=(0, 10), pady=(0, 16))
            self.card_exec.grid(row=1, column=1, sticky="nsew", padx=(10, 0), pady=(0, 16))
        else:
            self.cards_grid.columnconfigure(0, weight=1, uniform="dash")
            self.cards_grid.columnconfigure(1, weight=0, uniform="")
            self.card_dest.grid(row=0, column=0, sticky="ew", pady=(0, 14))
            self.card_types.grid(row=1, column=0, sticky="ew", pady=(0, 14))
            self.card_rand.grid(row=2, column=0, sticky="ew", pady=(0, 14))
            self.card_exec.grid(row=3, column=0, sticky="ew", pady=(0, 14))

        # 3. Inner Form Rows Reflow
        self.count_sub.pack_forget()
        self.mode_sub.pack_forget()
        self.size_controls_sub.pack_forget()
        self.est_pill.pack_forget()
        self.pattern_sub.pack_forget()
        self.prefix_sub.pack_forget()
        self.folder_sub.pack_forget()
        self.thread_sub.pack_forget()

        if mode == "compact":
            self.count_sub.pack(fill="x", pady=(0, 8))
            self.mode_sub.pack(fill="x")
            self.size_controls_sub.pack(fill="x", pady=(0, 8))
            self.est_pill.pack(anchor="w")

            self.pattern_sub.pack(fill="x", pady=(0, 8))
            self.prefix_sub.pack(fill="x")
            self.folder_sub.pack(fill="x", pady=(0, 8))
            self.thread_sub.pack(fill="x")
        else:
            self.count_sub.pack(side="left")
            self.mode_sub.pack(side="left", padx=(16, 0))
            self.size_controls_sub.pack(side="left")
            self.est_pill.pack(side="right")

            self.pattern_sub.pack(side="left", fill="x", expand=True, padx=(0, 10))
            self.prefix_sub.pack(side="right")
            self.folder_sub.pack(side="left")
            self.thread_sub.pack(side="right")

        # 4. KPI Telemetry Tiles Reflow
        for t in self.kpi_tiles:
            t.grid_forget()
        for c in range(4):
            self.kpi_grid.columnconfigure(c, weight=0, uniform="")

        if mode == "compact":
            self.kpi_grid.columnconfigure(0, weight=1, uniform="kpi")
            self.kpi_grid.columnconfigure(1, weight=1, uniform="kpi")
            for idx, tile in enumerate(self.kpi_tiles):
                r, c = divmod(idx, 2)
                tile.grid(
                    row=r,
                    column=c,
                    sticky="ew",
                    padx=(0 if c == 0 else 5, 0 if c == 1 else 5),
                    pady=(0, 6 if r == 0 else 0),
                )
        else:
            for c in range(4):
                self.kpi_grid.columnconfigure(c, weight=1, uniform="kpi")
            for idx, tile in enumerate(self.kpi_tiles):
                tile.grid(
                    row=0,
                    column=idx,
                    sticky="ew",
                    padx=(0 if idx == 0 else 5, 0 if idx == 3 else 5),
                )

        # 5. Action Buttons Reflow
        for b in (self.start_btn, self.stop_btn, self.open_dir_btn):
            b.grid_forget()
        for c in range(3):
            self.btn_grid.columnconfigure(c, weight=0)

        if mode == "compact":
            self.btn_grid.columnconfigure(0, weight=2)
            self.btn_grid.columnconfigure(1, weight=1)
            self.start_btn.grid(row=0, column=0, sticky="ew", padx=(0, 6), pady=(0, 6))
            self.stop_btn.grid(row=0, column=1, sticky="ew", pady=(0, 6))
            self.open_dir_btn.grid(row=1, column=0, columnspan=2, sticky="ew")
        else:
            self.btn_grid.columnconfigure(0, weight=2)
            self.btn_grid.columnconfigure(1, weight=1)
            self.btn_grid.columnconfigure(2, weight=1)
            self.start_btn.grid(row=0, column=0, sticky="ew", padx=(0, 8))
            self.stop_btn.grid(row=0, column=1, sticky="ew", padx=(0, 8))
            self.open_dir_btn.grid(row=0, column=2, sticky="ew")

    def _toggle_size_inputs(self):
        """Switches UI inputs dynamically between Fixed Size and Random Size Range."""
        for widget in self.size_inputs_frame.winfo_children():
            widget.destroy()

        if self.size_mode_var.get() == "fixed":
            ttk.Label(self.size_inputs_frame, text="Size of each file:").pack(
                side="left", padx=(0, 8)
            )
            self._create_entry(
                self.size_inputs_frame, self.fixed_size_var, width=10
            ).pack(side="left", ipady=4)
        else:
            ttk.Label(self.size_inputs_frame, text="Min:").pack(
                side="left", padx=(0, 5)
            )
            self._create_entry(
                self.size_inputs_frame, self.min_size_var, width=8
            ).pack(side="left", ipady=4, padx=(0, 8))

            ttk.Label(self.size_inputs_frame, text="Max:").pack(
                side="left", padx=(0, 5)
            )
            self._create_entry(
                self.size_inputs_frame, self.max_size_var, width=8
            ).pack(side="left", ipady=4)

        self._update_estimated_size()

    def _get_unit_multiplier(self) -> int:
        return {
            "Bytes": 1,
            "KB": 1024,
            "MB": 1024 ** 2,
            "GB": 1024 ** 3,
        }.get(self.size_unit_var.get(), 1)

    @staticmethod
    def _format_bytes(num_bytes: float) -> str:
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if abs(num_bytes) < 1024.0:
                return f"{num_bytes:.2f} {unit}"
            num_bytes /= 1024.0
        return f"{num_bytes:.2f} PB"

    def _update_estimated_size(self):
        try:
            count = int(self.file_count_var.get())
            if count <= 0:
                raise ValueError
            mult = self._get_unit_multiplier()

            if self.size_mode_var.get() == "fixed":
                avg_size = float(self.fixed_size_var.get()) * mult
            else:
                min_s = float(self.min_size_var.get()) * mult
                max_s = float(self.max_size_var.get()) * mult
                avg_size = (min_s + max_s) / 2.0

            if avg_size < 0:
                raise ValueError

            self.estimated_total_var.set(f"~{self._format_bytes(count * avg_size)}")
        except ValueError:
            self.estimated_total_var.set("Invalid")

    def _browse_folder(self):
        selected = filedialog.askdirectory(
            initialdir=self.output_dir_var.get() or os.path.expanduser("~")
        )
        if selected:
            self.output_dir_var.set(selected)

    def _open_output_folder(self):
        path = self.output_dir_var.get().strip()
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
            messagebox.showerror("Error", f"Could not open folder:\n{exc}")

    def _collect_extensions(self) -> list:
        exts = [ext for ext, var in self.preset_extensions.items() if var.get()]
        raw_custom = self.custom_ext_var.get().strip()
        if raw_custom:
            for item in raw_custom.split(","):
                cleaned = item.strip()
                if cleaned:
                    if not cleaned.startswith("."):
                        cleaned = "." + cleaned
                    if cleaned not in exts:
                        exts.append(cleaned)
        return exts

    def _validate_inputs(self) -> dict:
        out_dir = self.output_dir_var.get().strip()
        if not out_dir:
            raise ValueError("Please specify a valid output directory.")

        try:
            count = int(self.file_count_var.get())
            if count <= 0:
                raise ValueError
        except ValueError:
            raise ValueError("Number of files must be a positive integer.")

        try:
            if self.size_mode_var.get() == "fixed":
                val = float(self.fixed_size_var.get())
                if val < 0:
                    raise ValueError
                min_val = max_val = val
            else:
                min_val = float(self.min_size_var.get())
                max_val = float(self.max_size_var.get())
                if min_val < 0 or max_val < min_val:
                    raise ValueError
        except ValueError:
            raise ValueError("Please enter valid non-negative file sizes (Min <= Max).")

        extensions = self._collect_extensions()
        if not extensions:
            raise ValueError("Select at least one file extension or enter a custom one.")

        try:
            folder_limit = int(self.files_per_folder_var.get())
            if folder_limit <= 0:
                raise ValueError
        except ValueError:
            raise ValueError("Max files per folder must be a positive integer.")

        try:
            thread_count = int(self.thread_count_var.get())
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
            "random_mode": self.random_mode_var.get(),
            "naming_pattern": self.naming_pattern_var.get(),
            "prefix": self.file_prefix_var.get().strip() or "file",
            "use_subfolders": self.subfolder_split_var.get(),
            "folder_limit": folder_limit,
            "thread_count": thread_count,
        }

    def _start_generation(self):
        if self.is_running:
            return

        try:
            config = self._validate_inputs()
        except ValueError as err:
            messagebox.showwarning("Invalid Configuration", str(err))
            return

        avg_bytes = (config["min_bytes"] + config["max_bytes"]) / 2
        total_est = config["count"] * avg_bytes
        if total_est > 50 * (1024 ** 3):
            proceed = messagebox.askyesno(
                "Large Disk Usage Warning",
                f"You are about to generate approximately {self._format_bytes(total_est)} "
                f"across {config['count']:,} files.\n\nDo you want to proceed?",
            )
            if not proceed:
                return

        self.is_running = True
        self.stop_event.clear()
        self.start_btn.set_enabled(False)
        self.stop_btn.set_enabled(True)
        self.sparkline.reset()
        self.progress_bar.set_progress(0, config["count"])
        self.stat_files_var.set(f"0 / {config['count']:,}")
        self.stat_data_var.set("0.00 MB")
        self.stat_speed_var.set("0.0 MB/s")
        self.stat_time_var.set("0.0s")

        self.worker_thread = threading.Thread(
            target=self._generation_worker,
            args=(config,),
            daemon=True,
        )
        self.worker_thread.start()

    def _stop_generation(self):
        if self.is_running:
            self.stop_event.set()
            self.status_text_var.set("Stopping... finishing active writes...")
            self.stop_btn.set_enabled(False)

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
        pool_size = 16 * 1024 * 1024  # 16 MB shared high-entropy ring buffer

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
            services = ("auth-api", "worker-01", "db-shard", "cache-node", "gateway")

            for target_ext in (".json", ".csv", ".xml", ".default"):
                lines = []
                cur = 0
                while cur < pool_size:
                    if target_ext == ".json":
                        rec = (
                            f'{{"id":{random.randint(1, 9999999)},'
                            f'"service":"{random.choice(services)}",'
                            f'"latency_ms":{random.uniform(0.5, 450.0):.2f},'
                            f'"ok":{random.choice(["true", "false"])}}}\n'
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
                            f"2026-12-01T{random.randint(0,23):02d}:{random.randint(0,59):02d}:{random.randint(0,59):02d}Z "
                            f"[{random.choice(levels)}] [{random.choice(services)}] "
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
        chunk_size = 8 * 1024 * 1024  # 8 MB write chunks

        bytes_written = 0
        files_created = 0
        last_file_name = ""
        stats_lock = threading.Lock()
        first_error = None

        try:
            os.makedirs(out_dir, exist_ok=True)

            use_subfolders = (
                config["use_subfolders"] and total_files > config["folder_limit"]
            )
            if use_subfolders:
                num_batches = (total_files - 1) // config["folder_limit"] + 1
                for b_idx in range(1, num_batches + 1):
                    os.makedirs(
                        os.path.join(out_dir, f"batch_{b_idx:04d}"), exist_ok=True
                    )

            chunk_producer = self._build_chunk_producer(config["random_mode"])

            def create_single_file(idx: int):
                nonlocal bytes_written, files_created, last_file_name, first_error
                if self.stop_event.is_set() or first_error is not None:
                    return

                try:
                    if use_subfolders:
                        batch_idx = (idx - 1) // config["folder_limit"] + 1
                        target_dir = os.path.join(out_dir, f"batch_{batch_idx:04d}")
                    else:
                        target_dir = out_dir

                    ext = random.choice(config["extensions"])
                    filename = self._generate_filename(
                        idx, total_files, config["naming_pattern"], config["prefix"], ext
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

            with ThreadPoolExecutor(max_workers=config["thread_count"]) as executor:
                window_size = config["thread_count"] * 64
                next_idx = 1

                while next_idx <= total_files and not self.stop_event.is_set():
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
                        self._schedule_ui_update(
                            snap_files, total_files, snap_bytes, start_time, snap_name
                        )

            elapsed = max(0.001, time.perf_counter() - start_time)
            was_stopped = self.stop_event.is_set() and first_error is None
            self.root.after(
                0,
                self._on_generation_finished,
                files_created,
                total_files,
                bytes_written,
                elapsed,
                was_stopped,
                first_error,
            )

        except Exception as exc:
            elapsed = max(0.001, time.perf_counter() - start_time)
            self.root.after(
                0,
                self._on_generation_finished,
                files_created,
                total_files,
                bytes_written,
                elapsed,
                False,
                str(exc),
            )

    def _schedule_ui_update(
        self,
        files_done: int,
        total_files: int,
        bytes_written: int,
        start_time: float,
        current_name: str,
    ):
        elapsed = max(0.001, time.perf_counter() - start_time)
        mb_written = bytes_written / (1024 ** 2)
        speed_mbs = mb_written / elapsed

        def _update():
            self.progress_bar.set_progress(files_done, total_files)
            self.sparkline.push(speed_mbs)
            self.status_text_var.set(f"Writing: {current_name}")
            self.stat_files_var.set(f"{files_done:,} / {total_files:,}")
            self.stat_data_var.set(self._format_bytes(bytes_written))
            self.stat_speed_var.set(f"{speed_mbs:,.1f} MB/s")
            self.stat_time_var.set(f"{elapsed:.1f}s")

        self.root.after(0, _update)

    def _on_generation_finished(
        self,
        files_created: int,
        total_files: int,
        bytes_written: int,
        elapsed: float,
        was_stopped: bool,
        error_msg: str | None,
    ):
        self.is_running = False
        self.start_btn.set_enabled(True)
        self.stop_btn.set_enabled(False)
        self.progress_bar.set_progress(files_created, total_files)

        mb_written = bytes_written / (1024 ** 2)
        speed_mbs = mb_written / elapsed
        self.sparkline.push(speed_mbs)

        self.stat_files_var.set(f"{files_created:,} / {total_files:,}")
        self.stat_data_var.set(self._format_bytes(bytes_written))
        self.stat_speed_var.set(f"{speed_mbs:,.1f} MB/s")
        self.stat_time_var.set(f"{elapsed:.2f}s")

        if error_msg:
            self.status_text_var.set("Generation failed due to an error.")
            messagebox.showerror(
                "Generation Error", f"An error occurred:\n{error_msg}"
            )
        elif was_stopped:
            self.status_text_var.set(
                f"Stopped after {files_created:,} files ({elapsed:.2f}s)."
            )
        else:
            self.status_text_var.set(
                f"Done — {files_created:,} files created in {elapsed:.2f}s!"
            )


def main():
    root = tk.Tk()
    app = BulkRandomFileGeneratorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()