"""教學簡報的版型。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches

from .page import add_header_block, add_rounded_card, set_shape_alpha
from .pictures import add_picture_fit, prepare_cover_image, resolve_asset_path
from .text_box import add_bullet_paragraphs, add_formatted_runs, make_textbox
from .text_fit import (
    TEXTBOX_MARGIN_X_IN,
    TEXTBOX_MARGIN_Y_IN,
    estimate_height_in,
    fit_font_size,
    strip_note_prefix,
)
from .theme import SLIDE_HEIGHT_IN, SLIDE_WIDTH_IN, hex_to_rgb


def render_title_slide(
    slide: Any, spec: dict[str, Any], palette: dict[str, str], font_name: str, _: Path
) -> None:
    tag = spec.get("tag")
    if tag:
        tf_tag = make_textbox(slide, 1.2, 1.55, 10.9, 0.45)
        p_tag = tf_tag.paragraphs[0]
        p_tag.alignment = PP_ALIGN.CENTER
        add_formatted_runs(p_tag, str(tag), font_name, 16, palette, "accent", base_bold=True)

    tf_title = make_textbox(slide, 1.0, 2.15, 11.333, 1.8, anchor=MSO_ANCHOR.MIDDLE)
    p_title = tf_title.paragraphs[0]
    p_title.alignment = PP_ALIGN.CENTER
    add_formatted_runs(
        p_title, spec.get("title", "簡報標題"), font_name, 44, palette, "text", base_bold=True
    )

    bar = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(5.66), Inches(4.15), Inches(2.0), Inches(0.06)
    )
    bar.fill.solid()
    bar.fill.fore_color.rgb = hex_to_rgb(palette["accent"])
    bar.line.fill.background()

    subtitle = spec.get("subtitle")
    if subtitle:
        tf_sub = make_textbox(slide, 1.4, 4.4, 10.5, 0.9)
        p_sub = tf_sub.paragraphs[0]
        p_sub.alignment = PP_ALIGN.CENTER
        add_formatted_runs(p_sub, subtitle, font_name, 20, palette, "muted")

    footer = spec.get("footer")
    if footer:
        tf_foot = make_textbox(slide, 1.4, 6.45, 10.5, 0.45)
        p_foot = tf_foot.paragraphs[0]
        p_foot.alignment = PP_ALIGN.CENTER
        add_formatted_runs(p_foot, footer, font_name, 14, palette, "muted")


def render_section_slide(
    slide: Any, spec: dict[str, Any], palette: dict[str, str], font_name: str, _: Path
) -> None:
    tag = spec.get("tag")
    if tag:
        tf_tag = make_textbox(slide, 1.0, 2.2, 11.3, 0.45)
        add_formatted_runs(
            tf_tag.paragraphs[0], str(tag), font_name, 16, palette, "accent", base_bold=True
        )

    tf_title = make_textbox(slide, 1.0, 2.75, 11.3, 1.5, anchor=MSO_ANCHOR.MIDDLE)
    add_formatted_runs(
        tf_title.paragraphs[0],
        spec.get("title", ""),
        font_name,
        40,
        palette,
        "text",
        base_bold=True,
    )

    bar = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(1.0), Inches(4.35), Inches(2.2), Inches(0.07)
    )
    bar.fill.solid()
    bar.fill.fore_color.rgb = hex_to_rgb(palette["highlight"])
    bar.line.fill.background()

    subtitle = spec.get("subtitle")
    if subtitle:
        tf_sub = make_textbox(slide, 1.0, 4.65, 10.5, 1.0)
        add_formatted_runs(tf_sub.paragraphs[0], subtitle, font_name, 20, palette, "muted")


def render_bullets_slide(
    slide: Any, spec: dict[str, Any], palette: dict[str, str], font_name: str, base_dir: Path
) -> None:
    content_top = add_header_block(slide, spec, palette, font_name)
    img_path = resolve_asset_path(spec.get("image"), base_dir)
    has_image = bool(img_path and img_path.exists())

    text_width = 7.1 if has_image else 11.8
    items = spec.get("items", [])
    box_h = 6.85 - content_top
    size = fit_font_size(items, 19, 13, text_width - 0.3, box_h, 1.25, 14)
    tf = make_textbox(slide, 0.75, content_top, text_width, box_h)
    add_bullet_paragraphs(tf, items, "▸", font_name, size, palette, 1.25, 14 * size / 19)

    if has_image and img_path is not None:
        add_rounded_card(slide, 8.15, content_top, 4.4, 6.65 - content_top, palette)
        add_picture_fit(slide, img_path, 8.3, content_top + 0.15, 4.1, 6.35 - content_top)


def render_cards_slide(
    slide: Any, spec: dict[str, Any], palette: dict[str, str], font_name: str, base_dir: Path
) -> None:
    content_top = add_header_block(slide, spec, palette, font_name)
    cards = spec.get("cards", [])
    if not cards:
        return

    count = min(len(cards), 4)
    total_w = 11.833
    gap = 0.28
    card_w = (total_w - gap * (count - 1)) / count
    card_h = 6.85 - content_top

    for idx, card in enumerate(cards[:4]):
        left = 0.75 + idx * (card_w + gap)
        add_rounded_card(slide, left, content_top, card_w, card_h, palette)

        inner_top = content_top + 0.24
        icon_path = resolve_asset_path(card.get("icon"), base_dir)
        if icon_path and icon_path.exists():
            add_picture_fit(slide, icon_path, left + 0.25, inner_top, 0.85, 0.85)
            inner_top += 1.05

        tf_head = make_textbox(slide, left + 0.22, inner_top, card_w - 0.44, 0.58)
        add_formatted_runs(
            tf_head.paragraphs[0],
            card.get("heading", ""),
            font_name,
            19,
            palette,
            "text",
            base_bold=True,
        )

        divider_top = inner_top + 0.60
        div = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE,
            Inches(left + 0.22),
            Inches(divider_top),
            Inches(0.75),
            Inches(0.04),
        )
        div.fill.solid()
        div.fill.fore_color.rgb = hex_to_rgb(palette["accent"])
        div.line.fill.background()

        tf_body = make_textbox(
            slide,
            left + 0.22,
            divider_top + 0.16,
            card_w - 0.44,
            content_top + card_h - divider_top - 0.32,
        )
        p_body = tf_body.paragraphs[0]
        p_body.line_spacing = 1.3
        add_formatted_runs(p_body, card.get("body", ""), font_name, 15, palette, "muted")


def render_two_column_slide(
    slide: Any, spec: dict[str, Any], palette: dict[str, str], font_name: str, _: Path
) -> None:
    content_top = add_header_block(slide, spec, palette, font_name)
    col_w = 5.75
    col_h = 6.85 - content_top
    columns = [
        (0.75, spec.get("left_heading", "左欄"), spec.get("left_items", []), "accent"),
        (6.83, spec.get("right_heading", "右欄"), spec.get("right_items", []), "highlight"),
    ]

    for left, heading, items, accent_key in columns:
        add_rounded_card(slide, left, content_top, col_w, col_h, palette)
        header_bar = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE,
            Inches(left + 0.25),
            Inches(content_top + 0.22),
            Inches(col_w - 0.5),
            Inches(0.06),
        )
        header_bar.fill.solid()
        header_bar.fill.fore_color.rgb = hex_to_rgb(palette[accent_key])
        header_bar.line.fill.background()

        tf_h = make_textbox(slide, left + 0.25, content_top + 0.38, col_w - 0.5, 0.52)
        add_formatted_runs(
            tf_h.paragraphs[0], heading, font_name, 21, palette, "text", base_bold=True
        )

        body_h = col_h - 1.15
        size = fit_font_size(items, 16, 11, col_w - 0.5 - 0.25, body_h, 1.25, 11)
        tf_b = make_textbox(slide, left + 0.25, content_top + 0.98, col_w - 0.5, body_h)
        add_bullet_paragraphs(
            tf_b,
            items,
            "•",
            font_name,
            size,
            palette,
            1.25,
            11 * size / 16,
            bullet_color_key=accent_key,
        )


def render_stat_slide(
    slide: Any, spec: dict[str, Any], palette: dict[str, str], font_name: str, _: Path
) -> None:
    content_top = add_header_block(slide, spec, palette, font_name)
    stats = spec.get("stats", [])
    if not stats:
        return

    count = min(len(stats), 3)
    total_w = 11.833
    gap = 0.35
    card_w = (total_w - gap * (count - 1)) / count
    card_h = min(4.6, 6.75 - content_top)

    for idx, stat in enumerate(stats[:3]):
        left = 0.75 + idx * (card_w + gap)
        add_rounded_card(slide, left, content_top + 0.15, card_w, card_h, palette)

        tf_val = make_textbox(
            slide, left + 0.25, content_top + 0.55, card_w - 0.5, 1.3, anchor=MSO_ANCHOR.MIDDLE
        )
        p_val = tf_val.paragraphs[0]
        p_val.alignment = PP_ALIGN.CENTER
        add_formatted_runs(
            p_val, str(stat.get("value", "")), font_name, 50, palette, "highlight", base_bold=True
        )

        tf_lbl = make_textbox(slide, left + 0.25, content_top + 1.95, card_w - 0.5, 0.65)
        p_lbl = tf_lbl.paragraphs[0]
        p_lbl.alignment = PP_ALIGN.CENTER
        add_formatted_runs(
            p_lbl, str(stat.get("label", "")), font_name, 19, palette, "text", base_bold=True
        )

        detail = stat.get("detail")
        if detail:
            tf_det = make_textbox(
                slide, left + 0.28, content_top + 2.68, card_w - 0.56, card_h - 2.8
            )
            p_det = tf_det.paragraphs[0]
            p_det.alignment = PP_ALIGN.CENTER
            p_det.line_spacing = 1.25
            add_formatted_runs(p_det, str(detail), font_name, 15, palette, "muted")


def render_full_image_slide(
    slide: Any, spec: dict[str, Any], palette: dict[str, str], font_name: str, base_dir: Path
) -> None:
    img_path = resolve_asset_path(spec.get("image"), base_dir)
    if img_path and img_path.exists():
        stream = prepare_cover_image(img_path)
        slide.shapes.add_picture(
            stream, Inches(0), Inches(0), Inches(SLIDE_WIDTH_IN), Inches(SLIDE_HEIGHT_IN)
        )
    caption = spec.get("caption")
    if caption:
        bar = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(0), Inches(6.75), Inches(SLIDE_WIDTH_IN), Inches(0.75)
        )
        bar.fill.solid()
        bar.fill.fore_color.rgb = hex_to_rgb(palette["scrim"])
        bar.line.fill.background()
        set_shape_alpha(bar, 0.75)
        tf = make_textbox(slide, 0.75, 6.82, 11.8, 0.6, anchor=MSO_ANCHOR.MIDDLE)
        add_formatted_runs(tf.paragraphs[0], str(caption), font_name, 16, palette, "text")


def render_diagram_slide(
    slide: Any, spec: dict[str, Any], palette: dict[str, str], font_name: str, base_dir: Path
) -> None:
    """Header + one large diagram image (e.g. system architecture) + optional footnote."""
    content_top = add_header_block(slide, spec, palette, font_name)
    footnote = strip_note_prefix(spec["footnote"]) if spec.get("footnote") else None
    bottom = 6.90
    fn_size = 11
    fn_h = 0.0
    if footnote:
        fn_h = (
            estimate_height_in(f"註：{footnote}", fn_size, 11.833 - TEXTBOX_MARGIN_X_IN, 1.15)
            + TEXTBOX_MARGIN_Y_IN
        )
    img_h = bottom - content_top - (fn_h + 0.08 if footnote else 0)
    img_path = resolve_asset_path(spec.get("image"), base_dir)
    if img_path and img_path.exists():
        add_picture_fit(slide, img_path, 0.75, content_top, 11.833, img_h)
    if footnote:
        tf_fn = make_textbox(slide, 0.75, bottom - fn_h, 11.833, fn_h)
        p_fn = tf_fn.paragraphs[0]
        p_fn.line_spacing = 1.15
        add_formatted_runs(p_fn, f"註：{footnote}", font_name, fn_size, palette, "muted")
