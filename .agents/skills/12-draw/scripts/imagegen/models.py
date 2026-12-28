"""模型清單和降級順序。"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

DEFAULT_MODEL_LADDER: Tuple[str, ...] = (
    "gemini-nano-banana-3",
    "gemini-nano-banana-2.1",
    "gemini-3-pro-image",
    "gemini-3.1-flash-image",
    "gemini-3.1-flash-lite-image",
)


MODEL_DISPLAY_NAMES: Dict[str, str] = {
    "gemini-nano-banana-3": "Nano Banana 3",
    "gemini-nano-banana-2.1": "Nano Banana 2.1",
    "gemini-3-pro-image": "Nano Banana Pro",
    "gemini-3.1-flash-image": "Nano Banana 2",
    "gemini-3.1-flash-lite-image": "Nano Banana 2 Lite",
}


VALID_THINKING_LEVELS: Tuple[str, ...] = ("minimal", "medium", "high")


VALID_IMAGE_SIZES: Tuple[str, ...] = ("1K", "2K", "4K", "8K")


def resolve_model_ladder(
    start_model: Optional[str] = None,
    custom_models: Optional[Sequence[str]] = None,
) -> List[str]:
    """Resolve the ordered list of models to try for fallback."""
    if custom_models is not None:
        cleaned = [m.strip() for m in custom_models if m and m.strip()]
        if not cleaned:
            raise ValueError("自訂模型清單不可為空。")
        if start_model is None:
            return cleaned
        if start_model not in cleaned:
            raise ValueError(f"起始模型 '{start_model}' 不在模型清單中：{cleaned}")
        return cleaned[cleaned.index(start_model) :]

    ladder = list(DEFAULT_MODEL_LADDER)
    if start_model is None:
        return ladder
    if start_model not in ladder:
        raise ValueError(f"起始模型 '{start_model}' 不在預設降級階梯中：{ladder}")
    return ladder[ladder.index(start_model) :]
