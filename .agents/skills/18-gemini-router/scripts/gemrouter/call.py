"""送出請求；失敗時照順序換下一個模型。"""

from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

from .api import (
    DEFAULT_TIMEOUT_MS,
    _count_input_tokens,
    _default_client_factory,
    _extract_output_text,
    _extract_usage_counts,
    build_http_options,
    classify_api_error,
)
from .budget import check_budget, load_budget_config
from .keys import resolve_api_key
from .ledger import append_ledger_entry, get_daily_spend_usd, resolve_ledger_path
from .pricing import calculate_cost_usd, check_pricing_staleness, load_pricing_table
from .routing import VALID_THINKING_LEVELS, route_task

DEFAULT_EXPECTED_OUTPUT_TOKENS = 1024
NO_KEY = (
    "未偵測到可用的付費/免費 Gemini API 金鑰環境變數"
    "（GEMINI_PAID_API_KEY / GEMINI_FREE_API_KEY / GEMINI_API_KEY / GOOGLE_API_KEY）。"
)


class _Plan:
    """送出前就決定好的事：走哪個模型、用哪把金鑰、大概多少錢。"""

    def __init__(
        self, table: Mapping[str, Any], route: Dict[str, Any], key: Dict[str, Any]
    ) -> None:
        self.table, self.route, self.key = table, route, key
        self.staleness: Dict[str, Any] = {}
        self.today_iso = ""
        self.ledger = Path()
        self.estimate: Dict[str, Any] = {}

    def result(self, status: str, exit_code: int, **more: Any) -> Dict[str, Any]:
        """每一種結果都帶著的欄位。"""
        shared = {"route": self.route, "pricing_staleness": self.staleness}
        return {"status": status, "exit_code": exit_code, **shared, **more}

    @property
    def key_policy(self) -> Dict[str, Any]:
        """用了哪一種金鑰；不含金鑰本身。"""
        return {name: self.key[name] for name in ("key_tier", "key_source", "require_paid")}


def _estimate(
    plan: _Plan,
    prompt: str,
    system_instruction: Optional[str],
    expected_output_tokens: int,
    client: Optional[Any],
    caps: Tuple[float, float],
) -> Dict[str, Any]:
    model = plan.route["selected_model"]
    tokens, source = _count_input_tokens(
        prompt=prompt, system_instruction=system_instruction, model=model, client=client
    )
    cost = calculate_cost_usd(
        plan.table,
        model,
        plan.route["billing_mode"],
        input_tokens=tokens,
        output_tokens=expected_output_tokens,
    )
    budget = check_budget(
        estimated_usd=cost,
        today_spent_usd=get_daily_spend_usd(plan.ledger, target_date=plan.today_iso),
        max_request_usd=caps[0],
        max_daily_usd=caps[1],
    )
    return {
        "key_policy": plan.key_policy,
        "estimated_input_tokens": tokens,
        "expected_output_tokens": expected_output_tokens,
        "token_count_source": source,
        "estimated_cost_usd": cost,
        "budget": budget,
    }


def _record(plan: _Plan, prompt: str, private: bool, done: Dict[str, Any]) -> Optional[str]:
    """記帳。錢已經花了，所以記不進去也要把回答交出去，並說出沒記到。"""
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "date": plan.today_iso,
        "requested_model": done["requested_model"],
        "model": done["selected_model"],
        "billing_mode": plan.route["billing_mode"],
        "private": bool(private),
        "key_tier": plan.key["key_tier"],
        "downgraded": done["downgraded"],
        "interaction_id": done["interaction_id"],
        "usage": done["usage"],
        "cost_usd": done["cost_usd"],
        "prompt_preview": "[REDACTED:PRIVATE]" if private else prompt[:80],
    }
    try:
        append_ledger_entry(plan.ledger, entry)
    except OSError as exc:
        return f"這次花費沒有記進帳本（{type(exc).__name__}），今日累計會少算"
    return None


def _read_answer(plan: _Plan, model: str, interaction: Any, downgraded: bool) -> Dict[str, Any]:
    usage = _extract_usage_counts(interaction, plan.estimate["estimated_input_tokens"])
    cost = calculate_cost_usd(
        plan.table,
        model,
        plan.route["billing_mode"],
        input_tokens=usage["total_input_tokens"],
        output_tokens=usage["total_output_tokens"],
        thought_tokens=usage["total_thought_tokens"],
        cached_tokens=usage["total_cached_tokens"],
    )
    selected = plan.route["selected_model"]
    return {
        "selected_model": model,
        "requested_model": selected,
        "downgraded": downgraded or model != selected,
        "key_policy": plan.key_policy,
        "usage": usage,
        "cost_usd": cost,
        "interaction_id": getattr(interaction, "id", None),
        "output_text": _extract_output_text(interaction),
    }


def _climb(
    plan: _Plan, params: Dict[str, Any], client: Any, new_client: Callable[[], Any], private: bool
) -> Dict[str, Any]:
    """照備援順序一個一個試，直到成功、遇到不能換模型的錯，或全部試完。"""
    attempts: List[Dict[str, Any]] = []
    for model in plan.route["fallback_ladder"]:
        current = new_client() if attempts else client
        try:
            interaction = current.interactions.create(model=model, **params)
            done = _read_answer(plan, model, interaction, bool(attempts))
        except Exception as exc:  # 各種連線、額度、格式錯誤都要分類，不能中斷
            fallback, reason = classify_api_error(exc)
            attempts.append(
                {"model": model, "reason": reason, "fallback": fallback, "error": str(exc)}
            )
            if not fallback:
                return plan.result("error", 1, fatal=True, attempts=attempts)
            continue
        warning = _record(plan, params["input"], private, done)
        if warning:
            done["ledger_warning"] = warning
        return plan.result("ok", 0, **done, attempts=attempts, ledger_path=str(plan.ledger))
    return plan.result("exhausted", 1, fatal=False, attempts=attempts)


def _params(
    prompt: str,
    system_instruction: Optional[str],
    thinking_level: Optional[str],
    previous_interaction_id: Optional[str],
) -> Dict[str, Any]:
    params: Dict[str, Any] = {"input": prompt}
    if system_instruction:
        params["system_instruction"] = system_instruction
    if previous_interaction_id:
        params["previous_interaction_id"] = previous_interaction_id
    if thinking_level is not None:
        params["generation_config"] = {"thinking_level": thinking_level}
    return params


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
        raise ValueError(
            f"不支援的 thinking_level '{thinking_level}'，允許值：{VALID_THINKING_LEVELS}"
        )
    table = pricing if pricing is not None else load_pricing_table()
    route = route_task(
        prompt,
        task_type=task_type,
        model_override=model_override,
        private=private,
        urgency=urgency,
        pricing=table,
    )
    model_info = table["models"][route["selected_model"]]
    key = resolve_api_key(private=private, model_info=model_info, prefer_paid=prefer_paid, env=env)
    plan = _Plan(table, route, key)
    ref_today = today or date.today()
    plan.today_iso = ref_today.isoformat()
    plan.staleness = check_pricing_staleness(table, today=ref_today)
    plan.ledger = ledger_path if ledger_path is not None else resolve_ledger_path()
    caps = load_budget_config(
        table,
        ledger_dir=plan.ledger.parent,
        max_request_usd=max_request_usd,
        max_daily_usd=max_daily_usd,
    )

    def new_client() -> Any:
        return (client_factory or _default_client_factory(str(key["api_key"])))(timeout_ms)

    if not dry_run and client_factory is None and not key["api_key"]:
        meta = {"key_tier": key["key_tier"], "key_source": None}
        return plan.result("missing_api_key", 2, **meta, error=NO_KEY)
    client = None if dry_run else new_client()
    plan.estimate = _estimate(
        plan, prompt, system_instruction, expected_output_tokens, client, caps
    )
    if dry_run:
        return plan.result(
            "dry_run",
            0,
            api="interactions",
            **plan.estimate,
            http_options=build_http_options(timeout_ms=timeout_ms),
            ledger_path=str(plan.ledger),
        )
    if plan.estimate["budget"]["exceeded"] and not confirm_budget:
        return plan.result("budget_confirmation_required", 3, **plan.estimate, attempts=[])
    params = _params(prompt, system_instruction, thinking_level, previous_interaction_id)
    return _climb(plan, params, client, new_client, private)
