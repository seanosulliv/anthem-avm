"""Draw the integration icon with no dependencies.

An "A" whose crossbar is a signal radiating upward, on a dark rounded tile.
Writes brand/icon.png (256 px) and brand/icon@2x.png (512 px).

    python3 tools/make_icon.py
"""

import math
import struct
import zlib
from pathlib import Path

SIZE = 512
SAMPLES = 3  # per axis, for smooth edges

TILE = (0x1B, 0x24, 0x30)
LETTER = (0xE8, 0xED, 0xF2)
SIGNAL = (0xF2, 0xA9, 0x3B)


def segment_distance(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def in_rounded_square(px, py, radius=112):
    x = abs(px - SIZE / 2) - (SIZE / 2 - radius)
    y = abs(py - SIZE / 2) - (SIZE / 2 - radius)
    return math.hypot(max(x, 0), max(y, 0)) <= radius


APEX = (256, 116)
FEET = ((146, 396), (366, 396))
CENTRE = (256, 350)
RADII = (22, 44, 66)
FAN = math.radians(32)


def pixel(px, py):
    """Return (r, g, b, a) coverage colour for one sample, or None."""
    if not in_rounded_square(px, py):
        return None
    for foot in FEET:
        if segment_distance(px, py, *foot, *APEX) <= 24:
            return LETTER
    dx, dy = px - CENTRE[0], CENTRE[1] - py
    radius = math.hypot(dx, dy)
    if radius <= 11:
        return SIGNAL
    if dy > 0 and abs(math.atan2(dx, dy)) <= FAN:
        if any(abs(radius - r) <= 8 for r in RADII):
            return SIGNAL
    # Round the ends of the arcs.
    for r in RADII:
        for sign in (-1, 1):
            ex = CENTRE[0] + r * math.sin(sign * FAN)
            ey = CENTRE[1] - r * math.cos(FAN)
            if math.hypot(px - ex, py - ey) <= 8:
                return SIGNAL
    return TILE


def render():
    rows = []
    step = 1 / SAMPLES
    for y in range(SIZE):
        row = bytearray()
        for x in range(SIZE):
            r = g = b = hits = 0
            for sy in range(SAMPLES):
                for sx in range(SAMPLES):
                    colour = pixel(x + (sx + 0.5) * step, y + (sy + 0.5) * step)
                    if colour:
                        r, g, b, hits = r + colour[0], g + colour[1], b + colour[2], hits + 1
            total = SAMPLES * SAMPLES
            if hits:
                row += bytes((r // hits, g // hits, b // hits, 255 * hits // total))
            else:
                row += bytes((0, 0, 0, 0))
        rows.append(bytes(row))
    return rows


def halve(rows):
    out = []
    for y in range(0, len(rows), 2):
        row = bytearray()
        for x in range(0, len(rows[y]) // 4, 2):
            px = [rows[y + dy][(x + dx) * 4:(x + dx) * 4 + 4] for dy in (0, 1) for dx in (0, 1)]
            alpha = sum(p[3] for p in px)
            if alpha:
                row += bytes(sum(p[c] * p[3] for p in px) // alpha for c in range(3))
                row.append(alpha // 4)
            else:
                row += bytes((0, 0, 0, 0))
        out.append(bytes(row))
    return out


def write_png(path, rows):
    height, width = len(rows), len(rows[0]) // 4

    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    raw = b"".join(b"\x00" + row for row in rows)
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


if __name__ == "__main__":
    out = Path(__file__).resolve().parents[1] / "custom_components/anthem_avm/brand"
    out.mkdir(exist_ok=True)
    big = render()
    write_png(out / "icon@2x.png", big)
    write_png(out / "icon.png", halve(big))
    print("wrote", out)
