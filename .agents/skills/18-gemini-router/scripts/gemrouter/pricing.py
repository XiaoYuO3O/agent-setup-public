"""價目表和費用估算。"""

from __future__ import annotations

import json
import math
import re
from datetime import date
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

DEFAULT_PRICING_PATH = Path(__file__).resolve().parents[2] / "references" / "pricing_table.json"


CJK_CHAR_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af\uff00-\uffef]")


def load_pricing_table(path: Optional[Path] = None) -> Dict[str, Any]:
    """Load and validate pricing_table.json using UTF-8-SIG."""
    target = Path(path) if path is not None else DEFAULT_PRICING_PATH
    if not target.is_file():
        raise FileNotFoundError(f"找不到費率設定檔：{target}")
    data = json.loads(target.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or "models" not in data:
        raise ValueError(f"費率設定檔格式錯誤：{target}")
    return data


def check_pricing_staleness(
    pricing: Mapping[str, Any],
    today: Optional[date] = None,
) -> Dict[str, Any]:
    """Check whether pricing_table.json exceeds its stale_after_days threshold."""
    updated_raw = str(pricing.get("updated_at") or "").strip()
    stale_after = int(pricing.get("stale_after_days", 30))
    ref_today = today or date.today()
    if not updated_raw:
        return {
            "updated_at": "",
            "age_days": None,
            "stale_after_days": stale_after,
            "is_stale": True,
            "warning": "費率表缺少 updated_at 日期，請透過官方 gemini-api-docs MCP 核對並更新。",
        }
    updated_dt = date.fromisoformat(updated_raw)
    age_days = (ref_today - updated_dt).days
    is_stale = age_days > stale_after
    warning: Optional[str] = None
    if is_stale:
        warning = (
            f"費率表已超過 {stale_after} 天未校對（updated_at={updated_raw}，已過 {age_days} 天），"
            "請透過官方 gemini-api-docs MCP 核對最新價目。"
        )
    return {
        "updated_at": updated_raw,
        "age_days": age_days,
        "stale_after_days": stale_after,
        "is_stale": is_stale,
        "warning": warning,
    }


def estimate_tokens_offline(text: str) -> int:
    """Deterministically estimate token count offline (distinguishing CJK vs ASCII)."""
    if not text:
        return 0
    cjk_count = len(CJK_CHAR_RE.findall(text))
    other_count = len(text) - cjk_count
    est = math.ceil(cjk_count * 1.5) + math.ceil(other_count / 4.0)
    return max(1, est)


def calculate_cost_usd(
    pricing: Mapping[str, Any],
    model: str,
    billing_mode: str,
    input_tokens: int,
    output_tokens: int,
    thought_tokens: int = 0,
    cached_tokens: int = 0,
) -> float:
    """Calculate USD cost using model rates per 1M tokens."""
    models = pricing.get("models", {})
    if model not in models:
        raise ValueError(f"費率表未定義模型：{model}")
    tiers = models[model].get("pricing_per_1m_usd", {})
    if billing_mode not in tiers:
        raise ValueError(f"模型 {model} 不支援計費模式：{billing_mode}")
    rates = tiers[billing_mode]

    safe_in = max(0, int(input_tokens))
    safe_cached = min(safe_in, max(0, int(cached_tokens)))
    uncached_in = safe_in - safe_cached
    billable_out = max(0, int(output_tokens)) + max(0, int(thought_tokens))

    cost = (
        uncached_in * float(rates["input"])
        + safe_cached * float(rates.get("cached_input", 0.0))
        + billable_out * float(rates["output"])
    ) / 1_000_000.0
    return round(cost, 8)
