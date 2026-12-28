"""字幕和逐字稿的格式。"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Segment:
    start: float
    end: float
    text: str


def format_srt_ts(seconds: float) -> str:
    total_ms = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1_000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def format_readable_ts(seconds: float) -> str:
    total_s = max(0, int(seconds))
    hours, rem = divmod(total_s, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def format_duration_hms(seconds: float) -> str:
    total_s = max(0, int(round(seconds)))
    hours, rem = divmod(total_s, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def apply_opencc_if_needed(
    segments: list[Segment],
    detected_lang: str,
    requested_lang: str,
    disable_opencc: bool,
) -> tuple[list[Segment], str]:
    is_zh = (
        requested_lang.startswith("zh")
        or detected_lang.lower().startswith("zh")
        or detected_lang.lower() in {"chinese", "mandarin"}
    )
    if disable_opencc or not is_zh:
        return segments, "none"

    import opencc

    converter = opencc.OpenCC("s2twp")
    converted = [
        Segment(start=s.start, end=s.end, text=converter.convert(s.text)) for s in segments
    ]
    return converted, "s2twp"


def write_srt(segments: list[Segment], srt_path: Path) -> None:
    lines: list[str] = []
    for idx, seg in enumerate(segments, start=1):
        lines.append(str(idx))
        lines.append(f"{format_srt_ts(seg.start)} --> {format_srt_ts(seg.end)}")
        lines.append(seg.text)
        lines.append("")
    srt_path.write_text("\n".join(lines), encoding="utf-8")


def group_segments_for_md(
    segments: list[Segment], max_window: float = 50.0, pause_gap: float = 2.0
) -> list[tuple[float, str]]:
    if not segments:
        return []
    paragraphs: list[tuple[float, str]] = []
    buf_start = segments[0].start
    prev_end = segments[0].end
    buf_texts = [segments[0].text]

    for seg in segments[1:]:
        gap = seg.start - prev_end
        span = seg.end - buf_start
        if gap >= pause_gap or span >= max_window:
            paragraphs.append((buf_start, " ".join(buf_texts)))
            buf_start = seg.start
            buf_texts = [seg.text]
        else:
            buf_texts.append(seg.text)
        prev_end = seg.end

    paragraphs.append((buf_start, " ".join(buf_texts)))
    return paragraphs


def write_markdown(
    md_path: Path,
    src_path: Path,
    duration: float,
    backend_label: str,
    model_name: str,
    device_label: str,
    compute_label: str,
    detected_lang: str,
    opencc_mode: str,
    srt_path: Path,
    segments: list[Segment],
) -> None:
    now_str = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    paragraphs = group_segments_for_md(segments)
    lines = [
        f"# 逐字稿：{src_path.name}",
        "",
        "## 基本資訊",
        f"- **來源檔案**：`{src_path}`",
        f"- **總時長**：`{format_duration_hms(duration)}`",
        f"- **轉錄時間**：`{now_str}`",
        f"- **引擎與模型**：`{backend_label}` / `{model_name}`（`device={device_label}`, `compute={compute_label}`）",
        f"- **語言與繁化**：`lang={detected_lang}`, `opencc={opencc_mode}`",
        f"- **對應字幕檔**：`{srt_path.name}`",
        "",
        "## 逐字稿內容（供 Agent 掃描）",
        "",
    ]
    if not paragraphs:
        lines.append("*(未偵測到語音內容)*")
    else:
        for ts, para in paragraphs:
            lines.append(f"**[{format_readable_ts(ts)}]** {para}")
            lines.append("")
    md_path.write_text("\n".join(lines), encoding="utf-8")
