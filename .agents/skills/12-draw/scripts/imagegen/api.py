"""和 Gemini API 打交道：連線、錯誤分類、取出圖片。"""

from __future__ import annotations

import base64
from typing import Any, Callable, Dict, Optional, Tuple

DEFAULT_TIMEOUT_MS = 300_000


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


def _decode_image_data(raw: Any) -> bytes:
    if isinstance(raw, (bytes, bytearray)):
        return bytes(raw)
    if isinstance(raw, str):
        return base64.b64decode(raw)
    raise RuntimeError("無法解析圖片位元資料。")


def extract_image_from_interaction(interaction: Any) -> Tuple[bytes, str]:
    """Extract the generated image bytes and MIME type from an Interaction response."""
    output_image = getattr(interaction, "output_image", None)
    if output_image is not None:
        data = getattr(output_image, "data", None)
        if data:
            mime = getattr(output_image, "mime_type", None) or "image/png"
            return _decode_image_data(data), mime

    last_bytes: Optional[bytes] = None
    last_mime = "image/png"
    for step in getattr(interaction, "steps", None) or []:
        if getattr(step, "type", None) != "model_output":
            continue
        for block in getattr(step, "content", None) or []:
            if getattr(block, "type", None) == "image" and getattr(block, "data", None):
                last_bytes = _decode_image_data(block.data)
                last_mime = getattr(block, "mime_type", None) or "image/png"

    if last_bytes is not None:
        return last_bytes, last_mime

    raise RuntimeError("Interactions API 回應中未包含圖片資料")


def _default_client_factory(api_key: str) -> Callable[[str, int], Any]:
    from google import genai  # type: ignore[import-not-found]

    def _create(api_version: str, timeout_ms: int) -> Any:
        opts: Dict[str, Any] = {
            "timeout": timeout_ms,
            "retry_options": {"attempts": 1},
        }
        if api_version != "v1":
            opts["api_version"] = api_version
        return genai.Client(api_key=api_key, http_options=opts)

    return _create
