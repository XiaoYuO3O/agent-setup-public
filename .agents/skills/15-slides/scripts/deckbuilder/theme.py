"""投影片尺寸、字型、四套配色。"""

from __future__ import annotations

from typing import Any

from pptx.dml.color import RGBColor

SLIDE_WIDTH_IN = 13.333


SLIDE_HEIGHT_IN = 7.5


DEFAULT_FONT = "Noto Sans TC"


THEMES: dict[str, dict[str, str]] = {
    "sensebar-dark": {
        "bg": "#0F172A",
        "card_bg": "#1E293B",
        "card_border": "#334155",
        "text": "#F8FAFC",
        "muted": "#94A3B8",
        "accent": "#FB923C",
        "highlight": "#FACC15",
        "pass": "#4ADE80",
        "fail": "#F87171",
        "warn": "#FBBF24",
        "table_header": "#1E3A5F",
        "table_header_text": "#FFFFFF",
        "table_alt": "#162032",
        "table_highlight": "#1E293B",
        "callout_bg": "#1E293B",
        "scrim": "#090D16",
    },
    "clean-light": {
        "bg": "#F8FAFC",
        "card_bg": "#FFFFFF",
        "card_border": "#CBD5E1",
        "text": "#0F172A",
        "muted": "#475569",
        "accent": "#EA580C",
        "highlight": "#0284C7",
        "pass": "#15803D",
        "fail": "#B91C1C",
        "warn": "#C2410C",
        "table_header": "#1E3A8A",
        "table_header_text": "#FFFFFF",
        "table_alt": "#F1F5F9",
        "table_highlight": "#EFF6FF",
        "callout_bg": "#FFF7ED",
        "scrim": "#F8FAFC",
    },
    "exec-report": {
        "bg": "#FFFFFF",
        "card_bg": "#F8FAFC",
        "card_border": "#CBD5E1",
        "text": "#0F172A",
        "muted": "#475569",
        "accent": "#1E3A8A",
        "highlight": "#EA580C",
        "pass": "#15803D",
        "fail": "#B91C1C",
        "warn": "#C2410C",
        "table_header": "#1E3A8A",
        "table_header_text": "#FFFFFF",
        "table_alt": "#F8FAFC",
        "table_highlight": "#EFF6FF",
        "callout_bg": "#FFFBEB",
        "scrim": "#FFFFFF",
    },
    "ocean-tech": {
        "bg": "#0B132B",
        "card_bg": "#1C2541",
        "card_border": "#3A506B",
        "text": "#F1F5F9",
        "muted": "#93C5FD",
        "accent": "#38BDF8",
        "highlight": "#FBBF24",
        "pass": "#34D399",
        "fail": "#FB7185",
        "warn": "#FBBF24",
        "table_header": "#274060",
        "table_header_text": "#FFFFFF",
        "table_alt": "#141D35",
        "table_highlight": "#1E3352",
        "callout_bg": "#1C2541",
        "scrim": "#070D1F",
    },
}


def hex_to_rgb(hex_color: str) -> RGBColor:
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) != 6:
        raise ValueError(f"Invalid hex color: {hex_color}")
    return RGBColor(int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))


def resolve_theme(spec: dict[str, Any]) -> dict[str, str]:
    theme_name = spec.get("theme", "sensebar-dark")
    if theme_name not in THEMES:
        available = ", ".join(sorted(THEMES))
        raise ValueError(f"Unknown theme '{theme_name}'. Available: {available}")
    palette = dict(THEMES[theme_name])
    overrides = spec.get("colors", {})
    if isinstance(overrides, dict):
        palette.update({k: str(v) for k, v in overrides.items() if k in palette})
    return palette
