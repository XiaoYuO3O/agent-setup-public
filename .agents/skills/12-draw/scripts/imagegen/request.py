"""組出請求內容，讀參考圖。"""

from __future__ import annotations

import base64
import mimetypes
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .api import DEFAULT_TIMEOUT_MS
from .models import VALID_IMAGE_SIZES, VALID_THINKING_LEVELS


def _check(
    prompt: str, image_size: str, thinking_level: Optional[str], transparent_jpeg: bool
) -> None:
    if not prompt or not prompt.strip():
        raise ValueError("提示詞（prompt）不可為空。")
    if image_size not in VALID_IMAGE_SIZES:
        raise ValueError(f"不支援的 image_size '{image_size}'，允許值：{VALID_IMAGE_SIZES}")
    if thinking_level is not None and thinking_level not in VALID_THINKING_LEVELS:
        raise ValueError(
            f"不支援的 thinking_level '{thinking_level}'，"
            f"允許值：{VALID_THINKING_LEVELS}（禁用 'low'）"
        )
    if transparent_jpeg:
        raise ValueError(
            "Nano Banana 3 設為 background='transparent' 時不可搭配 mime_type='image/jpeg'。"
        )


def _newest_format(
    image_size: str, background: Optional[str], mime_type: Optional[str]
) -> Tuple[Dict[str, Any], str]:
    """Nano Banana 3 的格式欄位，和要用的 API 版本。"""
    extra: Dict[str, Any] = {}
    if background in ("transparent", "opaque", "auto"):
        extra["background"] = background
    if mime_type:
        extra["mime_type"] = mime_type
    beta = background in ("transparent", "opaque") or mime_type == "image/png" or image_size == "8K"
    return extra, "v1beta" if beta else "v1"


def _dropped(
    model: str, image_size: str, background: Optional[str], mime_type: Optional[str]
) -> List[str]:
    """舊模型不支援、所以拿掉的欄位，逐項說出來。"""
    notes = []
    if image_size == "8K":
        notes.append(f"{model} 不支援 8K，已自動降階為 4K")
    if background and background != "auto":
        notes.append(f"{model} 不支援 v1beta background='{background}'，已移除該欄位")
    if mime_type:
        notes.append(
            f"{model} 不支援指定 v1beta response_format.mime_type='{mime_type}'，已移除該欄位"
        )
    return notes


def build_request_spec(
    model: str,
    prompt: str,
    *,
    aspect_ratio: str = "16:9",
    image_size: str = "2K",
    background: Optional[str] = None,
    mime_type: Optional[str] = None,
    thinking_level: Optional[str] = None,
    ref_images: Optional[Sequence[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    """Build an Interactions API request spec with cross-generation parameter sanitization."""
    newest = model == "gemini-nano-banana-3"
    transparent_jpeg = newest and background == "transparent" and mime_type == "image/jpeg"
    _check(prompt, image_size, thinking_level, transparent_jpeg)

    size = image_size if newest or image_size != "8K" else "4K"
    response_format = {"type": "image", "aspect_ratio": aspect_ratio, "image_size": size}
    api_version, sanitizations = "v1", []
    if newest:
        extra, api_version = _newest_format(size, background, mime_type)
        response_format.update(extra)
    else:
        sanitizations = _dropped(model, image_size, background, mime_type)

    payload: Any = prompt
    if ref_images:
        payload = [{"type": "text", "text": prompt}]
        payload += [
            {"type": "image", "mime_type": ref["mime_type"], "data": ref["data"]}
            for ref in ref_images
        ]
    params: Dict[str, Any] = {"model": model, "input": payload, "response_format": response_format}
    if thinking_level is not None:
        params["generation_config"] = {"thinking_level": thinking_level}
    return {
        "api_version": api_version,
        "timeout_ms": DEFAULT_TIMEOUT_MS,
        "params": params,
        "sanitizations": sanitizations,
    }


def _load_ref_images(ref_paths: Sequence[str]) -> List[Dict[str, str]]:
    refs: List[Dict[str, str]] = []
    for raw_path in ref_paths:
        path = Path(raw_path)
        if not path.is_file():
            raise FileNotFoundError(f"找不到參考圖片：{path}")
        guessed_mime, _ = mimetypes.guess_type(str(path))
        mime = (
            guessed_mime
            if guessed_mime in ("image/png", "image/jpeg", "image/webp")
            else "image/png"
        )
        with open(path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("utf-8")
        refs.append({"mime_type": mime, "data": b64})
    return refs
