"""文字框、項目符號和醒目標記。"""

from __future__ import annotations

import re
from typing import Any

from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt

from .theme import hex_to_rgb

MARKUP_PATTERN = re.compile(
    r"(\*\*.*?\*\*|==.*?==|\[PASS\].*?\[/PASS\]|\[FAIL\].*?\[/FAIL\]|\[WARN\].*?\[/WARN\])"
)


def set_hanging_bullet(
    paragraph: Any, char: str, indent_in: float, color_hex: str | None = None
) -> None:
    """Native PowerPoint bullet with hanging indent so wrapped lines align with the first text character."""
    pPr = paragraph._p.get_or_add_pPr()
    emu = int(Inches(indent_in))
    pPr.set("marL", str(emu))
    pPr.set("indent", str(-emu))
    for tag in ("a:buClr", "a:buFont", "a:buNone", "a:buChar", "a:buAutoNum"):
        for old in pPr.findall(qn(tag)):
            pPr.remove(old)
    if color_hex:
        bu_clr = OxmlElement("a:buClr")
        srgb = OxmlElement("a:srgbClr")
        srgb.set("val", color_hex.lstrip("#").upper())
        bu_clr.append(srgb)
        pPr.append(bu_clr)
    bu_char = OxmlElement("a:buChar")
    bu_char.set("char", char)
    pPr.append(bu_char)


def add_bullet_paragraphs(
    tf: Any,
    items: list[Any],
    bullet: str,
    font_name: str,
    font_size: int,
    palette: dict[str, str],
    line_spacing: float,
    space_after_pt: float,
    base_color_key: str = "text",
    bullet_color_key: str = "accent",
) -> None:
    indent_in = max(0.22, font_size * 1.25 / 72.0)
    for idx, item in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after_pt)
        p.line_spacing = line_spacing
        add_formatted_runs(p, str(item), font_name, font_size, palette, base_color_key)
        set_hanging_bullet(p, bullet, indent_in, palette.get(bullet_color_key))


def _parse_token(
    token: str, palette: dict[str, str], base_rgb: RGBColor, base_bold: bool
) -> tuple[str, RGBColor, bool]:
    if token.startswith("**") and token.endswith("**") and len(token) > 4:
        return token[2:-2], hex_to_rgb(palette["accent"]), True
    if token.startswith("==") and token.endswith("==") and len(token) > 4:
        return token[2:-2], hex_to_rgb(palette["highlight"]), True
    if token.startswith("[PASS]") and token.endswith("[/PASS]"):
        return token[6:-7], hex_to_rgb(palette["pass"]), True
    if token.startswith("[FAIL]") and token.endswith("[/FAIL]"):
        return token[6:-7], hex_to_rgb(palette["fail"]), True
    if token.startswith("[WARN]") and token.endswith("[/WARN]"):
        return token[6:-7], hex_to_rgb(palette["warn"]), True
    return token, base_rgb, base_bold


def add_formatted_runs(
    paragraph: Any,
    text: str,
    font_name: str,
    font_size: int,
    palette: dict[str, str],
    base_color_key: str = "text",
    base_bold: bool = False,
) -> None:
    """Parse **accent**, ==highlight==, and [PASS/FAIL/WARN] markers into styled PowerPoint runs."""
    base_rgb = hex_to_rgb(palette[base_color_key])
    tokens = MARKUP_PATTERN.split(str(text))
    wrote_any = False
    for token in tokens:
        if not token:
            continue
        content, color, bold = _parse_token(token, palette, base_rgb, base_bold)
        run = paragraph.add_run()
        run.text = content
        run.font.name = font_name
        run.font.size = Pt(font_size)
        run.font.bold = bold
        run.font.color.rgb = color
        wrote_any = True

    if not wrote_any:
        run = paragraph.add_run()
        run.text = ""


def make_textbox(
    slide: Any,
    left: float,
    top: float,
    width: float,
    height: float,
    anchor: MSO_ANCHOR = MSO_ANCHOR.TOP,
) -> Any:
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = Inches(0.05)
    tf.margin_right = Inches(0.05)
    tf.margin_top = Inches(0.03)
    tf.margin_bottom = Inches(0.03)
    return tf
