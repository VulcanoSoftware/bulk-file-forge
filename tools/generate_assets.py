"""Generates the PNG icon assets used by the Bulk File Forge UI.

Run from the repository root:  python tools/generate_assets.py
Standard library only; every icon is drawn procedurally with supersampling.
"""

import os
import struct
import zlib

OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")

BOLT_POINTS = (
    0.58, 0.04, 0.24, 0.56, 0.47, 0.56,
    0.36, 0.96, 0.76, 0.40, 0.52, 0.40, 0.70, 0.04,
)

PLAY_POINTS = (
    0.30, 0.16, 0.30, 0.84, 0.82, 0.50,
)

FLAME_POINTS = (
    0.50, 0.05, 0.70, 0.34, 0.76, 0.58,
    0.62, 0.84, 0.38, 0.84, 0.24, 0.58, 0.30, 0.34,
)


def _hex_to_rgb(color):
    return tuple(int(color[i : i + 2], 16) for i in (1, 3, 5))


def _mix(c1, c2, t):
    return tuple(int(round(a + (b - a) * t)) for a, b in zip(c1, c2))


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
    return max(0.0, min(1.0, 0.5 - d / aa))


def _shape_bolt(u, v):
    return 1.0 if _point_in_poly(u, v, BOLT_POINTS) else 0.0


def _shape_play(u, v):
    return 1.0 if _point_in_poly(u, v, PLAY_POINTS) else 0.0


def _shape_flame(u, v):
    return 1.0 if _point_in_poly(u, v, FLAME_POINTS) else 0.0


def _shape_stop(u, v):
    return _alpha(_sd_round_rect(u, v, 0.5, 0.5, 0.27, 0.27, 0.09))


def _shape_folder(u, v):
    tab = _alpha(_sd_round_rect(u, v, 0.30, 0.26, 0.17, 0.075, 0.05))
    body = _alpha(_sd_round_rect(u, v, 0.50, 0.56, 0.36, 0.26, 0.08))
    return max(tab, body)


def _shape_folder_open(u, v):
    folder = _shape_folder(u, v)
    ring = _alpha(abs(((u - 0.64) ** 2 + (v - 0.60) ** 2) ** 0.5 - 0.15), 0.03)
    handle = _alpha(_sd_segment(u, v, 0.74, 0.70, 0.87, 0.83, 0.045), 0.03)
    lens = max(ring, handle)
    return max(folder, lens)


def _shape_file(u, v):
    body = _sd_round_rect(u, v, 0.5, 0.5, 0.27, 0.38, 0.08)
    if body >= 0.0:
        return 0.0
    if u > 0.60 and v < 0.28 and (u - 0.60) + (0.28 - v) > 0.16:
        return 0.0
    return 1.0


def _shape_chart(u, v):
    bars = (
        (0.22, 0.72, 0.075, 0.18),
        (0.50, 0.60, 0.075, 0.30),
        (0.78, 0.48, 0.075, 0.42),
    )
    return max(_alpha(_sd_round_rect(u, v, cx, cy, hx, hy, 0.04)) for cx, cy, hx, hy in bars)


def _shape_box(u, v):
    lid = _alpha(_sd_round_rect(u, v, 0.5, 0.26, 0.38, 0.07, 0.04))
    body = _alpha(_sd_round_rect(u, v, 0.5, 0.62, 0.30, 0.26, 0.06))
    return max(lid, body)


def _shape_database(u, v):
    body = 0.18 <= u <= 0.82 and 0.22 <= v <= 0.80
    top = ((u - 0.5) / 0.32) ** 2 + ((v - 0.22) / 0.11) ** 2 <= 1.0
    bottom = ((u - 0.5) / 0.32) ** 2 + ((v - 0.80) / 0.11) ** 2 <= 1.0
    cyl = body or top or bottom
    gap = 0.40 <= v <= 0.45 or 0.58 <= v <= 0.63
    return 1.0 if cyl and not gap else 0.0


def _shape_gauge(u, v):
    ring = _alpha(abs(((u - 0.5) ** 2 + (v - 0.56) ** 2) ** 0.5 - 0.34), 0.05)
    needle = _alpha(_sd_segment(u, v, 0.5, 0.56, 0.72, 0.36, 0.045), 0.04)
    return max(ring, needle)


def _shape_clock(u, v):
    ring = _alpha(abs(((u - 0.5) ** 2 + (v - 0.5) ** 2) ** 0.5 - 0.36), 0.05)
    hand_v = _alpha(_sd_segment(u, v, 0.5, 0.5, 0.5, 0.28, 0.04), 0.04)
    hand_h = _alpha(_sd_segment(u, v, 0.5, 0.5, 0.66, 0.58, 0.04), 0.04)
    return max(ring, hand_v, hand_h)


def _shape_files(u, v):
    back = _alpha(_sd_round_rect(u, v, 0.60, 0.38, 0.23, 0.27, 0.06))
    front = _alpha(_sd_round_rect(u, v, 0.40, 0.62, 0.23, 0.27, 0.06))
    return max(back, front)


def _tile(u, v, base_color):
    d = _sd_round_rect(u, v, 0.5, 0.5, 0.46, 0.46, 0.18)
    a = _alpha(d, 0.05)
    hi = _mix(base_color, (255, 255, 255), 0.45)
    lo = _mix(base_color, (0, 0, 0), 0.35)
    r, g, b = _mix(hi, lo, (u + v) / 2.0)
    return a, r, g, b


SPECS = (
    ("app_icon.png", 64, "tile", "#00f0ff", _shape_bolt),
    ("hero_bolt.png", 30, "plain", "#00f0ff", _shape_bolt),
    ("section_folder.png", 28, "tile", "#00f0ff", _shape_folder),
    ("section_file.png", 28, "tile", "#6366f1", _shape_file),
    ("section_bolt.png", 28, "tile", "#c084fc", _shape_bolt),
    ("section_chart.png", 28, "tile", "#10b981", _shape_chart),
    ("btn_play.png", 18, "plain", "#ffffff", _shape_play),
    ("btn_play_disabled.png", 18, "plain", "#5a6b84", _shape_play),
    ("btn_stop.png", 18, "plain", "#ffffff", _shape_stop),
    ("btn_stop_disabled.png", 18, "plain", "#5a6b84", _shape_stop),
    ("btn_folder.png", 18, "plain", "#ffffff", _shape_folder),
    ("btn_browse.png", 18, "plain", "#00f0ff", _shape_folder_open),
    ("preset_bolt.png", 16, "plain", "#00f0ff", _shape_bolt),
    ("preset_box.png", 16, "plain", "#818cf8", _shape_box),
    ("preset_flame.png", 16, "plain", "#c084fc", _shape_flame),
    ("kpi_files.png", 16, "plain", "#b6c2d6", _shape_files),
    ("kpi_data.png", 16, "plain", "#00f0ff", _shape_database),
    ("kpi_speed.png", 16, "plain", "#10b981", _shape_gauge),
    ("kpi_time.png", 16, "plain", "#c084fc", _shape_clock),
)

SUB = 4


def _render(size, mode, color_hex, shape):
    color = _hex_to_rgb(color_hex)
    rows = bytearray()
    step = 1.0 / (size * SUB)
    for y in range(size):
        rows.append(0)
        for x in range(size):
            r = g = b = a_acc = 0.0
            for sy in range(SUB):
                for sx in range(SUB):
                    u = (x + (sx + 0.5) / SUB) / size
                    v = (y + (sy + 0.5) / SUB) / size
                    cover = max(0.0, min(1.0, shape(u, v)))
                    if mode == "tile":
                        ta, tr, tg, tb = _tile(u, v, color)
                        if cover > 0.0:
                            k = cover
                            tr = tr + (255 - tr) * k
                            tg = tg + (255 - tg) * k
                            tb = tb + (255 - tb) * k
                        alpha = ta
                    else:
                        tr, tg, tb = color
                        alpha = cover
                    r += tr * alpha
                    g += tg * alpha
                    b += tb * alpha
                    a_acc += alpha
            n = SUB * SUB
            if a_acc <= 0.0:
                rows.extend((0, 0, 0, 0))
            else:
                rows.extend(
                    (
                        int(r / a_acc),
                        int(g / a_acc),
                        int(b / a_acc),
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
