"""產圖；失敗時照順序換下一個模型。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

from .api import DEFAULT_TIMEOUT_MS, classify_api_error, extract_image_from_interaction
from .models import DEFAULT_MODEL_LADDER, MODEL_DISPLAY_NAMES, resolve_model_ladder
from .request import build_request_spec


def generate_with_fallback(
    *,
    prompt: str,
    output_path: Path,
    aspect_ratio: str = "16:9",
    image_size: str = "2K",
    background: Optional[str] = None,
    mime_type: Optional[str] = None,
    thinking_level: Optional[str] = None,
    ref_images: Optional[Sequence[Dict[str, str]]] = None,
    start_model: Optional[str] = None,
    custom_models: Optional[Sequence[str]] = None,
    timeout_ms: int = DEFAULT_TIMEOUT_MS,
    client_factory: Callable[[str, int], Any],
) -> Dict[str, Any]:
    """Attempt image generation across the resolved model ladder until one succeeds."""
    ladder = resolve_model_ladder(start_model=start_model, custom_models=custom_models)
    attempts: List[Dict[str, Any]] = []
    all_sanitizations: List[str] = []

    for model in ladder:
        spec = build_request_spec(
            model=model,
            prompt=prompt,
            aspect_ratio=aspect_ratio,
            image_size=image_size,
            background=background,
            mime_type=mime_type,
            thinking_level=thinking_level,
            ref_images=ref_images,
        )
        all_sanitizations.extend(spec["sanitizations"])
        try:
            client = client_factory(spec["api_version"], timeout_ms)
            interaction = client.interactions.create(**spec["params"])
            img_bytes, actual_mime = extract_image_from_interaction(interaction)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, "wb") as f:
                f.write(img_bytes)

            downgraded = bool(attempts) or (model != DEFAULT_MODEL_LADDER[0])
            return {
                "status": "ok",
                "selected_model": model,
                "selected_model_name": MODEL_DISPLAY_NAMES.get(model, model),
                "downgraded": downgraded,
                "attempts": attempts,
                "sanitizations": all_sanitizations,
                "output_path": str(output_path.resolve()),
                "mime_type": actual_mime,
                "bytes_written": len(img_bytes),
            }
        except Exception as exc:
            should_fallback, reason = classify_api_error(exc)
            attempts.append(
                {
                    "model": model,
                    "model_name": MODEL_DISPLAY_NAMES.get(model, model),
                    "reason": reason,
                    "fallback": should_fallback,
                    "error": str(exc),
                }
            )
            if not should_fallback:
                return {
                    "status": "error",
                    "fatal": True,
                    "attempts": attempts,
                    "sanitizations": all_sanitizations,
                }

    return {
        "status": "exhausted",
        "fatal": False,
        "attempts": attempts,
        "sanitizations": all_sanitizations,
    }
