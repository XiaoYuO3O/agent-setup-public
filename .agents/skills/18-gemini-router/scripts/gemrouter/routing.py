"""看任務挑模型和備援順序。"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Tuple

from .pricing import load_pricing_table

VALID_TASK_TYPES: Tuple[str, ...] = (
    "auto",
    "lite",
    "classify",
    "translate",
    "daily",
    "code",
    "reasoning",
    "deep_reasoning",
    "architecture",
)


VALID_URGENCIES: Tuple[str, ...] = ("realtime", "batch", "flex")


VALID_THINKING_LEVELS: Tuple[str, ...] = ("minimal", "medium", "high")


URGENCY_TO_BILLING_MODE: Dict[str, str] = {
    "realtime": "standard",
    "batch": "batch",
    "flex": "flex",
}


TASK_TYPE_TO_MODEL: Dict[str, str] = {
    "lite": "gemini-3.5-flash-lite",
    "classify": "gemini-3.5-flash-lite",
    "translate": "gemini-3.5-flash-lite",
    "daily": "gemini-4-hydrogen",
    "code": "gemini-4-hydrogen",
    "reasoning": "gemini-4-neon",
    "deep_reasoning": "gemini-4-carbon",
    "architecture": "gemini-4-carbon",
}


DEFAULT_FALLBACK_LADDER: Tuple[str, ...] = (
    "gemini-4-carbon",
    "gemini-4-neon",
    "gemini-4-hydrogen",
    "gemini-3.5-flash-lite",
)


DEEP_REASONING_KEYWORDS: Tuple[str, ...] = (
    "系統架構",
    "架構設計",
    "architecture",
    "system design",
    "數學證明",
    "formal proof",
    "深度推理",
    "deep reasoning",
    "演算法推導",
    "資安審計",
    "security audit",
    "multi-step proof",
)


REASONING_KEYWORDS: Tuple[str, ...] = (
    "推理",
    "reasoning",
    "重構",
    "refactor",
    "除錯",
    "debug",
    "根因分析",
    "root cause",
    "權衡",
    "trade-off",
    "比較分析",
    "benchmark",
    "設計規格",
)


LITE_KEYWORDS: Tuple[str, ...] = (
    "分類",
    "classify",
    "標籤",
    "tag",
    "摘要",
    "summarize",
    "summary",
    "翻譯",
    "translate",
    "json",
    "格式轉換",
    "提取",
    "extract",
    "簡短",
)


def _resolve_fallback_ladder(selected_model: str, pricing: Mapping[str, Any]) -> List[str]:
    base_ladder = list(pricing.get("default_fallback_ladder") or DEFAULT_FALLBACK_LADDER)
    if selected_model in base_ladder:
        return base_ladder[base_ladder.index(selected_model) :]
    return [selected_model] + [m for m in base_ladder if m != selected_model]


def route_task(
    prompt: str,
    *,
    task_type: str = "auto",
    model_override: Optional[str] = None,
    private: bool = False,
    urgency: str = "realtime",
    pricing: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Select Gemini model, billing mode, fallback ladder, and privacy flags via deterministic rules."""
    if not prompt or not prompt.strip():
        raise ValueError("提示詞（prompt）不可為空。")
    if task_type not in VALID_TASK_TYPES:
        raise ValueError(f"不支援的 task_type '{task_type}'，允許值：{VALID_TASK_TYPES}")
    if urgency not in VALID_URGENCIES:
        raise ValueError(f"不支援的 urgency '{urgency}'，允許值：{VALID_URGENCIES}")

    table = pricing if pricing is not None else load_pricing_table()
    models = table.get("models", {})
    billing_mode = URGENCY_TO_BILLING_MODE[urgency]

    if model_override:
        if model_override not in models:
            raise ValueError(f"未知模型 '{model_override}'，可用模型：{sorted(models)}")
        selected_model = model_override
        reason = "explicit_model_override"
    elif task_type != "auto":
        selected_model = TASK_TYPE_TO_MODEL[task_type]
        reason = f"task_type:{task_type}"
    else:
        low = prompt.lower()
        if any(kw in low for kw in DEEP_REASONING_KEYWORDS):
            selected_model = "gemini-4-carbon"
            reason = "auto_rule:deep_reasoning_keyword"
        elif any(kw in low for kw in REASONING_KEYWORDS):
            selected_model = "gemini-4-neon"
            reason = "auto_rule:reasoning_keyword"
        elif len(prompt) < 1500 and any(kw in low for kw in LITE_KEYWORDS):
            selected_model = "gemini-3.5-flash-lite"
            reason = "auto_rule:lite_keyword"
        else:
            selected_model = "gemini-4-hydrogen"
            reason = "auto_rule:default_daily"

    model_info = models[selected_model]
    fallback_ladder = _resolve_fallback_ladder(selected_model, table)
    allow_free_tier = (not private) and bool(model_info.get("free_tier_available", False))

    return {
        "selected_model": selected_model,
        "display_name": model_info.get("display_name", selected_model),
        "billing_mode": billing_mode,
        "urgency": urgency,
        "fallback_ladder": fallback_ladder,
        "reason": reason,
        "private": bool(private),
        "privacy_mode": "paid_no_training" if private else "standard",
        "allow_free_tier": allow_free_tier,
    }
