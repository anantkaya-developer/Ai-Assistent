"""Generates the home-screen icon, with no image library involved.

iOS only accepts PNG for apple-touch-icon, and pulling in Pillow to draw one
flat square would be the heaviest dependency in the project. A PNG is just
zlib-compressed scanlines wrapped in four chunks, so it is cheaper to write
those directly than to install something that can.
"""

import struct
import zlib

SIZE = 180
BG = (26, 29, 36)        # matches the UI's dark background
DOT = (74, 158, 255)     # the UI's accent blue


def _chunk(tag: bytes, data: bytes) -> bytes:
    return (struct.pack(">I", len(data)) + tag + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))


def _pixels() -> bytes:
    """A rounded square with a microphone-ish capsule in the middle."""
    cx = cy = SIZE / 2
    radius = SIZE * 0.22          # corner rounding
    cap_w, cap_h = SIZE * 0.15, SIZE * 0.30
    rows = []
    for y in range(SIZE):
        row = bytearray([0])      # PNG filter byte: none
        for x in range(SIZE):
            # Outside the rounded square is transparent.
            dx = max(radius - x, x - (SIZE - radius), 0)
            dy = max(radius - y, y - (SIZE - radius), 0)
            if dx * dx + dy * dy > radius * radius:
                row += bytes((0, 0, 0, 0))
                continue
            # The capsule, plus the little stand under it.
            in_cap = (abs(x - cx) <= cap_w / 2 and abs(y - cy + SIZE * 0.05) <= cap_h / 2)
            in_stem = (abs(x - cx) <= SIZE * 0.015 and
                       cy + SIZE * 0.12 <= y <= cy + SIZE * 0.22)
            in_arc = (abs((x - cx) ** 2 + (y - cy - SIZE * 0.03) ** 2
                          - (SIZE * 0.20) ** 2) < SIZE * 1.6
                      and y > cy - SIZE * 0.02)
            colour = DOT if (in_cap or in_stem or in_arc) else BG
            row += bytes((*colour, 255))
        rows.append(bytes(row))
    return b"".join(rows)


def png() -> bytes:
    header = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0)  # 8-bit RGBA
    return (b"\x89PNG\r\n\x1a\n"
            + _chunk(b"IHDR", header)
            + _chunk(b"IDAT", zlib.compress(_pixels(), 9))
            + _chunk(b"IEND", b""))
