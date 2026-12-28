"""算出全貌圖（SVG）。一個圓點一份文件，同色同一個主題，灰色是舊的。不寫檔。"""

from __future__ import annotations

import math
from pathlib import Path

from .config import Config
from .topics import Topic, parse_map

WIDTH, HEIGHT = 1500, 1080
CENTER = (750, 540)
MAX_DOTS = 40  # 一個主題最多畫這麼多點，其餘寫數字
GRAY = "#8a8a8a"
COLORS = (
    "#7348d6",
    "#d9822b",
    "#c0392b",
    "#2b6cb0",
    "#b83280",
    "#1f8a70",
    "#5b7083",
    "#8e6c1f",
    "#c2571a",
    "#3b7a2a",
    "#4a4a4a",
)
FONT = "Microsoft JhengHei, PingFang TC, Noto Sans TC, sans-serif"
OUTLINE = 'stroke="#fff" stroke-width="5" paint-order="stroke"'

Point = tuple  # (x, y)


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;")


def _line(a: Point, b: Point, color: str, width: float) -> str:
    ends = f'x1="{a[0]:.0f}" y1="{a[1]:.0f}" x2="{b[0]:.0f}" y2="{b[1]:.0f}"'
    return f'<line {ends} stroke="{color}" stroke-width="{width}"/>'


def _places(topics: list[Topic]) -> dict[str, Point]:
    places = {}
    for index, topic in enumerate(topics):
        angle = 2 * math.pi * index / len(topics) - math.pi / 2
        x, y = CENTER[0] + 545 * math.cos(angle), CENTER[1] + 385 * math.sin(angle)
        places[topic.name] = (x, y)
    return places


def _topic(topic: Topic, at: Point, color: str) -> tuple[list[str], list[str]]:
    x, y = at
    under, over = [_line(CENTER, at, "#a8a8a8", 2)], []
    shown = topic.docs[:MAX_DOTS]
    for index, doc in enumerate(shown):
        angle = 2 * math.pi * index / len(shown) + 0.3
        radius = 92 if index % 2 else 70
        dot = (x + radius * math.cos(angle) * 1.2, y + radius * math.sin(angle) * 0.9)
        fill = "#bdbdbd" if doc.order == "舊" else color
        under.append(_line(at, dot, "#dedede", 1))
        over.append(
            f'<circle cx="{dot[0]:.0f}" cy="{dot[1]:.0f}" r="6" fill="{fill}">'
            f"<title>{_escape(doc.label)}</title></circle>"
        )
    more = f"（{len(topic.docs)}）" if len(topic.docs) > len(shown) else ""
    over.append(
        f'<circle cx="{x:.0f}" cy="{y:.0f}" r="15" fill="{color}"/>'
        f'<text x="{x:.0f}" y="{y + 36:.0f}" text-anchor="middle" font-size="20" '
        f'font-weight="700" fill="#222" {OUTLINE}>{_escape(topic.name)}{more}</text>'
    )
    return under, over


def picture(root: Path, cfg: Config) -> str:
    """畫全貌圖。

    Args:
        root: 專案資料夾。
        cfg: 專案設定。

    Returns:
        SVG 的內容。
    """
    topics = parse_map(root, cfg)
    places = _places(topics)
    pairs = {tuple(sorted((t.name, near))) for t in topics for near in t.near if near in places}
    under = [_line(places[a], places[b], "#ddd5f5", 1.5) for a, b in sorted(pairs)]
    over: list[str] = []
    for index, topic in enumerate(topics):
        alive = any(d.order != "舊" for d in topic.docs)
        color = COLORS[index % len(COLORS)] if alive else GRAY
        below, above = _topic(topic, places[topic.name], color)
        under += below
        over += above
    count, (x, y) = sum(len(t.docs) for t in topics), CENTER
    return "\n".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" '
            f'font-family="{FONT}">',
            f'<rect width="{WIDTH}" height="{HEIGHT}" fill="#fff"/>',
            *under,
            *over,
            f'<circle cx="{x}" cy="{y}" r="24" fill="#333"/>',
            f'<text x="{x}" y="{y + 50}" text-anchor="middle" font-size="22" '
            f'font-weight="700" fill="#222" {OUTLINE}>{_escape(cfg.name)}</text>',
            f'<text x="20" y="32" font-size="18" fill="#555">{len(topics)} 個主題、{count} 份文件。'
            "圓點是文件，同色同主題，灰色是舊的；紫線是主題之間的連結</text>",
            "</svg>",
            "",
        ]
    )
