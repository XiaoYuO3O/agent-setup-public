"""讀 deck.json，一頁一頁交給對應的版型。"""

from __future__ import annotations

import json
from pathlib import Path

from pptx import Presentation
from pptx.util import Inches

from .page import add_page_number, apply_background
from .slides_basic import (
    render_bullets_slide,
    render_cards_slide,
    render_diagram_slide,
    render_full_image_slide,
    render_section_slide,
    render_stat_slide,
    render_title_slide,
    render_two_column_slide,
)
from .slides_process import render_decision_summary_slide, render_process_caveat_slide
from .slides_report import (
    render_exec_summary_slide,
    render_table_analysis_slide,
    render_table_slide,
)
from .theme import DEFAULT_FONT, SLIDE_HEIGHT_IN, SLIDE_WIDTH_IN, resolve_theme

RENDERERS = {
    "title": render_title_slide,
    "section": render_section_slide,
    "bullets": render_bullets_slide,
    "content": render_bullets_slide,
    "cards": render_cards_slide,
    "two_column": render_two_column_slide,
    "compare": render_two_column_slide,
    "stat": render_stat_slide,
    "table": render_table_slide,
    "exec_summary": render_exec_summary_slide,
    "table_analysis": render_table_analysis_slide,
    "process_caveat": render_process_caveat_slide,
    "decision_summary": render_decision_summary_slide,
    "full_image": render_full_image_slide,
    "diagram": render_diagram_slide,
}


def build_presentation(spec_path: Path, output_path: Path) -> None:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    base_dir = spec_path.parent.resolve()
    palette = resolve_theme(spec)
    font_name = str(spec.get("font_family", DEFAULT_FONT))
    show_page_numbers = bool(spec.get("page_numbers", False))

    prs = Presentation()
    prs.slide_width = Inches(SLIDE_WIDTH_IN)
    prs.slide_height = Inches(SLIDE_HEIGHT_IN)
    blank_layout = prs.slide_layouts[6]

    slides_spec = spec.get("slides", [])
    if not slides_spec:
        raise ValueError("Deck spec must include at least one item in 'slides'.")

    total_slides = len(slides_spec)
    for idx, slide_spec in enumerate(slides_spec, start=1):
        layout_name = str(slide_spec.get("layout", "bullets")).lower()
        renderer = RENDERERS.get(layout_name)
        if renderer is None:
            raise ValueError(f"Slide {idx}: unsupported layout '{layout_name}'.")

        slide = prs.slides.add_slide(blank_layout)
        apply_background(slide, slide_spec, palette, base_dir)
        renderer(slide, slide_spec, palette, font_name, base_dir)

        if show_page_numbers and layout_name != "title":
            add_page_number(slide, idx, total_slides, palette, font_name)

        notes = slide_spec.get("notes")
        if notes:
            slide.notes_slide.notes_text_frame.text = str(notes)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(output_path))
    print(f"[OK] Built {total_slides} slides -> {output_path.resolve()}")
