#!/usr/bin/env python3
"""Rule-first Gemini API model, privacy, budget, and cost-ledger router (Interactions API).

Pure Python 3.9+ stdlib for offline routing, token estimation, pricing staleness checks,
--dry-run previews, and --summary reporting. Lazy-imports `google.genai` only for live API calls.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

DEFAULT_PRICING_PATH = Path(__file__).resolve().parent.parent / "references" / "pricing_table.json"
DEFAULT_TIMEOUT_MS = 120_000
DEFAULT_EXPECTED_OUTPUT_TOKENS = 1024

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


def resolve_ledger_dir(override: Optional[Path | str] = None) -> Path:
    """Resolve the out-of-repo local ledger/config directory."""
    if override is not None and str(override).strip():
        return Path(str(override)).expanduser().resolve()
    env_dir = os.environ.get("GEMINI_ROUTER_DATA_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
        return (base / "gemini-router").resolve()
    xdg = os.environ.get("XDG_DATA_HOME", "").strip()
    base = Path(xdg).expanduser() if xdg else (Path.home() / ".local" / "share")
    return (base / "gemini-router").resolve()


def resolve_ledger_path(override: Optional[Path | str] = None) -> Path:
    """Resolve the JSONL ledger file path outside any Git repository."""
    return resolve_ledger_dir(override) / "ledger.jsonl"


def load_budget_config(
    pricing: Mapping[str, Any],
    *,
    ledger_dir: Optional[Path | str] = None,
    max_request_usd: Optional[float] = None,
    max_daily_usd: Optional[float] = None,
) -> Tuple[float, float]:
    """Load per-request and daily USD budget caps with optional local config.json overrides."""
    defaults = pricing.get("default_budget", {})
    req_cap = float(defaults.get("per_request_usd", 0.05))
    daily_cap = float(defaults.get("daily_usd", 0.50))

    cfg_path = resolve_ledger_dir(ledger_dir) / "config.json"
    if cfg_path.is_file():
        cfg = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
        if isinstance(cfg, dict):
            if cfg.get("per_request_usd") is not None:
                req_cap = float(cfg["per_request_usd"])
            if cfg.get("daily_usd") is not None:
                daily_cap = float(cfg["daily_usd"])

    if max_request_usd is not None:
        req_cap = float(max_request_usd)
    if max_daily_usd is not None:
        daily_cap = float(max_daily_usd)

    if req_cap < 0 or daily_cap < 0:
        raise ValueError("預算門檻不可為負數。")
    return req_cap, daily_cap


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


def resolve_api_key(
    *,
    private: bool,
    model_info: Mapping[str, Any],
    prefer_paid: bool = False,
    env: Optional[Mapping[str, str]] = None,
) -> Dict[str, Any]:
    """Resolve API key with reserved dual-key slots (paid vs free) and single-key fallback.

    Never returns GEMINI_FREE_API_KEY when private=True, prefer_paid=True, or free_tier_available=False.
    """
    source_env = os.environ if env is None else env
    require_paid = bool(private) or bool(prefer_paid) or (not bool(model_info.get("free_tier_available", False)))

    if not require_paid:
        free_val = (source_env.get("GEMINI_FREE_API_KEY") or "").strip()
        if free_val:
            return {
                "api_key": free_val,
                "key_tier": "free",
                "key_source": "GEMINI_FREE_API_KEY",
                "require_paid": False,
            }

    for env_name in ("GEMINI_PAID_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
        val = (source_env.get(env_name) or "").strip()
        if val:
            return {
                "api_key": val,
                "key_tier": "paid",
                "key_source": env_name,
                "require_paid": require_paid,
            }

    return {
        "api_key": None,
        "key_tier": "paid" if require_paid else "free",
        "key_source": None,
        "require_paid": require_paid,
    }


def check_budget(
    *,
    estimated_usd: float,
    today_spent_usd: float,
    max_request_usd: float,
    max_daily_usd: float,
) -> Dict[str, Any]:
    """Check whether estimated request or projected daily spending exceeds thresholds."""
    exceeds_request = estimated_usd > max_request_usd
    projected_daily = round(today_spent_usd + estimated_usd, 8)
    exceeds_daily = projected_daily > max_daily_usd
    reasons: List[str] = []
    if exceeds_request:
        reasons.append(f"單次預估花費 ${estimated_usd:.6f} 超過上限 ${max_request_usd:.2f} USD")
    if exceeds_daily:
        reasons.append(
            f"今日累計預估 ${projected_daily:.6f}（已花 ${today_spent_usd:.6f}）超過每日上限 ${max_daily_usd:.2f} USD"
        )
    return {
        "exceeded": exceeds_request or exceeds_daily,
        "exceeds_request": exceeds_request,
        "exceeds_daily": exceeds_daily,
        "estimated_usd": round(estimated_usd, 8),
        "today_spent_usd": round(today_spent_usd, 8),
        "projected_daily_usd": projected_daily,
        "max_request_usd": max_request_usd,
        "max_daily_usd": max_daily_usd,
        "reasons": reasons,
    }


def build_http_options(
    timeout_ms: int = DEFAULT_TIMEOUT_MS,
    api_version: str = "v1",
) -> Dict[str, Any]:
    """Build Interactions API http_options with single-attempt retry_options to prevent 503 stalls."""
    opts: Dict[str, Any] = {
        "timeout": int(timeout_ms),
        "retry_options": {"attempts": 1},
    }
    if api_version != "v1":
        opts["api_version"] = api_version
    return opts


def _extract_status_code(exc: Exception) -> Optional[int]:
    for attr in ("code", "status_code", "status"):
        val = getattr(exc, attr, None)
        if isinstance(val, int):
            return val
        if isinstance(val, str) and val.isdigit():
            return int(val)
    return None


def classify_api_error(exc: Exception) -> Tuple[bool, str]:
    """Classify an API exception into (should_fallback, reason_code)."""
    code = _extract_status_code(exc)
    msg = str(exc).lower()

    if code == 401 or any(
        tok in msg for tok in ("authentication", "unauthenticated", "api_key_invalid", "invalid api key")
    ):
        return False, "authentication_error"

    if code == 400:
        if "model_not_found" in msg:
            return True, "model_not_found"
        return False, "invalid_request"

    if code == 429:
        return True, "quota_or_rate_limit"
    if code == 402:
        return True, "tier_or_billing_required"
    if code == 403:
        return True, "permission_or_tier_denied"
    if code == 404:
        return True, "model_not_found"
    if code == 503:
        return True, "service_unavailable"
    if code == 504:
        return True, "deadline_exceeded"

    if any(tok in msg for tok in ("invalid_request", "invalid_argument", "parameter_unknown")):
        return False, "invalid_request"

    if any(
        tok in msg
        for tok in ("rate_limit_exceeded", "quota_exceeded", "too_many_requests", "resource_exhausted")
    ):
        return True, "quota_or_rate_limit"

    if "permission_denied" in msg:
        return True, "permission_or_tier_denied"

    if any(tok in msg for tok in ("payment_required", "billing", "paid tier")):
        return True, "tier_or_billing_required"

    if any(tok in msg for tok in ("model_not_found", "not_found")):
        return True, "model_not_found"

    if any(tok in msg for tok in ("service_unavailable", "overloaded", "unavailable")):
        return True, "service_unavailable"

    if "deadline_exceeded" in msg:
        return True, "deadline_exceeded"

    return False, "unexpected_error"


def append_ledger_entry(ledger_path: Path, entry: Mapping[str, Any]) -> None:
    """Append a single JSONL record to the out-of-repo ledger file."""
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(dict(entry), ensure_ascii=False) + "\n"
    with open(ledger_path, "a", encoding="utf-8") as fh:
        fh.write(line)


def load_ledger_entries(ledger_path: Path) -> List[Dict[str, Any]]:
    """Load all JSONL records from ledger_path; return empty list if absent."""
    if not ledger_path.is_file():
        return []
    entries: List[Dict[str, Any]] = []
    for raw in ledger_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        obj = json.loads(line)
        if isinstance(obj, dict):
            entries.append(obj)
    return entries


def get_daily_spend_usd(ledger_path: Path, target_date: Optional[str] = None) -> float:
    """Sum recorded USD spend for target_date (default: today local ISO date)."""
    day = target_date or date.today().isoformat()
    total = 0.0
    for item in load_ledger_entries(ledger_path):
        if str(item.get("date") or "") == day:
            total += float(item.get("cost_usd", 0.0))
    return round(total, 8)


def summarize_ledger(
    ledger_path: Path,
    *,
    pricing: Optional[Mapping[str, Any]] = None,
    today: Optional[date] = None,
) -> Dict[str, Any]:
    """Summarize out-of-repo ledger spend by day and model."""
    ref_today = today or date.today()
    today_iso = ref_today.isoformat()
    entries = load_ledger_entries(ledger_path)

    total_spent = 0.0
    today_spent = 0.0
    by_model: Dict[str, Dict[str, Any]] = {}
    for item in entries:
        cost = float(item.get("cost_usd", 0.0))
        model = str(item.get("model") or "unknown")
        total_spent += cost
        if str(item.get("date") or "") == today_iso:
            today_spent += cost
        bucket = by_model.setdefault(model, {"calls": 0, "cost_usd": 0.0})
        bucket["calls"] += 1
        bucket["cost_usd"] = round(bucket["cost_usd"] + cost, 8)

    table = pricing if pricing is not None else load_pricing_table()
    staleness = check_pricing_staleness(table, today=ref_today)
    return {
        "status": "summary",
        "ledger_path": str(ledger_path),
        "today": today_iso,
        "total_calls": len(entries),
        "today_spent_usd": round(today_spent, 8),
        "total_spent_usd": round(total_spent, 8),
        "by_model": by_model,
        "pricing_staleness": staleness,
    }


def _extract_output_text(interaction: Any) -> str:
    direct = getattr(interaction, "output_text", None)
    if isinstance(direct, str) and direct:
        return direct
    chunks: List[str] = []
    for step in getattr(interaction, "steps", None) or []:
        if getattr(step, "type", None) != "model_output":
            continue
        for block in getattr(step, "content", None) or []:
            text = getattr(block, "text", None)
            if isinstance(text, str) and text:
                chunks.append(text)
    return "".join(chunks)


def _extract_usage_counts(interaction: Any, fallback_input_tokens: int) -> Dict[str, int]:
    usage = getattr(interaction, "usage", None)
    if usage is None:
        return {
            "total_input_tokens": fallback_input_tokens,
            "total_cached_tokens": 0,
            "total_output_tokens": 0,
            "total_thought_tokens": 0,
            "total_tokens": fallback_input_tokens,
        }
    total_in = int(getattr(usage, "total_input_tokens", None) or fallback_input_tokens)
    total_cached = int(getattr(usage, "total_cached_tokens", None) or 0)
    total_out = int(getattr(usage, "total_output_tokens", None) or 0)
    total_thought = int(getattr(usage, "total_thought_tokens", None) or 0)
    total_all = int(
        getattr(usage, "total_tokens", None) or (total_in + total_out + total_thought)
    )
    return {
        "total_input_tokens": total_in,
        "total_cached_tokens": total_cached,
        "total_output_tokens": total_out,
        "total_thought_tokens": total_thought,
        "total_tokens": total_all,
    }


def _default_client_factory(api_key: str) -> Callable[[int], Any]:
    from google import genai  # type: ignore[import-not-found]

    def _create(timeout_ms: int) -> Any:
        return genai.Client(api_key=api_key, http_options=build_http_options(timeout_ms=timeout_ms))

    return _create


def _count_input_tokens(
    *,
    prompt: str,
    system_instruction: Optional[str],
    model: str,
    client: Optional[Any],
) -> Tuple[int, str]:
    full_text = f"{system_instruction}\n{prompt}" if system_instruction else prompt
    if client is not None:
        try:
            models_api = getattr(client, "models", None)
            if models_api is not None and hasattr(models_api, "count_tokens"):
                resp = models_api.count_tokens(model=model, contents=full_text)
                total = getattr(resp, "total_tokens", None)
                if isinstance(total, int) and total >= 0:
                    return total, "api_count_tokens"
        except Exception:
            pass
    return estimate_tokens_offline(full_text), "offline_estimate"


def call_with_fallback(
    *,
    prompt: str,
    task_type: str = "auto",
    model_override: Optional[str] = None,
    private: bool = False,
    prefer_paid: bool = False,
    urgency: str = "realtime",
    expected_output_tokens: int = DEFAULT_EXPECTED_OUTPUT_TOKENS,
    system_instruction: Optional[str] = None,
    thinking_level: Optional[str] = None,
    previous_interaction_id: Optional[str] = None,
    max_request_usd: Optional[float] = None,
    max_daily_usd: Optional[float] = None,
    confirm_budget: bool = False,
    timeout_ms: int = DEFAULT_TIMEOUT_MS,
    pricing: Optional[Mapping[str, Any]] = None,
    ledger_path: Optional[Path] = None,
    client_factory: Optional[Callable[[int], Any]] = None,
    env: Optional[Mapping[str, str]] = None,
    today: Optional[date] = None,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Route a prompt, check budget, and execute Interactions API with single-attempt model fallback."""
    if thinking_level is not None and thinking_level not in VALID_THINKING_LEVELS:
        raise ValueError(f"不支援的 thinking_level '{thinking_level}'，允許值：{VALID_THINKING_LEVELS}")

    table = pricing if pricing is not None else load_pricing_table()
    ref_today = today or date.today()
    today_iso = ref_today.isoformat()
    staleness = check_pricing_staleness(table, today=ref_today)
    route = route_task(
        prompt,
        task_type=task_type,
        model_override=model_override,
        private=private,
        urgency=urgency,
        pricing=table,
    )
    selected_model = route["selected_model"]
    model_info = table["models"][selected_model]
    key_info = resolve_api_key(
        private=private,
        model_info=model_info,
        prefer_paid=prefer_paid,
        env=env,
    )

    target_ledger = ledger_path if ledger_path is not None else resolve_ledger_path()
    req_cap, daily_cap = load_budget_config(
        table,
        ledger_dir=target_ledger.parent,
        max_request_usd=max_request_usd,
        max_daily_usd=max_daily_usd,
    )
    today_spent = get_daily_spend_usd(target_ledger, target_date=today_iso)

    client: Optional[Any] = None
    if not dry_run:
        if client_factory is not None:
            client = client_factory(timeout_ms)
        else:
            if not key_info["api_key"]:
                return {
                    "status": "missing_api_key",
                    "exit_code": 2,
                    "route": route,
                    "key_tier": key_info["key_tier"],
                    "key_source": None,
                    "pricing_staleness": staleness,
                    "error": (
                        "未偵測到可用的付費/免費 Gemini API 金鑰環境變數"
                        "（GEMINI_PAID_API_KEY / GEMINI_FREE_API_KEY / GEMINI_API_KEY / GOOGLE_API_KEY）。"
                    ),
                }
            client = _default_client_factory(str(key_info["api_key"]))(timeout_ms)

    est_in_tokens, count_source = _count_input_tokens(
        prompt=prompt,
        system_instruction=system_instruction,
        model=selected_model,
        client=client,
    )
    est_cost = calculate_cost_usd(
        table,
        selected_model,
        route["billing_mode"],
        input_tokens=est_in_tokens,
        output_tokens=expected_output_tokens,
    )
    budget = check_budget(
        estimated_usd=est_cost,
        today_spent_usd=today_spent,
        max_request_usd=req_cap,
        max_daily_usd=daily_cap,
    )

    key_meta = {
        "key_tier": key_info["key_tier"],
        "key_source": key_info["key_source"],
        "require_paid": key_info["require_paid"],
    }

    if dry_run:
        return {
            "status": "dry_run",
            "exit_code": 0,
            "api": "interactions",
            "route": route,
            "key_policy": key_meta,
            "estimated_input_tokens": est_in_tokens,
            "expected_output_tokens": expected_output_tokens,
            "token_count_source": count_source,
            "estimated_cost_usd": est_cost,
            "budget": budget,
            "http_options": build_http_options(timeout_ms=timeout_ms),
            "ledger_path": str(target_ledger),
            "pricing_staleness": staleness,
        }

    if budget["exceeded"] and not confirm_budget:
        return {
            "status": "budget_confirmation_required",
            "exit_code": 3,
            "route": route,
            "key_policy": key_meta,
            "estimated_input_tokens": est_in_tokens,
            "expected_output_tokens": expected_output_tokens,
            "token_count_source": count_source,
            "estimated_cost_usd": est_cost,
            "budget": budget,
            "pricing_staleness": staleness,
            "attempts": [],
        }

    attempts: List[Dict[str, Any]] = []
    for model in route["fallback_ladder"]:
        cur_client = client_factory(timeout_ms) if (client_factory is not None and attempts) else client
        if cur_client is None:
            cur_client = _default_client_factory(str(key_info["api_key"]))(timeout_ms)

        params: Dict[str, Any] = {
            "model": model,
            "input": prompt,
        }
        if system_instruction:
            params["system_instruction"] = system_instruction
        if previous_interaction_id:
            params["previous_interaction_id"] = previous_interaction_id
        if thinking_level is not None:
            params["generation_config"] = {"thinking_level": thinking_level}

        try:
            interaction = cur_client.interactions.create(**params)
            output_text = _extract_output_text(interaction)
            usage = _extract_usage_counts(interaction, est_in_tokens)
            actual_cost = calculate_cost_usd(
                table,
                model,
                route["billing_mode"],
                input_tokens=usage["total_input_tokens"],
                output_tokens=usage["total_output_tokens"],
                thought_tokens=usage["total_thought_tokens"],
                cached_tokens=usage["total_cached_tokens"],
            )
            downgraded = bool(attempts) or (model != selected_model)
            interaction_id = getattr(interaction, "id", None)

            entry = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "date": today_iso,
                "requested_model": selected_model,
                "model": model,
                "billing_mode": route["billing_mode"],
                "private": bool(private),
                "key_tier": key_info["key_tier"],
                "downgraded": downgraded,
                "interaction_id": interaction_id,
                "usage": usage,
                "cost_usd": actual_cost,
                "prompt_preview": "[REDACTED:PRIVATE]" if private else prompt[:80],
            }
            append_ledger_entry(target_ledger, entry)

            return {
                "status": "ok",
                "exit_code": 0,
                "selected_model": model,
                "requested_model": selected_model,
                "downgraded": downgraded,
                "route": route,
                "key_policy": key_meta,
                "usage": usage,
                "cost_usd": actual_cost,
                "interaction_id": interaction_id,
                "output_text": output_text,
                "attempts": attempts,
                "ledger_path": str(target_ledger),
                "pricing_staleness": staleness,
            }
        except Exception as exc:
            should_fallback, reason = classify_api_error(exc)
            attempts.append(
                {
                    "model": model,
                    "reason": reason,
                    "fallback": should_fallback,
                    "error": str(exc),
                }
            )
            if not should_fallback:
                return {
                    "status": "error",
                    "exit_code": 1,
                    "fatal": True,
                    "route": route,
                    "attempts": attempts,
                    "pricing_staleness": staleness,
                }

    return {
        "status": "exhausted",
        "exit_code": 1,
        "fatal": False,
        "route": route,
        "attempts": attempts,
        "pricing_staleness": staleness,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Gemini API Rule-first 模型與費率路由器（Interactions API）。"
    )
    parser.add_argument("--prompt", help="輸入提示詞")
    parser.add_argument("--prompt-file", help="從 UTF-8 檔案讀取提示詞")
    parser.add_argument("--task-type", default="auto", choices=VALID_TASK_TYPES, help="任務分類（預設 auto）")
    parser.add_argument("--model", dest="model_override", help="手動指定模型 ID")
    parser.add_argument("--private", action="store_true", help="私密資料標記（強制付費級無訓練路線）")
    parser.add_argument("--prefer-paid", action="store_true", help="優先使用付費 API 金鑰")
    parser.add_argument("--urgency", default="realtime", choices=VALID_URGENCIES, help="急迫度（預設 realtime）")
    parser.add_argument(
        "--expected-output-tokens",
        type=int,
        default=DEFAULT_EXPECTED_OUTPUT_TOKENS,
        help=f"呼叫前預算預估輸出 token 數（預設 {DEFAULT_EXPECTED_OUTPUT_TOKENS}）",
    )
    parser.add_argument("--system-instruction", help="系統提示詞")
    parser.add_argument("--thinking-level", choices=VALID_THINKING_LEVELS, help="思考等級（minimal/medium/high）")
    parser.add_argument("--previous-interaction-id", help="延續前次 Interaction ID")
    parser.add_argument("--max-request-usd", type=float, default=None, help="覆寫單次預算門檻（USD）")
    parser.add_argument("--max-daily-usd", type=float, default=None, help="覆寫每日預算門檻（USD）")
    parser.add_argument("--confirm-budget", action="store_true", help="已獲人類確認，允許超過預算門檻繼續執行")
    parser.add_argument(
        "--timeout-ms",
        type=int,
        default=DEFAULT_TIMEOUT_MS,
        help=f"單一模型請求逾時毫秒數（預設 {DEFAULT_TIMEOUT_MS}）",
    )
    parser.add_argument("--pricing-file", help="自訂 pricing_table.json 路徑")
    parser.add_argument("--ledger-dir", help="覆寫專案外帳本與設定目錄")
    parser.add_argument("--dry-run", action="store_true", help="離線預覽路由、費率、預算與 http_options")
    parser.add_argument("--summary", action="store_true", help="檢視專案外本機帳本累計花費")
    parser.add_argument("--json", action="store_true", help="以 JSON 格式輸出結果")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        pricing = load_pricing_table(Path(args.pricing_file) if args.pricing_file else None)
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        print(f"費率表錯誤：{exc}", file=sys.stderr)
        return 2

    ledger_path = resolve_ledger_path(args.ledger_dir)

    if args.summary:
        summary = summarize_ledger(ledger_path, pricing=pricing)
        if args.json:
            print(json.dumps(summary, ensure_ascii=False, indent=2))
        else:
            print(
                f"[SUMMARY] 今日({summary['today']}) ${summary['today_spent_usd']:.6f} USD | "
                f"累計({summary['total_calls']} 筆) ${summary['total_spent_usd']:.6f} USD | "
                f"帳本：{summary['ledger_path']}"
            )
            if summary["pricing_staleness"]["warning"]:
                print(f"[WARN] {summary['pricing_staleness']['warning']}", file=sys.stderr)
        return 0

    prompt = args.prompt
    if args.prompt_file:
        prompt = Path(args.prompt_file).read_text(encoding="utf-8").strip()
    if not prompt or not prompt.strip():
        print("錯誤：請提供 --prompt 或 --prompt-file（或改用 --summary）。", file=sys.stderr)
        return 2

    try:
        result = call_with_fallback(
            prompt=prompt,
            task_type=args.task_type,
            model_override=args.model_override,
            private=args.private,
            prefer_paid=args.prefer_paid,
            urgency=args.urgency,
            expected_output_tokens=args.expected_output_tokens,
            system_instruction=args.system_instruction,
            thinking_level=args.thinking_level,
            previous_interaction_id=args.previous_interaction_id,
            max_request_usd=args.max_request_usd,
            max_daily_usd=args.max_daily_usd,
            confirm_budget=args.confirm_budget,
            timeout_ms=args.timeout_ms,
            pricing=pricing,
            ledger_path=ledger_path,
            dry_run=args.dry_run,
        )
    except ImportError:
        print(
            '錯誤：缺少 google-genai 套件，請改用：uv run --with "google-genai>=3.8.0" python <skill_dir>/scripts/gemini_router.py ...',
            file=sys.stderr,
        )
        return 2
    except (ValueError, FileNotFoundError) as exc:
        print(f"參數錯誤：{exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        staleness = result.get("pricing_staleness", {})
        if staleness.get("warning"):
            print(f"[WARN] {staleness['warning']}", file=sys.stderr)
        status = result["status"]
        if status == "dry_run":
            r = result["route"]
            print(
                f"[DRY-RUN] model={r['selected_model']} mode={r['billing_mode']} "
                f"private={r['private']} est_in={result['estimated_input_tokens']} "
                f"est_cost=${result['estimated_cost_usd']:.6f} ladder={r['fallback_ladder']}"
            )
        elif status == "budget_confirmation_required":
            print(
                "[BUDGET_STOP] 超出預算門檻：" + "；".join(result["budget"]["reasons"]) +
                "（確認後請補上 --confirm-budget）",
                file=sys.stderr,
            )
        elif status == "ok":
            print(
                f"[OK] model={result['selected_model']} downgraded={result['downgraded']} "
                f"cost=${result['cost_usd']:.6f} USD"
            )
            if result.get("output_text"):
                print(result["output_text"])
        else:
            print(f"[FAIL] status={status} detail={result.get('error') or result.get('attempts')}", file=sys.stderr)

    return int(result.get("exit_code", 1))


if __name__ == "__main__":
    raise SystemExit(main())
