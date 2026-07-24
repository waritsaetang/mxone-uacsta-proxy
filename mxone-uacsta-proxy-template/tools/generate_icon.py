from __future__ import annotations

import struct
import zlib
from pathlib import Path


def blend(dst: tuple[int, int, int, int], src: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    sr, sg, sb, sa = src
    dr, dg, db, da = dst
    alpha = sa / 255.0
    inv = 1.0 - alpha
    return (
        int(sr * alpha + dr * inv),
        int(sg * alpha + dg * inv),
        int(sb * alpha + db * inv),
        255,
    )


def set_px(pixels: list[list[tuple[int, int, int, int]]], x: int, y: int, color: tuple[int, int, int, int]) -> None:
    if 0 <= y < len(pixels) and 0 <= x < len(pixels[y]):
        pixels[y][x] = blend(pixels[y][x], color)


def fill_rect(
    pixels: list[list[tuple[int, int, int, int]]],
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    color: tuple[int, int, int, int],
) -> None:
    for y in range(y0, y1):
        for x in range(x0, x1):
            set_px(pixels, x, y, color)


def fill_circle(
    pixels: list[list[tuple[int, int, int, int]]],
    cx: int,
    cy: int,
    radius: int,
    color: tuple[int, int, int, int],
) -> None:
    r2 = radius * radius
    for y in range(cy - radius, cy + radius + 1):
        for x in range(cx - radius, cx + radius + 1):
            if (x - cx) * (x - cx) + (y - cy) * (y - cy) <= r2:
                set_px(pixels, x, y, color)


def stroke_line(
    pixels: list[list[tuple[int, int, int, int]]],
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    width: int,
    color: tuple[int, int, int, int],
) -> None:
    dx = x1 - x0
    dy = y1 - y0
    steps = max(abs(dx), abs(dy), 1)
    radius = max(1, width // 2)
    for i in range(steps + 1):
        x = round(x0 + dx * i / steps)
        y = round(y0 + dy * i / steps)
        fill_circle(pixels, x, y, radius, color)


def write_png(path: Path, pixels: list[list[tuple[int, int, int, int]]]) -> bytes:
    height = len(pixels)
    width = len(pixels[0])
    raw = bytearray()
    for row in pixels:
        raw.append(0)
        for r, g, b, a in row:
            raw.extend((r, g, b, a))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    data = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )
    path.write_bytes(data)
    return data


def make_icon(size: int) -> list[list[tuple[int, int, int, int]]]:
    pixels = [[(0, 0, 0, 0) for _ in range(size)] for _ in range(size)]
    blue = (0, 111, 186, 255)
    sky = (30, 151, 215, 255)
    white = (255, 255, 255, 255)
    pale = (225, 244, 255, 255)
    dark = (0, 78, 138, 255)

    margin = max(2, size // 12)
    fill_rect(pixels, margin, margin, size - margin, size - margin, blue)
    fill_rect(pixels, margin * 2, margin * 2, size - margin * 2, size - margin * 2, sky)

    tower_x = size // 4
    tower_y = size // 4
    tower_w = max(4, size // 4)
    tower_h = size // 2
    fill_rect(pixels, tower_x, tower_y, tower_x + tower_w, tower_y + tower_h, white)
    fill_rect(pixels, tower_x + tower_w // 3, tower_y, tower_x + tower_w, tower_y + tower_h, pale)

    for offset in (0, size // 10, size // 5):
        stroke_line(
            pixels,
            tower_x + tower_w + size // 12,
            tower_y + tower_h // 2,
            tower_x + tower_w + size // 4 + offset,
            tower_y + tower_h // 4 - offset // 3,
            max(2, size // 28),
            white,
        )
        stroke_line(
            pixels,
            tower_x + tower_w + size // 12,
            tower_y + tower_h // 2,
            tower_x + tower_w + size // 4 + offset,
            tower_y + tower_h * 3 // 4 + offset // 3,
            max(2, size // 28),
            white,
        )

    fill_circle(pixels, size * 3 // 4, size * 3 // 4, max(3, size // 8), dark)
    fill_circle(pixels, size * 3 // 4, size * 3 // 4, max(2, size // 16), white)
    return pixels


def write_ico(path: Path, images: list[bytes], sizes: list[int]) -> None:
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    directory = bytearray()
    for size, data in zip(sizes, images):
        directory.extend(
            struct.pack(
                "<BBBBHHII",
                0 if size == 256 else size,
                0 if size == 256 else size,
                0,
                0,
                1,
                32,
                len(data),
                offset,
            )
        )
        offset += len(data)
    path.write_bytes(header + bytes(directory) + b"".join(images))


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    asset_dir = root / "assets"
    asset_dir.mkdir(exist_ok=True)
    sizes = [16, 32, 48, 64, 128, 256]
    images = []
    for size in sizes:
        png_path = asset_dir / f"flexcom_mxone_csta_proxy_{size}.png"
        images.append(write_png(png_path, make_icon(size)))
    write_ico(asset_dir / "flexcom_mxone_csta_proxy.ico", images, sizes)


if __name__ == "__main__":
    main()
