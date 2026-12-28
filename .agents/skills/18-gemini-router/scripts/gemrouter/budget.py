"""預算上限。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

from .ledger import resolve_ledger_dir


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
