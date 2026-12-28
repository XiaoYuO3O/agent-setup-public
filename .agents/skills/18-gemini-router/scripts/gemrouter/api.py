"""和 Gemini API 打交道：連線設定、錯誤分類、讀回應。"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Tuple

from .pricing import estimate_tokens_offline

DEFAULT_TIMEOUT_MS = 120_000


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
        tok in msg
        for tok in ("authentication", "unauthenticated", "api_key_invalid", "invalid api key")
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
        for tok in (
            "rate_limit_exceeded",
            "quota_exceeded",
            "too_many_requests",
            "resource_exhausted",
        )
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
    total_all = int(getattr(usage, "total_tokens", None) or (total_in + total_out + total_thought))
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
        except Exception as exc:  # 數不到就改用估的，並說出原因
            source = f"offline_estimate（count_tokens 失敗：{type(exc).__name__}）"
            return estimate_tokens_offline(full_text), source
    return estimate_tokens_offline(full_text), "offline_estimate"
