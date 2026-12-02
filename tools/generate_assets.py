"""Generates the Frutiger Aero style PNG icon assets used by the UI.

Run from the repository root:  python tools/generate_assets.py
Standard library only; every icon is drawn procedurally with supersampling,
glossy glass tiles, soft drop shadows, and light rims.
"""

import math
import os
import struct
import zlib

OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")

SUB = 5
SHADOW_COLOR = (16, 38, 60)
SHADOW_OFFSET = (0.045, 0.06)

BOLT_POINTS = (
    0.60, 0.03, 0.22, 0.55, 0.46, 0.55,
    0.34, 0.97, 0.78, 0.42, 0.52, 0.42, 0.72, 0.03,
)

PLAY_POINTS = (
    0.30, 0.14, 0.30, 0.86, 0.84, 0.50,
)

FLAME_POINTS = (
    0.50, 0.04, 0.66, 0.26, 0.78, 0.50, 0.74, 0.70,
    0.60, 0.86, 0.40, 0.86, 0.26, 0.70, 0.22, 0.50, 0.34, 0.26,
)

FLAME_HOLE = (
    0.50, 0.30, 0.62, 0.50, 0.58, 0.66,
    0.50, 0.76, 0.42, 0.66, 0.38, 0.50,
)


def _hex_to_rgb(color):
    return tuple(int(color[i : i + 2], 16) for i in (1, 3, 5))


def _mix_rgb(c1, c2, t):
    return tuple(int(round(a + (b - a) * t)) for a, b in zip(c1, c2))


def _clamp01(x):
    return max(0.0, min(1.0, x))


def _point_in_poly(px, py, pts):
    inside = False
    j = len(pts) - 2
    for i in range(0, len(pts), 2):
        xi, yi = pts[i], pts[i + 1]
        xj, yj = pts[j], pts[j + 1]
        if (yi > py) != (yj > py) and px < (xj - xi) * (py - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _sd_round_rect(x, y, cx, cy, hx, hy, r):
    qx = abs(x - cx) - hx + r
    qy = abs(y - cy) - hy + r
    ax, ay = max(qx, 0.0), max(qy, 0.0)
    return (ax * ax + ay * ay) ** 0.5 + min(max(qx, qy), 0.0) - r


def _sd_segment(px, py, ax, ay, bx, by, w):
    vx, vy = bx - ax, by - ay
    wx, wy = px - ax, py - ay
    t = max(0.0, min(1.0, (wx * vx + wy * vy) / (vx * vx + vy * vy)))
    dx, dy = wx - t * vx, wy - t * vy
    return (dx * dx + dy * dy) ** 0.5 - w


def _alpha(d, aa=0.04):
    return _clamp01(0.5 - d / aa)


def _rr(u, v, cx, cy, hx, hy, r, aa=0.035):
    return _alpha(_sd_round_rect(u, v, cx, cy, hx, hy, r), aa)


def _poly(u, v, pts):
    return 1.0 if _point_in_poly(u, v, pts) else 0.0


def _shape_bolt(u, v):
    return _poly(u, v, BOLT_POINTS)


def _shape_play(u, v):
    return _poly(u, v, PLAY_POINTS)


def _shape_stop(u, v):
    return _rr(u, v, 0.5, 0.5, 0.28, 0.28, 0.10)


def _shape_folder(u, v):
    tab = _rr(u, v, 0.28, 0.24, 0.18, 0.085, 0.05)
    body = _rr(u, v, 0.50, 0.58, 0.37, 0.24, 0.085)
    return max(tab, body)


def _shape_folder_open(u, v):
    folder = max(
        _rr(u, v, 0.26, 0.22, 0.15, 0.07, 0.045),
        _rr(u, v, 0.44, 0.52, 0.32, 0.22, 0.075),
    )
    ring = _alpha(abs(((u - 0.66) ** 2 + (v - 0.62) ** 2) ** 0.5 - 0.16) - 0.055, 0.04)
    handle = _alpha(_sd_segment(u, v, 0.77, 0.73, 0.88, 0.84, 0.06), 0.05)
    return max(folder, ring, handle)


def _shape_file(u, v):
    if _sd_round_rect(u, v, 0.5, 0.5, 0.28, 0.39, 0.09) >= 0.0:
        return 0.0
    if u > 0.58 and v < 0.30 and (u - 0.58) > (v - 0.11):
        return 0.0
    if 0.30 <= u <= 0.70 and (0.46 <= v <= 0.52 or 0.60 <= v <= 0.66):
        return 0.0
    if u >= 0.58 and 0.11 <= v <= 0.30 and abs((u - 0.58) - (v - 0.11)) < 0.022:
        return 0.0
    return 1.0


def _shape_chart(u, v):
    bars = (
        (0.22, 0.72, 0.075, 0.18),
        (0.50, 0.60, 0.075, 0.30),
        (0.78, 0.48, 0.075, 0.42),
    )
    return max(_rr(u, v, cx, cy, hx, hy, 0.05) for cx, cy, hx, hy in bars)


def _shape_box(u, v):
    cov = max(
        _rr(u, v, 0.5, 0.24, 0.40, 0.08, 0.045),
        _rr(u, v, 0.5, 0.62, 0.32, 0.28, 0.07),
    )
    if 0.465 <= u <= 0.535 and 0.16 <= v <= 0.90:
        return 0.0
    return cov


def _shape_database(u, v):
    body = 0.18 <= u <= 0.82 and 0.22 <= v <= 0.80
    top = ((u - 0.5) / 0.32) ** 2 + ((v - 0.22) / 0.115) ** 2 <= 1.0
    bottom = ((u - 0.5) / 0.32) ** 2 + ((v - 0.80) / 0.115) ** 2 <= 1.0
    if not (body or top or bottom):
        return 0.0
    if 0.40 <= v <= 0.455 or 0.585 <= v <= 0.64:
        return 0.0
    return 1.0


def _shape_gauge(u, v):
    d = ((u - 0.5) ** 2 + (v - 0.56) ** 2) ** 0.5
    ring = _alpha(abs(d - 0.33) - 0.075, 0.04) if v <= 0.74 else 0.0
    needle = _alpha(_sd_segment(u, v, 0.5, 0.56, 0.68, 0.40, 0.075), 0.08)
    dot = 1.0 if d <= 0.10 else 0.0
    ticks = 0.0
    return max(ring, needle, dot)


def _shape_clock(u, v):
    d = ((u - 0.5) ** 2 + (v - 0.5) ** 2) ** 0.5
    ring = _alpha(abs(d - 0.36) - 0.07, 0.04)
    hand_v = _alpha(_sd_segment(u, v, 0.5, 0.5, 0.5, 0.28, 0.06), 0.08)
    hand_h = _alpha(_sd_segment(u, v, 0.5, 0.5, 0.64, 0.57, 0.06), 0.08)
    dot = 1.0 if d <= 0.08 else 0.0
    return max(ring, hand_v, hand_h, dot)


def _shape_files(u, v):
    back = _rr(u, v, 0.60, 0.36, 0.24, 0.28, 0.06)
    front = _rr(u, v, 0.40, 0.64, 0.24, 0.28, 0.06)
    if 0.26 <= u <= 0.54 and (0.58 <= v <= 0.625 or 0.68 <= v <= 0.725):
        front = 0.0
    return max(back, front)


def _shape_flame(u, v):
    return _poly(u, v, FLAME_POINTS) * (1.0 - _poly(u, v, FLAME_HOLE))


def _tile_pixel(u, v, base):
    sd = _sd_round_rect(u, v, 0.5, 0.5, 0.46, 0.46, 0.18)
    a = _alpha(sd, 0.05)
    if a <= 0.0:
        return 0.0, (0, 0, 0)
    t = _clamp01((v - 0.05) / 0.90)
    top = _mix_rgb(base, (255, 255, 255), 0.55)
    bottom = _mix_rgb(base, (0, 0, 0), 0.28)
    rgb = _mix_rgb(top, bottom, t)
    gloss = ((u - 0.5) / 0.42) ** 2 + ((v - 0.27) / 0.21) ** 2
    if gloss <= 1.0:
        rgb = _mix_rgb(rgb, (255, 255, 255), 0.30 * (1.0 - gloss))
    rim = _alpha(abs(sd + 0.035), 0.025)
    if rim > 0.0:
        rgb = _mix_rgb(rgb, (255, 255, 255), 0.45 * rim)
    return a, rgb


SPECS = (
    ("app_icon.png", 64, "tile", "#2f9be0", _shape_bolt),
    ("hero_bolt.png", 32, "plain", "#1e8fd5", _shape_bolt),
    ("section_folder.png", 30, "tile", "#2f9be0", _shape_folder),
    ("section_file.png", 30, "tile", "#5b74c9", _shape_file),
    ("section_bolt.png", 30, "tile", "#8a6fd1", _shape_bolt),
    ("section_chart.png", 30, "tile", "#3aa757", _shape_chart),
    ("btn_play.png", 20, "plain", "#ffffff", _shape_play),
    ("btn_play_disabled.png", 20, "plain", "#93a7b8", _shape_play),
    ("btn_stop.png", 20, "plain", "#ffffff", _shape_stop),
    ("btn_stop_disabled.png", 20, "plain", "#93a7b8", _shape_stop),
    ("btn_folder.png", 20, "plain", "#ffffff", _shape_folder),
    ("btn_browse.png", 20, "plain", "#1e8fd5", _shape_folder_open),
    ("preset_bolt.png", 18, "plain", "#1e8fd5", _shape_bolt),
    ("preset_box.png", 18, "plain", "#5b74c9", _shape_box),
    ("preset_flame.png", 18, "plain", "#8a6fd1", _shape_flame),
    ("kpi_files.png", 18, "plain", "#6f89a3", _shape_files),
    ("kpi_data.png", 18, "plain", "#1e8fd5", _shape_database),
    ("kpi_speed.png", 18, "plain", "#3aa757", _shape_gauge),
    ("kpi_time.png", 18, "plain", "#8a6fd1", _shape_clock),
)


def _render(size, mode, color_hex, shape):
    color = _hex_to_rgb(color_hex)
    rows = bytearray()
    for y in range(size):
        rows.append(0)
        for x in range(size):
            r_acc = g_acc = b_acc = a_acc = 0.0
            for sy in range(SUB):
                for sx in range(SUB):
                    u = (x + (sx + 0.5) / SUB) / size
                    v = (y + (sy + 0.5) / SUB) / size
                    if mode == "tile":
                        ta, trgb = _tile_pixel(u, v, color)
                        shadow = _clamp01(shape(u - SHADOW_OFFSET[0], v - SHADOW_OFFSET[1])) * 0.30
                        if shadow > 0.0:
                            trgb = _mix_rgb(trgb, SHADOW_COLOR, shadow)
                        cov = _clamp01(shape(u, v))
                        if cov > 0.0:
                            trgb = _mix_rgb(trgb, (255, 255, 255), cov)
                        alpha = ta
                        rgb = trgb
                    else:
                        cov = _clamp01(shape(u, v))
                        shadow = _clamp01(shape(u - SHADOW_OFFSET[0], v - SHADOW_OFFSET[1])) * 0.28
                        alpha = max(cov, shadow)
                        wsum = cov + shadow
                        if wsum > 0.0:
                            rgb = tuple(
                                int(round((color[i] * cov + SHADOW_COLOR[i] * shadow) / wsum))
                                for i in range(3)
                            )
                        else:
                            rgb = SHADOW_COLOR
                    r_acc += rgb[0] * alpha
                    g_acc += rgb[1] * alpha
                    b_acc += rgb[2] * alpha
                    a_acc += alpha
            n = SUB * SUB
            if a_acc <= 0.0:
                rows.extend((0, 0, 0, 0))
            else:
                rows.extend(
                    (
                        int(r_acc / a_acc),
                        int(g_acc / a_acc),
                        int(b_acc / a_acc),
                        int(255 * a_acc / n),
                    )
                )
    return rows


def _write_png(path, size, raw):
    def chunk(tag, payload):
        return (
            struct.pack(">I", len(payload))
            + tag
            + payload
            + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)
        )

    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    for name, size, mode, color, shape in SPECS:
        raw = _render(size, mode, color, shape)
        _write_png(os.path.join(OUT_DIR, name), size, raw)
        print("wrote", name)


if __name__ == "__main__":
    main()
