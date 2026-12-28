"""把整張圖示表切成一個個去背圖示。"""

from __future__ import annotations

from collections import deque
from pathlib import Path

from PIL import Image


def _estimate_border_color(img: Image.Image) -> tuple[int, int, int]:
    w, h = img.size
    samples = []
    for x, y in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1), (w // 2, 0), (0, h // 2)]:
        r, g, b, _ = img.getpixel((x, y))
        samples.append((r, g, b))
    return (
        sum(c[0] for c in samples) // len(samples),
        sum(c[1] for c in samples) // len(samples),
        sum(c[2] for c in samples) // len(samples),
    )


def remove_border_background(cell_img: Image.Image, tolerance: int = 38) -> Image.Image:
    """Flood-fill remove background starting from cell edges to preserve interior light details."""
    rgba = cell_img.convert("RGBA")
    w, h = rgba.size
    if w == 0 or h == 0:
        return rgba

    bg_r, bg_g, bg_b = _estimate_border_color(rgba)
    pixels = rgba.load()
    visited = [[False] * w for _ in range(h)]
    queue: deque[tuple[int, int]] = deque()

    def color_dist(r: int, g: int, b: int) -> float:
        return ((r - bg_r) ** 2 + (g - bg_g) ** 2 + (b - bg_b) ** 2) ** 0.5

    for x in range(w):
        queue.append((x, 0))
        queue.append((x, h - 1))
    for y in range(h):
        queue.append((0, y))
        queue.append((w - 1, y))

    soft_limit = tolerance * 1.45
    while queue:
        cx, cy = queue.popleft()
        if visited[cy][cx]:
            continue
        visited[cy][cx] = True
        r, g, b, a = pixels[cx, cy]
        dist = color_dist(r, g, b)
        if dist <= tolerance:
            pixels[cx, cy] = (r, g, b, 0)
            for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                if 0 <= nx < w and 0 <= ny < h and not visited[ny][nx]:
                    queue.append((nx, ny))
        elif dist <= soft_limit:
            ratio = (dist - tolerance) / max(1.0, (soft_limit - tolerance))
            pixels[cx, cy] = (r, g, b, int(a * ratio))

    bbox = rgba.getbbox()
    if bbox:
        rgba = rgba.crop(bbox)
    return rgba


def slice_sprite_grid(
    input_path: Path,
    rows: int,
    cols: int,
    out_dir: Path,
    prefix: str,
    inset_pct: float,
    tolerance: int,
    skip_rembg: bool,
) -> None:
    if rows <= 0 or cols <= 0:
        raise ValueError("rows and cols must be positive integers.")
    out_dir.mkdir(parents=True, exist_ok=True)

    with Image.open(input_path) as src:
        rgba = src.convert("RGBA")
        w, h = rgba.size
        cell_w = w / cols
        cell_h = h / rows

        saved: list[Path] = []
        idx = 1
        for r in range(rows):
            for c in range(cols):
                x0 = int(round(c * cell_w + cell_w * inset_pct))
                y0 = int(round(r * cell_h + cell_h * inset_pct))
                x1 = int(round((c + 1) * cell_w - cell_w * inset_pct))
                y1 = int(round((r + 1) * cell_h - cell_h * inset_pct))
                cell = rgba.crop((max(0, x0), max(0, y0), min(w, x1), min(h, y1)))
                if not skip_rembg:
                    cell = remove_border_background(cell, tolerance=tolerance)
                out_file = out_dir / f"{prefix}_{idx:02d}.png"
                cell.save(out_file, format="PNG")
                saved.append(out_file)
                idx += 1

    print(f"[OK] Sliced {len(saved)} icons -> {out_dir.resolve()}")
