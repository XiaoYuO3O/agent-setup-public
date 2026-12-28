"""流程步驟和決策摘要的版型。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches

from .page import _add_callout_bar, add_header_block, add_rounded_card
from .text_box import add_bullet_paragraphs, add_formatted_runs, make_textbox
from .text_fit import (
    TEXTBOX_MARGIN_X_IN,
    TEXTBOX_MARGIN_Y_IN,
    estimate_height_in,
    estimate_lines,
    fit_font_size,
)
from .theme import hex_to_rgb


def _step_card(
    slide: Any,
    st: dict[str, Any],
    number: int,
    box: tuple[float, float, float, float],
    body_size: int,
    palette: dict[str, str],
    font_name: str,
) -> None:
    """畫一張步驟卡；box 是左、上、寬、高。"""
    left, content_top, card_w, steps_h = box
    add_rounded_card(slide, left, content_top, card_w, steps_h, palette)

    badge_num = str(st.get("step", number))
    circle = slide.shapes.add_shape(
        MSO_SHAPE.OVAL,
        Inches(left + 0.22),
        Inches(content_top + 0.22),
        Inches(0.46),
        Inches(0.46),
    )
    circle.fill.solid()
    circle.fill.fore_color.rgb = hex_to_rgb(palette["accent"])
    circle.line.fill.background()
    tf_num = circle.text_frame
    tf_num.vertical_anchor = MSO_ANCHOR.MIDDLE
    p_num = tf_num.paragraphs[0]
    p_num.alignment = PP_ALIGN.CENTER
    add_formatted_runs(
        p_num, badge_num, font_name, 15, palette, "table_header_text", base_bold=True
    )

    heading = st.get("heading", "")
    inner_w = card_w - 0.44 - TEXTBOX_MARGIN_X_IN
    head_size = 18
    while head_size > 15 and estimate_lines(heading, head_size, inner_w) > 1:
        head_size -= 1
    head_h = estimate_height_in(heading, head_size, inner_w) + TEXTBOX_MARGIN_Y_IN
    tf_h = make_textbox(slide, left + 0.22, content_top + 0.80, card_w - 0.44, head_h)
    add_formatted_runs(
        tf_h.paragraphs[0], heading, font_name, head_size, palette, "text", base_bold=True
    )

    body = st.get("body", "")
    body_top = content_top + 0.80 + max(head_h, 0.48) + 0.06
    body_h = content_top + steps_h - 0.14 - body_top
    tf_b = make_textbox(slide, left + 0.22, body_top, card_w - 0.44, body_h)
    p_b = tf_b.paragraphs[0]
    p_b.line_spacing = 1.3
    add_formatted_runs(p_b, body, font_name, body_size, palette, "muted")


def render_process_caveat_slide(
    slide: Any, spec: dict[str, Any], palette: dict[str, str], font_name: str, _: Path
) -> None:
    content_top = add_header_block(slide, spec, palette, font_name)
    steps = spec.get("steps", [])
    callout_text = spec.get("callout_text")
    max_steps_h = (5.75 - content_top) if callout_text else (6.80 - content_top)
    steps_h = max_steps_h
    callout_top = 5.95

    if steps:
        count = min(len(steps), 4)
        total_w = 11.833
        gap = 0.24
        card_w = (total_w - gap * (count - 1)) / count
        inner_w0 = card_w - 0.44 - TEXTBOX_MARGIN_X_IN
        avail_body = max_steps_h - 0.80 - 0.54 - 0.14
        # One body size for every card (largest that fits all), then shrink cards to the tallest content.
        body_size = min(
            fit_font_size([st.get("body", "")], 19, 11, card_w - 0.44, avail_body, 1.3)
            for st in steps[:4]
        )
        need = 0.0
        for st in steps[:4]:
            hh = max(
                estimate_height_in(st.get("heading", ""), 18, inner_w0) + TEXTBOX_MARGIN_Y_IN, 0.48
            )
            bh = (
                estimate_height_in(st.get("body", ""), body_size, inner_w0, 1.3)
                + TEXTBOX_MARGIN_Y_IN
            )
            need = max(need, 0.80 + hh + 0.06 + bh + 0.30)
        steps_h = min(max_steps_h, max(need, 3.0))
        callout_top = content_top + steps_h + 0.25
        for idx, st in enumerate(steps[:4]):
            left = 0.75 + idx * (card_w + gap)
            box = left, content_top, card_w, steps_h
            _step_card(slide, st, idx + 1, box, body_size, palette, font_name)

    if callout_text:
        _add_callout_bar(
            slide,
            0.75,
            callout_top,
            11.833,
            0.95,
            spec.get("callout_label", "提醒與限制"),
            str(callout_text),
            str(spec.get("callout_tone", "warn")),
            palette,
            font_name,
        )


def render_decision_summary_slide(
    slide: Any, spec: dict[str, Any], palette: dict[str, str], font_name: str, _: Path
) -> None:
    content_top = add_header_block(slide, spec, palette, font_name)
    col_w = 3.76
    gap = 0.275
    col_h = 6.85 - content_top

    panels = [
        (0.75, spec.get("conclusion_heading", "結論"), spec.get("conclusion_items", []), "pass"),
        (
            0.75 + col_w + gap,
            spec.get("limit_heading", "目前限制"),
            spec.get("limit_items", []),
            "warn",
        ),
        (
            0.75 + 2 * (col_w + gap),
            spec.get("decision_heading", "請決定與下一步"),
            spec.get("decision_items", []),
            "accent",
        ),
    ]

    for left, heading, items, tone_key in panels:
        add_rounded_card(slide, left, content_top, col_w, col_h, palette, border_key=tone_key)
        top_bar = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE,
            Inches(left + 0.2),
            Inches(content_top + 0.2),
            Inches(col_w - 0.4),
            Inches(0.06),
        )
        top_bar.fill.solid()
        top_bar.fill.fore_color.rgb = hex_to_rgb(palette[tone_key])
        top_bar.line.fill.background()

        tf_h = make_textbox(slide, left + 0.2, content_top + 0.34, col_w - 0.4, 0.48)
        add_formatted_runs(
            tf_h.paragraphs[0], heading, font_name, 19, palette, tone_key, base_bold=True
        )

        body_h = col_h - 1.04
        size = fit_font_size(items, 18, 10, col_w - 0.4 - 0.22, body_h, 1.25, 12)
        tf_b = make_textbox(slide, left + 0.2, content_top + 0.88, col_w - 0.4, body_h)
        add_bullet_paragraphs(
            tf_b,
            items,
            "•",
            font_name,
            size,
            palette,
            1.25,
            12 * size / 18,
            bullet_color_key=tone_key,
        )
