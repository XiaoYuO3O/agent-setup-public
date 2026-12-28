"""挑用哪一把金鑰；私密任務不能用免費的。"""

from __future__ import annotations

import os
from typing import Any, Dict, Mapping, Optional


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
    require_paid = (
        bool(private)
        or bool(prefer_paid)
        or (not bool(model_info.get("free_tier_available", False)))
    )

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
