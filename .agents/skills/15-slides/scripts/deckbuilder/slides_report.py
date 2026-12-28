"""進度匯報的版型。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pptx.enum.text import MSO_ANCHOR

from .page import _add_callout_bar, add_header_block, add_rounded_card
from .table import _populate_table
from .text_box import add_bullet_paragraphs, add_formatted_runs, make_textbox
from .text_fit import (
    TEXTBOX_MARGIN_X_IN,
    TEXTBOX_MARGIN_Y_IN,
    estimate_height_in,
    estimate_lines,
    fit_font_size,
    strip_note_prefix,
    visible_text,
)


def render_table_slide(
    slide: Any, spec: dict[str, Any], palette: dict[str, str], font_name: str, _: Path
) -> None:
    content_top = add_header_block(slide, spec, palette, font_name)
    footnote = strip_note_prefix(spec["footnote"]) if spec.get("footnote") else None
    max_h = (6.0 - content_top) if footnote else (6.75 - content_top)
    hl_rows = {int(i) for i in spec.get("highlight_rows", [])}
    bottom_y = _populate_table(
        slide,
        0.75,
        content_top,
        11.833,
        max_h,
        spec.get("headers", []),
        spec.get("rows", []),
        hl_rows,
        palette,
        font_name,
    )
    if footnote:
        note_top = min(bottom_y + 0.16, 6.25)
        _add_callout_bar(
            slide,
            0.75,
            note_top,
            11.833,
            0.68,
            "補充說明",
            str(footnote),
            "accent",
            palette,
            font_name,
        )


def render_exec_summary_slide(
    slide: Any, spec: dict[str, Any], palette: dict[str, str], font_name: str, _: Path
) -> None:
    content_top = add_header_block(slide, spec, palette, font_name)
    kpis = spec.get("kpis", [])
    cur_top = content_top

    if kpis:
        count = min(len(kpis), 4)
        total_w = 11.833
        gap = 0.25
        card_w = (total_w - gap * (count - 1)) / count
        kpi_h = 2.05
        for idx, kpi in enumerate(kpis[:4]):
            left = 0.75 + idx * (card_w + gap)
            add_rounded_card(slide, left, cur_top, card_w, kpi_h, palette)

            tf_v = make_textbox(
                slide, left + 0.2, cur_top + 0.18, card_w - 0.4, 0.72, anchor=MSO_ANCHOR.MIDDLE
            )
            add_formatted_runs(
                tf_v.paragraphs[0],
                str(kpi.get("value", "")),
                font_name,
                34,
                palette,
                "highlight",
                base_bold=True,
            )

            inner_w = card_w - 0.4
            label = str(kpi.get("label", ""))
            # Prefer a one-line label: shrink to 12pt before allowing a wrap.
            label_size = 15
            while (
                label_size > 12
                and estimate_lines(label, label_size, inner_w - TEXTBOX_MARGIN_X_IN) > 1
            ):
                label_size -= 1
            label_h = (
                estimate_height_in(label, label_size, inner_w - TEXTBOX_MARGIN_X_IN)
                + TEXTBOX_MARGIN_Y_IN
            )
            label_top = cur_top + 0.92
            tf_l = make_textbox(slide, left + 0.2, label_top, inner_w, label_h)
            add_formatted_runs(
                tf_l.paragraphs[0], label, font_name, label_size, palette, "text", base_bold=True
            )

            detail = kpi.get("detail")
            if detail:
                detail_top = label_top + label_h + 0.04
                detail_h = cur_top + kpi_h - 0.10 - detail_top
                detail_size = fit_font_size([detail], 13, 11, inner_w, detail_h, 1.15)
                tf_d = make_textbox(slide, left + 0.2, detail_top, inner_w, detail_h)
                p_d = tf_d.paragraphs[0]
                p_d.line_spacing = 1.15
                add_formatted_runs(p_d, str(detail), font_name, detail_size, palette, "muted")
        cur_top += kpi_h + 0.25

    summary_items = spec.get("summary_items", [])
    if summary_items:
        box_h = 6.90 - cur_top
        add_rounded_card(
            slide, 0.75, cur_top, 11.833, box_h, palette, fill_key="callout_bg", border_key="accent"
        )
        heading = spec.get("summary_heading", "一句話重點結論")
        tf_h = make_textbox(slide, 1.0, cur_top + 0.14, 11.3, 0.42)
        add_formatted_runs(
            tf_h.paragraphs[0], heading, font_name, 17, palette, "accent", base_bold=True
        )

        body_h = box_h - 0.7
        size = fit_font_size(summary_items, 19, 11, 11.3 - 0.3, body_h, 1.25, 10)
        tf_b = make_textbox(slide, 1.0, cur_top + 0.58, 11.3, body_h)
        add_bullet_paragraphs(
            tf_b, summary_items, "▸", font_name, size, palette, 1.25, 10 * size / 19
        )


def _insight_card(
    slide: Any,
    ins: dict[str, Any],
    box: tuple[float, float, float, float],
    palette: dict[str, str],
    font_name: str,
) -> float:
    """畫一張重點卡；box 是左、上、寬、最多能用的高。回傳實際高度。"""
    right_left, top, right_w, ins_h = box
    tone = str(ins.get("tone", "accent"))
    border_key = (
        tone if tone in ("accent", "highlight", "pass", "fail", "warn", "muted") else "accent"
    )
    heading = ins.get("heading", "")
    body = ins.get("body", "")
    inner = right_w - 0.4
    head_size = fit_font_size([heading], 18, 14, inner, 0.80, 1.0)
    head_h = (
        estimate_height_in(heading, head_size, inner - TEXTBOX_MARGIN_X_IN) + TEXTBOX_MARGIN_Y_IN
    )
    fixed_h = 0.16 + (0.30 if ins.get("badge") else 0) + head_h + 0.06 + 0.16
    body_size = fit_font_size([body], 16, 11, inner, ins_h - fixed_h, 1.25)
    body_need = (
        estimate_height_in(body, body_size, inner - TEXTBOX_MARGIN_X_IN, 1.25) + TEXTBOX_MARGIN_Y_IN
    )
    # Card hugs its content (no tall empty boxes), but never exceeds its share of the column.
    card_h = min(ins_h, fixed_h + body_need + 0.10)
    add_rounded_card(slide, right_left, top, right_w, card_h, palette, border_key=border_key)

    cur_y = top + 0.16
    badge = ins.get("badge")
    if badge:
        tf_b = make_textbox(slide, right_left + 0.2, cur_y, right_w - 0.4, 0.30)
        add_formatted_runs(
            tf_b.paragraphs[0], str(badge), font_name, 12, palette, border_key, base_bold=True
        )
        cur_y += 0.30

    tf_h = make_textbox(slide, right_left + 0.2, cur_y, right_w - 0.4, head_h)
    add_formatted_runs(
        tf_h.paragraphs[0], heading, font_name, head_size, palette, "text", base_bold=True
    )
    cur_y += head_h + 0.06

    body_h = top + card_h - cur_y - 0.12
    tf_body = make_textbox(slide, right_left + 0.2, cur_y, right_w - 0.4, body_h)
    p_body = tf_body.paragraphs[0]
    p_body.line_spacing = 1.25
    add_formatted_runs(p_body, body, font_name, body_size, palette, "muted")
    return card_h


def render_table_analysis_slide(
    slide: Any, spec: dict[str, Any], palette: dict[str, str], font_name: str, _: Path
) -> None:
    content_top = add_header_block(slide, spec, palette, font_name)
    insights = spec.get("insights", [])
    ins_chars = sum(
        len(visible_text(f"{i.get('heading', '')}{i.get('body', '')}")) for i in insights[:3]
    )
    # Short takeaways get a narrower side column so the table can breathe.
    right_w = 3.60 if ins_chars <= 70 else 4.633
    right_left = 0.75 + 11.833 - right_w
    left_w = right_left - 0.75 - 0.35

    footnote = strip_note_prefix(spec["footnote"]) if spec.get("footnote") else None
    fn_size = 11
    fn_h = 0.0
    if footnote:
        fn_h = (
            estimate_height_in(f"註：{footnote}", fn_size, left_w - TEXTBOX_MARGIN_X_IN, 1.15)
            + TEXTBOX_MARGIN_Y_IN
        )
    content_bottom = 6.90
    max_table_h = (
        (content_bottom - content_top - fn_h - 0.12) if footnote else (content_bottom - content_top)
    )
    hl_rows = {int(i) for i in spec.get("highlight_rows", [])}
    bottom_y = _populate_table(
        slide,
        0.75,
        content_top,
        left_w,
        max_table_h,
        spec.get("headers", []),
        spec.get("rows", []),
        hl_rows,
        palette,
        font_name,
        header_size=14,
        cell_size=13,
    )
    if footnote:
        note_top = bottom_y + 0.12
        tf_fn = make_textbox(slide, 0.75, note_top, left_w, fn_h)
        p_fn = tf_fn.paragraphs[0]
        p_fn.line_spacing = 1.15
        add_formatted_runs(p_fn, f"註：{footnote}", font_name, fn_size, palette, "muted")

    n_ins = min(len(insights), 3)
    gap = 0.20
    ins_h = (content_bottom - content_top - gap * (n_ins - 1)) / max(n_ins, 1)
    top = content_top
    for ins in insights[:3]:
        box = right_left, top, right_w, ins_h
        top += _insight_card(slide, ins, box, palette, font_name) + gap
