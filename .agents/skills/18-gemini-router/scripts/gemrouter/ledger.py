"""花費帳本，放在專案外面。"""

from __future__ import annotations

import json
import os
import sys
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from .pricing import check_pricing_staleness, load_pricing_table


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
