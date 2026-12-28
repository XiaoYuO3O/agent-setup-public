"""找圖檔、裁滿版底圖、把圖等比例放進範圍。"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps
from pptx.util import Inches


def resolve_asset_path(raw_path: str | None, base_dir: Path) -> Path | None:
    if not raw_path:
        return None
    candidate = Path(raw_path)
    if candidate.is_absolute():
        return candidate
    rel = (base_dir / candidate).resolve()
    if rel.exists():
        return rel
    return candidate.resolve()


def prepare_cover_image(
    image_path: Path, target_w_px: int = 1920, target_h_px: int = 1080
) -> BytesIO:
    """Center-crop and resize an image to exact 16:9 widescreen dimensions in memory."""
    with Image.open(image_path) as img:
        rgb = img.convert("RGB")
        fitted = ImageOps.fit(rgb, (target_w_px, target_h_px), method=Image.Resampling.LANCZOS)
        buf = BytesIO()
        fitted.save(buf, format="PNG")
        buf.seek(0)
        return buf


def add_picture_fit(
    slide: Any, image_path: Path, left: float, top: float, max_w: float, max_h: float
) -> None:
    """Insert an image preserving aspect ratio, centered inside (left, top, max_w, max_h) inches."""
    with Image.open(image_path) as img:
        w_px, h_px = img.size
    if w_px <= 0 or h_px <= 0:
        return
    box_ratio = max_w / max_h
    img_ratio = w_px / h_px
    if img_ratio >= box_ratio:
        draw_w = max_w
        draw_h = max_w / img_ratio
    else:
        draw_h = max_h
        draw_w = max_h * img_ratio
    draw_x = left + (max_w - draw_w) / 2.0
    draw_y = top + (max_h - draw_h) / 2.0
    slide.shapes.add_picture(
        str(image_path), Inches(draw_x), Inches(draw_y), Inches(draw_w), Inches(draw_h)
    )
