"""每一頁共用的：背景、卡片、標題、頁碼、提示條。"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt

from .pictures import prepare_cover_image, resolve_asset_path
from .text_box import add_formatted_runs, make_textbox
from .text_fit import TEXTBOX_MARGIN_X_IN, estimate_lines, visible_text
from .theme import SLIDE_HEIGHT_IN, SLIDE_WIDTH_IN, hex_to_rgb


def set_shape_alpha(shape: Any, alpha_float: float) -> None:
    """Apply OOXML transparency (0.0 transparent .. 1.0 opaque) to a solid fill shape."""
    alpha_clamped = max(0.0, min(1.0, alpha_float))
    alpha_val = str(int(round(alpha_clamped * 100000)))
    sp_pr = shape._element.spPr
    solid_fill = sp_pr.find(qn("a:solidFill"))
    if solid_fill is None:
        return
    srgb = solid_fill.find(qn("a:srgbClr"))
    if srgb is None:
        return
    existing = srgb.find(qn("a:alpha"))
    if existing is not None:
        srgb.remove(existing)
    alpha_el = OxmlElement("a:alpha")
    alpha_el.set("val", alpha_val)
    srgb.append(alpha_el)


def add_rounded_card(
    slide: Any,
    left: float,
    top: float,
    width: float,
    height: float,
    palette: dict[str, str],
    fill_key: str = "card_bg",
    border_key: str = "card_border",
) -> Any:
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE,
        Inches(left),
        Inches(top),
        Inches(width),
        Inches(height),
    )
    shape.adjustments[0] = 0.04
    shape.fill.solid()
    shape.fill.fore_color.rgb = hex_to_rgb(palette[fill_key])
    shape.line.color.rgb = hex_to_rgb(palette[border_key])
    shape.line.width = Pt(1.25)
    return shape


def apply_background(
    slide: Any, slide_spec: dict[str, Any], palette: dict[str, str], base_dir: Path
) -> None:
    bg_fill = slide.background.fill
    bg_fill.solid()
    bg_fill.fore_color.rgb = hex_to_rgb(palette["bg"])

    bg_path = resolve_asset_path(
        slide_spec.get("bg_image") or slide_spec.get("background_image"), base_dir
    )
    if bg_path and bg_path.exists():
        img_stream = prepare_cover_image(bg_path)
        slide.shapes.add_picture(
            img_stream, Inches(0), Inches(0), Inches(SLIDE_WIDTH_IN), Inches(SLIDE_HEIGHT_IN)
        )

        overlay_alpha = float(slide_spec.get("bg_overlay_alpha", 0.55))
        if overlay_alpha > 0:
            scrim = slide.shapes.add_shape(
                MSO_SHAPE.RECTANGLE,
                Inches(0),
                Inches(0),
                Inches(SLIDE_WIDTH_IN),
                Inches(SLIDE_HEIGHT_IN),
            )
            scrim.fill.solid()
            scrim.fill.fore_color.rgb = hex_to_rgb(palette["scrim"])
            scrim.line.fill.background()
            set_shape_alpha(scrim, overlay_alpha)


def add_page_number(
    slide: Any, slide_idx: int, total_slides: int, palette: dict[str, str], font_name: str
) -> None:
    tf = make_textbox(slide, 11.4, 7.05, 1.35, 0.32, anchor=MSO_ANCHOR.MIDDLE)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.RIGHT
    add_formatted_runs(p, f"{slide_idx} / {total_slides}", font_name, 11, palette, "muted")


def add_header_block(
    slide: Any, slide_spec: dict[str, Any], palette: dict[str, str], font_name: str
) -> float:
    """Render optional eyebrow tag + slide title + accent bar + optional subtitle; return content top Y."""
    tag = slide_spec.get("tag")
    title_top = 0.42
    if tag:
        tf_tag = make_textbox(slide, 0.75, 0.30, 11.8, 0.34)
        add_formatted_runs(
            tf_tag.paragraphs[0], str(tag), font_name, 13, palette, "accent", base_bold=True
        )
        title_top = 0.62

    title_text = slide_spec.get("title", "")
    # Keep the title on one line (the accent bar and subtitle sit right under it): shrink 28pt → 22pt.
    title_size = 28
    while (
        title_size > 22 and estimate_lines(title_text, title_size, 11.8 - TEXTBOX_MARGIN_X_IN) > 1
    ):
        title_size -= 1
    if estimate_lines(title_text, title_size, 11.8 - TEXTBOX_MARGIN_X_IN) > 1:
        print(
            f"[WARN] 標題縮到 {title_size}pt 仍超過一行，請縮短：{visible_text(title_text)}",
            file=sys.stderr,
        )
    tf_title = make_textbox(slide, 0.75, title_top, 11.8, 0.68, anchor=MSO_ANCHOR.MIDDLE)
    add_formatted_runs(
        tf_title.paragraphs[0], title_text, font_name, title_size, palette, "text", base_bold=True
    )

    bar_top = title_top + 0.66
    bar = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0.75), Inches(bar_top), Inches(1.2), Inches(0.05)
    )
    bar.fill.solid()
    bar.fill.fore_color.rgb = hex_to_rgb(palette["accent"])
    bar.line.fill.background()

    next_top = bar_top + 0.18
    subtitle = slide_spec.get("subtitle")
    if subtitle:
        tf_sub = make_textbox(slide, 0.75, next_top, 11.8, 0.45)
        add_formatted_runs(tf_sub.paragraphs[0], str(subtitle), font_name, 15, palette, "muted")
        next_top += 0.50
    else:
        next_top += 0.08
    return next_top


def _add_callout_bar(
    slide: Any,
    left: float,
    top: float,
    width: float,
    height: float,
    label: str | None,
    text: str,
    tone: str,
    palette: dict[str, str],
    font_name: str,
) -> None:
    tone_key = tone if tone in ("accent", "highlight", "pass", "fail", "warn", "muted") else "warn"
    add_rounded_card(
        slide, left, top, width, height, palette, fill_key="callout_bg", border_key=tone_key
    )

    strip = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(left), Inches(top), Inches(0.1), Inches(height)
    )
    strip.fill.solid()
    strip.fill.fore_color.rgb = hex_to_rgb(palette[tone_key])
    strip.line.fill.background()

    tf = make_textbox(
        slide, left + 0.22, top + 0.06, width - 0.35, height - 0.12, anchor=MSO_ANCHOR.MIDDLE
    )
    p = tf.paragraphs[0]
    p.line_spacing = 1.2
    if label:
        add_formatted_runs(p, f"{label}：", font_name, 14, palette, tone_key, base_bold=True)
    add_formatted_runs(p, text, font_name, 14, palette, "text")
