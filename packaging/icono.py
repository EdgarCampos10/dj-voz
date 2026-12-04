"""Genera packaging/dj-voz.ico (cuatro barras de ecualizador). Solo biblioteca estándar."""

import struct
import zlib
from pathlib import Path

SIZE = 256


def pixel(x: int, y: int) -> bytes:
    cx, cy = abs(x - 127.5), abs(y - 127.5)
    corner = 56
    if max(cx, cy) > 124 or (min(cx, cy) > 124 - corner and (cx - 68) ** 2 + (cy - 68) ** 2 > corner**2):
        return bytes(4)
    for left, top in ((52, 140), (94, 62), (136, 104), (178, 44)):
        dx = x - (left + 13)
        end = min(max(y, top + 13), 200 - 13)
        if dx * dx + (y - end) ** 2 <= 13 * 13:
            t = (y - 44) / 156  # de violeta a turquesa
            return bytes((int(139 - 60 * t), int(124 + 85 * t), int(255 - 58 * t), 255))
    return bytes((23, 25, 34, 255))


def png() -> bytes:
    rows = b"".join(b"\0" + b"".join(pixel(x, y) for x in range(SIZE)) for y in range(SIZE))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rows, 9))
        + chunk(b"IEND", b"")
    )


if __name__ == "__main__":
    image = png()
    # Cabecera ICO con una sola imagen PNG de 256 px.
    ico = struct.pack("<HHHBBBBHHII", 0, 1, 1, 0, 0, 0, 0, 1, 32, len(image), 22) + image
    Path(__file__).with_name("dj-voz.ico").write_bytes(ico)
