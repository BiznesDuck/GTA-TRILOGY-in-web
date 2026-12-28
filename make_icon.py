"""Generate a sleek multi-size dark GTA Trilogy .ico using pure Python stdlib."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def _encode_png(width: int, height: int, pixels: bytes) -> bytes:
    raw = bytearray()
    stride = width * 4
    for y in range(height):
        raw.append(0)
        raw.extend(pixels[y * stride : (y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + _png_chunk(b"IEND", b"")


def _render_icon(size: int) -> bytes:
    buf = bytearray(size * size * 4)
    r_corner, pad, border = size * 0.22, size * 0.04, max(2.0, size * 0.06)
    for y in range(size):
        t = y / max(1, size - 1)
        if t < 0.5:
            k = t * 2
            br, bg, bb = int(251 * (1 - k) + 236 * k), int(146 * (1 - k) + 72 * k), int(60 * (1 - k) + 153 * k)
        else:
            k = (t - 0.5) * 2
            br, bg, bb = int(236 * (1 - k) + 96 * k), int(72 * (1 - k) + 165 * k), int(153 * (1 - k) + 250 * k)
        for x in range(size):
            dx = max(abs(x + 0.5 - size / 2) - (size / 2 - pad - r_corner), 0.0)
            dy = max(abs(y + 0.5 - size / 2) - (size / 2 - pad - r_corner), 0.0)
            dist = (dx * dx + dy * dy) ** 0.5 - r_corner
            if dist > 0.6:
                continue
            alpha = 255 if dist < -0.6 else int(255 * (0.6 - dist) / 1.2)
            if dist > -border:
                cr, cg, cb = br, bg, bb
            else:
                cr, cg, cb = int(16 + (1 - t) * 14), int(19 + (1 - t) * 14), int(28 + (1 - t) * 18)
                nx, ny = (x + 0.5) / size, (y + 0.5) / size
                if 0.25 <= nx <= 0.35 and 0.27 <= ny <= 0.73:
                    cr, cg, cb = (96, 165, 250) if ny < 0.41 else ((244, 114, 182) if ny < 0.57 else (251, 146, 60))
                if 0.42 <= nx <= 0.76:
                    prog = (nx - 0.42) / 0.34
                    if abs(ny - 0.50) <= (1.0 - prog) * 0.24:
                        cr, cg, cb = int(255 * (1 - prog * 0.1)), int(245 * (1 - prog * 0.28)), int(225 * (1 - prog * 0.55))
            idx = (y * size + x) * 4
            buf[idx : idx + 4] = bytes((cr, cg, cb, alpha))
    return _encode_png(size, size, bytes(buf))


def build_ico(output_path: Path) -> None:
    sizes = (16, 32, 48, 64, 128, 256)
    images = [(s, _render_icon(s)) for s in sizes]
    header = struct.pack("<HHH", 0, 1, len(images))
    entries, payload, offset = bytearray(), bytearray(), 6 + 16 * len(images)
    for size, png_data in images:
        dim = 0 if size >= 256 else size
        entries.extend(struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png_data), offset))
        payload.extend(png_data)
        offset += len(png_data)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(header + bytes(entries) + bytes(payload))
    print(f"Generated {output_path} ({output_path.stat().st_size} bytes)")


if __name__ == "__main__":
    build_ico(Path(__file__).resolve().parent / "assets" / "app_icon.ico")
