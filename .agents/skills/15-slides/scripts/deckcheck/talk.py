"""口頭報告模式：投影片只留重點，細節放備忘稿。"""

from __future__ import annotations

import re
from typing import Any

from .text import _strip_markup

# Talk mode (精簡投影片＋講稿): on-slide text budgets in visible characters.
# Calibrated on a deck the user approved (v7.4 professor briefing). Details belong in `notes`.
TALK_LIMITS = {
    "subtitle": 30,
    "footnote": 50,
    "callout_text": 40,
    "summary_items": 70,
    "conclusion_items": 32,
    "limit_items": 32,
    "decision_items": 32,
    "table_cell": 36,
    "table_cols": 5,
    "insights": 2,
    "insight_heading": 14,
    "insight_body": 40,
    "step_heading": 12,
    "step_body": 36,
    "kpi_label": 10,
    "kpi_detail": 14,
    "notes_min": 60,
}


# T7: the eyebrow tag names the topic only; "which feedback point this answers" lives in the talk script.
TAG_META_RE = re.compile(
    r"第\s*[0-9一二三四五六七八九十]+\s*點|老師細節|老師說|回應(?:老師|第)|審查意見"
)


def _check_talk_mode(prefix: str, layout: str, slide: dict[str, Any]) -> list[str]:
    """T1-T7: keep slides sparse and push the detail into speaker notes."""
    out: list[str] = []
    L = TALK_LIMITS

    def n(text: Any) -> int:
        return len(_strip_markup(str(text)))

    if layout not in ("title", "section", "full_image"):
        notes = slide.get("notes")
        if not isinstance(notes, str) or n(notes) < L["notes_min"]:
            out.append(
                f"T1: {prefix} 講者備忘稿 notes 少於 {L['notes_min']} 字；投影片拿掉的細節要寫進 notes。"
            )
    for key in ("subtitle", "footnote", "callout_text"):
        if slide.get(key) and n(slide[key]) > L[key]:
            out.append(f"T2: {prefix} {key} {n(slide[key])} 字 > {L[key]}；縮成一句或移到 notes。")
    for key in ("summary_items", "conclusion_items", "limit_items", "decision_items"):
        for i, item in enumerate(slide.get(key) or [], start=1):
            if n(item) > L[key]:
                out.append(
                    f"T3: {prefix} {key}[{i}] {n(item)} 字 > {L[key]}；只留結論，細節移到 notes。"
                )
    rows = slide.get("rows") or []
    if rows and not slide.get("dense_table"):
        if len(slide.get("headers") or []) > L["table_cols"]:
            out.append(
                f"T4: {prefix} 表格 {len(slide['headers'])} 欄 > {L['table_cols']}；拿掉次要欄位。"
            )
        for r, row in enumerate(rows, start=1):
            for c, cell in enumerate(row, start=1):
                if n(cell) > L["table_cell"]:
                    out.append(
                        f"T4: {prefix} 表格第 {r} 列第 {c} 欄 {n(cell)} 字 > {L['table_cell']}；只留數字或短詞（必須完整列出時設 dense_table: true）。"
                    )
    insights = slide.get("insights") or []
    if len(insights) > L["insights"]:
        out.append(f"T5: {prefix} 解讀卡 {len(insights)} 張 > {L['insights']}；只留最重要的。")
    for i, ins in enumerate(insights, start=1):
        if n(ins.get("heading", "")) > L["insight_heading"]:
            out.append(f"T5: {prefix} insights[{i}].heading 超過 {L['insight_heading']} 字。")
        if n(ins.get("body", "")) > L["insight_body"]:
            out.append(f"T5: {prefix} insights[{i}].body 超過 {L['insight_body']} 字。")
    for i, st in enumerate(slide.get("steps") or [], start=1):
        if n(st.get("heading", "")) > L["step_heading"]:
            out.append(f"T6: {prefix} steps[{i}].heading 超過 {L['step_heading']} 字。")
        if n(st.get("body", "")) > L["step_body"]:
            out.append(f"T6: {prefix} steps[{i}].body 超過 {L['step_body']} 字。")
    tag = slide.get("tag")
    if isinstance(tag, str) and TAG_META_RE.search(tag):
        out.append(
            f"T7: {prefix} tag「{tag}」含回饋對照標記；tag 只寫主題，對照寫在講稿 feedback_map。"
        )
    for i, k in enumerate(slide.get("kpis") or [], start=1):
        if n(k.get("label", "")) > L["kpi_label"]:
            out.append(f"T6: {prefix} kpis[{i}].label 超過 {L['kpi_label']} 字。")
        if n(k.get("detail", "")) > L["kpi_detail"]:
            out.append(f"T6: {prefix} kpis[{i}].detail 超過 {L['kpi_detail']} 字。")
    return out
