#!/usr/bin/env python3
"""One Image: A Snowman Waiting in Line for Hot Coffee.

Stdlib-only rasterizer (math, os, struct, zlib). No PIL / numpy / fonts.
Draws at 2x supersampling, box-downsamples, writes one 1024x1024 PNG.
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2
W2 = W * SS
H2 = H * SS
INK = (52, 38, 34)
buf = bytearray(W2 * H2 * 3)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# ---------- low-level rasterizer (coords in 1024 space) ----------
def hline(x0, x1, y, c, alpha=255):
    if y < 0 or y >= H2:
        return
    x0 = max(0, int(x0)); x1 = min(W2 - 1, int(x1))
    if x1 < x0:
        return
    i = (y * W2 + x0) * 3
    n = x1 - x0 + 1
    if alpha >= 255:
        buf[i:i + n * 3] = bytes(c) * n
    else:
        a = alpha / 255.0
        for k in range(n):
            j = i + k * 3
            buf[j] = int(buf[j] * (1 - a) + c[0] * a)
            buf[j + 1] = int(buf[j + 1] * (1 - a) + c[1] * a)
            buf[j + 2] = int(buf[j + 2] * (1 - a) + c[2] * a)


def rect(x0, y0, x1, y1, c, alpha=255):
    for y in range(int(y0 * SS), int(y1 * SS)):
        hline(x0 * SS, x1 * SS - 1, y, c, alpha)


def rrect(x0, y0, x1, y1, r, c, outline=None, ow=6):
    rect(x0 + r, y0, x1 - r, y1, c)
    rect(x0, y0 + r, x1, y1 - r, c)
    for cx, cy in [(x0 + r, y0 + r), (x1 - r, y0 + r),
                   (x0 + r, y1 - r), (x1 - r, y1 - r)]:
        ellipse(cx, cy, r, r, c)
    if outline:
        line(x0 + r, y0, x1 - r, y0, outline, ow)
        line(x0 + r, y1, x1 - r, y1, outline, ow)
        line(x0, y0 + r, x0, y1 - r, outline, ow)
        line(x1, y0 + r, x1, y1 - r, outline, ow)
        arc(x0 + r, y0 + r, r, r, 180, 270, outline, ow)
        arc(x1 - r, y0 + r, r, r, 270, 360, outline, ow)
        arc(x1 - r, y1 - r, r, r, 0, 90, outline, ow)
        arc(x0 + r, y1 - r, r, r, 90, 180, outline, ow)


def ellipse(cx, cy, rx, ry, c, alpha=255):
    for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
        y = yy / SS - cy
        t = 1.0 - (y / ry) ** 2
        if t < 0:
            continue
        dx = rx * math.sqrt(t)
        hline((cx - dx) * SS, (cx + dx) * SS, yy, c, alpha)


def disk(cx, cy, r, c, alpha=255):
    ellipse(cx, cy, r, r, c, alpha)


def line(x0, y0, x1, y1, c, w=6, alpha=255):
    dist = math.hypot(x1 - x0, y1 - y0)
    steps = max(1, int(dist / max(1.0, w * 0.35)))
    for i in range(steps + 1):
        t = i / steps
        disk(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, w / 2.0, c, alpha)


def polyline(pts, c, w=6, closed=False):
    n = len(pts)
    rng = range(n) if closed else range(n - 1)
    for i in rng:
        a = pts[i]; b = pts[(i + 1) % n]
        line(a[0], a[1], b[0], b[1], c, w)
    for p in pts:
        disk(p[0], p[1], w / 2.0, c)


def polygon(pts, c, outline=None, ow=7):
    ys = [p[1] for p in pts]
    n = len(pts)
    for yy in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
        y = yy / SS
        xs = []
        for i in range(n):
            x1, y1 = pts[i]; x2, y2 = pts[(i + 1) % n]
            if (y1 <= y < y2) or (y2 <= y < y1):
                xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            hline(xs[i] * SS, xs[i + 1] * SS, yy, c)
    if outline:
        polyline(pts, outline, ow, closed=True)


def arc(cx, cy, rx, ry, start, end, c, w=7):
    if end < start:
        end += 360
    sweep = math.radians(end - start)
    steps = max(8, int(max(rx, ry) * sweep / max(1.0, w * 0.35)))
    prev = None
    for i in range(steps + 1):
        a = math.radians(start) + sweep * i / steps
        p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
        if prev:
            line(prev[0], prev[1], p[0], p[1], c, w)
        prev = p


def ellipse_o(cx, cy, rx, ry, c, outline=INK, ow=7):
    ellipse(cx, cy, rx, ry, c)
    if outline:
        arc(cx, cy, rx, ry, 0, 360, outline, ow)


# ---------- tiny 5x7 bitmap font (hand-coded) ----------
FONT = {
    'H': ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    'O': ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    'T': ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    'C': ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    'F': ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    'E': ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    ' ': ["00000"] * 7,
}


def text(s, cx, y, scale, c):
    """Centered bitmap text; scale = px per font pixel."""
    w = len(s) * 6 * scale - scale
    x = cx - w / 2
    for ch in s:
        glyph = FONT[ch]
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == '1':
                    rect(x + gx * scale, y + gy * scale,
                         x + (gx + 1) * scale, y + (gy + 1) * scale, c)
        x += 6 * scale
    return w


# ---------- scene helpers ----------
def steam(cx, cy, s=1.0, c=(255, 255, 255)):
    """Two wavy heat lines rising from (cx, cy)."""
    for off in (-16, 14):
        pts = []
        for i in range(21):
            t = i / 20
            pts.append((cx + off * s + math.sin(t * 5.2 + off) * 11 * s,
                        cy - t * 78 * s))
        polyline(pts, c, max(4, int(7 * s)))


def cup(cx, cy, s=1.0, body=(255, 252, 245), band=(214, 64, 52)):
    """Takeaway cup centered at cx, top edge at cy."""
    w, h = 34 * s, 52 * s
    polygon([(cx - w, cy), (cx + w, cy), (cx + w * 0.72, cy + h),
             (cx - w * 0.72, cy + h)], body, INK, max(4, int(6 * s)))
    rect(cx - w * 0.92, cy + h * 0.34, cx + w * 0.92, cy + h * 0.62, band)
    line(cx - w * 0.92, cy + h * 0.34, cx + w * 0.92, cy + h * 0.34, INK, 4)
    line(cx - w * 0.85, cy + h * 0.62, cx + w * 0.85, cy + h * 0.62, INK, 4)
    rrect(cx - w - 4 * s, cy - 13 * s, cx + w + 4 * s, cy + 2 * s,
          6 * s, (90, 58, 40), INK, 5)
    disk(cx, cy + h * 0.48, 9 * s, (255, 235, 200))


def customer(cx, feet, h, coat, hat, skin, scarf, hold_cup=False,
             phone=False):
    """Bundled-up customer in side profile, facing right (+x)."""
    head_r = h * 0.115
    head_cy = feet - h + head_r
    neck_y = head_cy + head_r * 0.85
    hip_y = feet - h * 0.34
    # legs + boots
    for dx, lean in [(-h * 0.055, -4), (h * 0.045, 10)]:
        line(cx + dx, hip_y, cx + dx + lean, feet - 14, (58, 52, 74), h * 0.075)
        polygon([(cx + dx + lean - 14, feet - 16), (cx + dx + lean + 30, feet - 16),
                 (cx + dx + lean + 34, feet), (cx + dx + lean - 14, feet)],
                (66, 42, 32), INK, 5)
    # coat: plump trapezoid, belly toward +x
    coat_pts = [(cx - h * 0.13, neck_y), (cx + h * 0.10, neck_y + 4),
                (cx + h * 0.17, hip_y - h * 0.10), (cx + h * 0.15, hip_y + 16),
                (cx - h * 0.16, hip_y + 16), (cx - h * 0.17, neck_y + h * 0.16)]
    polygon(coat_pts, coat, INK, 7)
    line(cx + h * 0.055, neck_y + 10, cx + h * 0.085, hip_y + 12, INK, 5)
    for i in range(3):
        disk(cx + h * 0.075, neck_y + h * (0.13 + 0.11 * i), 6, (255, 230, 170))
    # arm reaching forward
    sh_x, sh_y = cx + h * 0.06, neck_y + h * 0.10
    if hold_cup:
        hx, hy = cx + h * 0.30, neck_y + h * 0.30
    elif phone:
        hx, hy = cx + h * 0.24, neck_y + h * 0.34
    else:
        hx, hy = cx + h * 0.20, hip_y - h * 0.02
    line(sh_x, sh_y, hx, hy, coat, h * 0.085)
    line(sh_x, sh_y, hx, hy, INK, 4)
    ellipse_o(hx, hy, 15, 14, skin, INK, 5)          # mitten hand
    if hold_cup:
        cup(hx + 6, hy - 44, 0.85)
        steam(hx + 6, hy - 62, 0.8)
    if phone:
        polygon([(hx - 4, hy - 52), (hx + 26, hy - 46), (hx + 20, hy + 2),
                 (hx - 10, hy - 4)], (40, 44, 60), INK, 5)
        polygon([(hx + 1, hy - 45), (hx + 21, hy - 41), (hx + 16, hy - 6),
                 (hx - 4, hy - 9)], (170, 220, 255))
    # head in profile: skull + nose bump
    ellipse_o(cx, head_cy, head_r, head_r * 1.04, skin, INK, 7)
    ellipse(cx + head_r * 0.92, head_cy + head_r * 0.12, head_r * 0.30,
            head_r * 0.24, skin)
    arc(cx + head_r * 0.78, head_cy + head_r * 0.02, head_r * 0.34,
        head_r * 0.30, -55, 65, INK, 5)
    disk(cx + head_r * 0.42, head_cy + head_r * 0.02, 7, INK)   # eye
    arc(cx + head_r * 0.45, head_cy + head_r * 0.38, head_r * 0.30,
        head_r * 0.24, 15, 110, INK, 5)                          # smile
    ellipse(cx + head_r * 0.30, head_cy + head_r * 0.42, 13, 9,
            (255, 165, 140))                                     # cheek
    # beanie with pompom + brim (cap sits high so the face shows)
    cap = [(cx + head_r * 1.02 * math.cos(math.radians(180 + 180 * i / 20)),
            head_cy - head_r * 0.30 + head_r * 0.78 *
            math.sin(math.radians(180 + 180 * i / 20))) for i in range(21)]
    polygon(cap, hat, INK, 6)
    rrect(cx - head_r * 1.08, head_cy - head_r * 0.48,
          cx + head_r * 1.08, head_cy - head_r * 0.22, 10, hat, INK, 5)
    ellipse_o(cx - head_r * 0.55, head_cy - head_r * 1.18, 17, 17,
              (255, 250, 240), INK, 5)
    # scarf ring + tail down the back
    polygon([(cx - head_r * 0.95, neck_y - 6), (cx + head_r * 0.80, neck_y - 2),
             (cx + head_r * 0.72, neck_y + 26), (cx - head_r * 0.85, neck_y + 24)],
            scarf, INK, 6)
    polygon([(cx - head_r * 0.95, neck_y + 8), (cx - head_r * 0.45, neck_y + 14),
             (cx - head_r * 0.55, neck_y + h * 0.30),
             (cx - head_r * 1.05, neck_y + h * 0.26)], scarf, INK, 6)


def draw():
    # ---- warm cafe wall + floor ----
    for y in range(830):
        rect(0, y, W, y + 1, lerp((255, 214, 160), (246, 178, 120), y / 830))
    rect(0, 830, W, H, (146, 92, 58))
    for i in range(7):                                   # floorboards
        y = 852 + i * 27
        line(0, y, W, y, (116, 70, 42), 5)
    for i in range(9):
        x = 60 + i * 118
        line(x, 830 + (i % 3) * 27, x - 26, 884 + (i % 3) * 27, (116, 70, 42), 5)
    rect(0, 818, W, 834, (104, 62, 38))                  # skirting

    # ---- window, top-left: cold blue night, falling snow ----
    wx0, wy0, wx1, wy1 = 42, 56, 330, 428
    rrect(wx0 - 14, wy0 - 14, wx1 + 14, wy1 + 14, 26, (110, 66, 40), INK, 7)
    for y in range(wy0, wy1):
        rect(wx0, y, wx1, y + 1, lerp((38, 74, 140), (96, 150, 205),
                                      (y - wy0) / (wy1 - wy0)))
    disk(272, 118, 30, (255, 244, 200))                  # moon
    disk(258, 108, 26, (52, 92, 158))
    # pine silhouettes + snowy hill
    for px, ph in [(86, 150), (140, 196), (296, 128)]:
        for k in range(3):
            tw = 58 - k * 14
            ty = wy1 - 44 - k * ph * 0.30
            polygon([(px - tw, ty), (px + tw, ty), (px, ty - ph * 0.42)],
                    (24, 66, 74))
        rect(px - 6, wy1 - 52, px + 6, wy1 - 20, (40, 40, 52))
    hill = [(186 + 150 * math.cos(math.radians(180 + 180 * i / 24)),
             wy1 - 6 + 44 * math.sin(math.radians(180 + 180 * i / 24)))
            for i in range(25)] + [(336, wy1), (36, wy1)]
    polygon(hill, (235, 244, 255))
    for i in range(64):                                  # snowflakes
        fx = wx0 + 14 + (i * 97) % (wx1 - wx0 - 28)
        fy = wy0 + 14 + (i * 61) % (wy1 - wy0 - 60)
        disk(fx, fy, 3 + (i % 3) * 2, (255, 255, 255))
    line((wx0 + wx1) / 2, wy0, (wx0 + wx1) / 2, wy1, (110, 66, 40), 14)
    line(wx0, (wy0 + wy1) / 2, wx1, (wy0 + wy1) / 2, (110, 66, 40), 14)
    rrect(wx0 - 22, wy1 + 10, wx1 + 22, wy1 + 34, 10, (128, 78, 46), INK, 6)
    ellipse(110, wy1 + 12, 66, 13, (255, 255, 255))      # snow on sill
    ellipse(268, wy1 + 12, 52, 11, (255, 255, 255))

    # ---- hanging lamps ----
    for lx in (452,):
        line(lx, 0, lx, 74, INK, 6)
        polygon([(lx - 52, 128), (lx + 52, 128), (lx + 24, 72), (lx - 24, 72)],
                (198, 70, 52), INK, 6)
        ellipse(lx, 140, 30, 20, (255, 226, 140))
        ellipse(lx, 168, 86, 44, (255, 214, 120), 70)

    # ---- HOT COFFEE sign over the counter ----
    sx0, sy0, sx1, sy1 = 618, 66, 992, 262
    line(668, 0, 668, sy0, INK, 6)
    line(942, 0, 942, sy0, INK, 6)
    rrect(sx0, sy0, sx1, sy1, 24, (74, 44, 32), INK, 8)
    rrect(sx0 + 14, sy0 + 14, sx1 - 14, sy1 - 14, 18, (255, 243, 214), None)
    text("HOT", (sx0 + sx1) / 2 - 52, sy0 + 26, 9, (214, 64, 52))
    cup(sx1 - 66, sy0 + 30, 0.95)
    steam(sx1 - 66, sy0 + 16, 0.65, (214, 120, 80))
    text("COFFEE", (sx0 + sx1) / 2, sy0 + 104, 9, (74, 44, 32))

    # ---- counter, right ----
    rect(806, 560, 1024, 912, (150, 92, 56))
    for i in range(4):
        x = 838 + i * 52
        line(x, 612, x, 896, (118, 70, 42), 6)
    rrect(788, 532, 1024, 576, 12, (104, 62, 38), INK, 7)   # counter top
    rect(806, 884, 1024, 912, (104, 62, 38))
    # espresso machine
    rrect(872, 392, 1006, 534, 18, (196, 52, 44), INK, 7)
    rrect(888, 410, 990, 470, 12, (226, 230, 236), INK, 5)
    disk(918, 440, 15, (255, 205, 60)); arc(918, 440, 15, 15, 0, 360, INK, 4)
    line(918, 440, 928, 430, INK, 5)
    disk(962, 440, 9, (70, 200, 120)); arc(962, 440, 9, 9, 0, 360, INK, 4)
    rect(916, 470, 962, 494, (70, 72, 86))               # group head
    line(939, 494, 939, 506, (120, 78, 45), 7)           # coffee stream
    cup(939, 506, 0.62)                                  # cup being filled
    line(1006, 452, 1018, 512, (160, 166, 178), 9)       # steam wand
    # big steaming cup on the counter, the prize
    cup(838, 462, 1.15)
    steam(838, 446, 1.0, (255, 255, 255))

    # ---- queue of bundled customers (front one already has coffee) ----
    customer(566, 906, 322, (36, 140, 150), (238, 170, 40), (255, 205, 165),
             (238, 120, 60))
    customer(672, 912, 344, (128, 84, 196), (52, 160, 110), (196, 138, 96),
             (255, 205, 60))
    customer(772, 918, 360, (224, 150, 36), (214, 64, 52), (255, 220, 185),
             (36, 140, 150), hold_cup=True)

    # ---- the snowman hero, center-left, end of the line ----
    mx = 330
    # melting puddle + wet footprints trailing to the door side
    ellipse_o(mx, 918, 178, 34, (150, 205, 242), (70, 130, 180), 6)
    arc(mx, 918, 104, 20, 0, 360, (255, 255, 255), 5)
    arc(mx + 6, 918, 46, 10, 0, 360, (255, 255, 255), 4)
    for fx, fy in [(120, 946), (176, 928), (96, 902)]:
        ellipse(fx, fy, 26, 10, (170, 214, 246), 170)
    # stick arms (behind body): left drooping, right reaching with coins
    line(mx - 118, 688, mx - 216, 618, (96, 62, 38), 13)
    line(mx - 216, 618, mx - 248, 578, (96, 62, 38), 9)
    line(mx - 216, 618, mx - 262, 626, (96, 62, 38), 9)
    line(mx + 112, 676, mx + 172, 622, (96, 62, 38), 13)
    line(mx + 172, 622, mx + 196, 588, (96, 62, 38), 9)
    line(mx + 172, 622, mx + 212, 630, (96, 62, 38), 9)
    # body: big bottom ball + head, cool white with blue shade
    ellipse_o(mx, 762, 158, 152, (252, 253, 255), INK, 8)
    ellipse(mx - 62, 706, 66, 96, (222, 238, 252))
    ellipse(mx + 96, 800, 52, 92, (232, 244, 254))
    ellipse_o(mx + 8, 508, 108, 104, (252, 253, 255), INK, 8)
    ellipse(mx - 38, 472, 44, 58, (228, 242, 253))
    # coal buttons
    for by in (694, 752, 810):
        disk(mx + 26, by, 13, (40, 40, 52))
        disk(mx + 22, by - 4, 4, (150, 160, 180))
    # red scarf: ring + tail with fringe
    polygon([(mx - 88, 592), (mx + 104, 584), (mx + 110, 634),
             (mx - 80, 644)], (214, 64, 52), INK, 7)
    for i in range(4):
        line(mx - 58 + i * 44, 590, mx - 52 + i * 44, 638, (255, 205, 60), 9)
    polygon([(mx - 78, 630), (mx - 22, 636), (mx - 30, 748),
             (mx - 88, 736)], (214, 64, 52), INK, 7)
    line(mx - 82, 700, mx - 28, 706, (255, 205, 60), 10)
    for i in range(4):
        line(mx - 84 + i * 18, 740, mx - 86 + i * 18, 764, (214, 64, 52), 7)
    # little tilted top hat
    polygon([(mx - 62, 438), (mx + 52, 420), (mx + 38, 330), (mx - 48, 346)],
            (52, 48, 66), INK, 7)
    polygon([(mx - 56, 420), (mx + 48, 404), (mx + 50, 380), (mx - 52, 396)],
            (214, 64, 52))
    ellipse_o(mx - 6, 434, 104, 22, (52, 48, 66), INK, 6)
    # face: eager eyes locked on the coffee (to the right)
    for ex in (mx + 34, mx + 82):
        ellipse_o(ex, 492, 19, 23, (255, 255, 255), INK, 5)
        disk(ex + 8, 494, 9, (30, 30, 42))
        disk(ex + 11, 490, 3, (255, 255, 255))
    arc(mx + 32, 472, 24, 12, 195, 340, INK, 8)          # raised brows
    arc(mx + 84, 470, 24, 12, 195, 340, INK, 8)
    # carrot nose pointing at the counter
    polygon([(mx + 62, 512), (mx + 196, 540), (mx + 58, 548)],
            (242, 120, 36), INK, 6)
    line(mx + 96, 522, mx + 100, 540, (196, 84, 24), 6)
    line(mx + 132, 530, mx + 134, 542, (196, 84, 24), 6)
    # small open longing mouth + rosy melting cheeks
    ellipse_o(mx + 52, 576, 15, 19, (120, 52, 44), INK, 5)
    ellipse(mx + 52, 586, 9, 8, (232, 110, 110))
    ellipse(mx - 46, 552, 24, 15, (255, 170, 160))
    ellipse(mx + 96, 560, 18, 12, (255, 170, 160))
    # coins clutched in the reaching twig hand
    for cxx, cyy in [(mx + 176, 624), (mx + 198, 640), (mx + 178, 654)]:
        ellipse_o(cxx, cyy, 17, 17, (255, 205, 60), (170, 120, 30), 5)
        disk(cxx, cyy, 6, (255, 232, 150))
    # melting drips: chin, arm tip, hat brim
    for dx, dy, s in [(mx + 66, 612, 11), (mx - 244, 640, 10),
                      (mx + 92, 452, 9), (mx - 120, 856, 12)]:
        polygon([(dx, dy - s * 2), (dx - s, dy + s * 0.4),
                 (dx + s, dy + s * 0.4)], (120, 190, 240))
        ellipse(dx, dy + s * 0.5, s, s, (120, 190, 240))
        ellipse(dx - s * 0.3, dy + s * 0.4, s * 0.25, s * 0.35,
                (220, 242, 255))
    # heart of longing toward the cup
    hx, hy = 520, 420
    disk(hx - 16, hy, 19, (238, 90, 120))
    disk(hx + 16, hy, 19, (238, 90, 120))
    polygon([(hx - 33, hy + 8), (hx + 33, hy + 8), (hx, hy + 52)],
            (238, 90, 120))


# ---------- PNG writer ----------
def write_png(path):
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        r0 = (2 * y) * W2 * 3
        r1 = (2 * y + 1) * W2 * 3
        row = bytearray(W * 3)
        for x in range(W):
            i0 = r0 + 6 * x; i1 = r1 + 6 * x; o = 3 * x
            row[o] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2
            row[o + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4]) >> 2
            row[o + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5]) >> 2
        raw += row

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 6)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


def main():
    draw()
    out = os.environ.get("OUTPUT", "/output/entry.png")
    try:
        d = os.path.dirname(os.path.abspath(out))
        os.makedirs(d, exist_ok=True)
        write_png(out)
    except OSError:
        write_png("entry.png")


if __name__ == "__main__":
    main()
