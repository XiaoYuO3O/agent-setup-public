"""讀指令列。"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from .api import DEFAULT_TIMEOUT_MS, _default_client_factory
from .generate import generate_with_fallback
from .models import (
    MODEL_DISPLAY_NAMES,
    VALID_IMAGE_SIZES,
    VALID_THINKING_LEVELS,
    resolve_model_ladder,
)
from .request import _load_ref_images, build_request_spec


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="使用 Google Gemini Interactions API 生圖，觸頂時依 Nano Banana 模型階梯自動降級。"
    )
    parser.add_argument("--prompt", help="生圖提示詞")
    parser.add_argument("--prompt-file", help="從 UTF-8 檔案讀取提示詞")
    parser.add_argument("--output", help="輸出圖片路徑（非 --dry-run 時必填）")
    parser.add_argument("--aspect-ratio", default="16:9", help="圖片長寬比（預設 16:9）")
    parser.add_argument(
        "--image-size", default="2K", choices=VALID_IMAGE_SIZES, help="解析度（預設 2K）"
    )
    parser.add_argument(
        "--background", choices=("auto", "transparent", "opaque"), help="背景設定（NB3 v1beta）"
    )
    parser.add_argument("--mime-type", choices=("image/png", "image/jpeg"), help="輸出 MIME 類型")
    parser.add_argument(
        "--thinking-level", choices=VALID_THINKING_LEVELS, help="思考等級（minimal/medium/high）"
    )
    parser.add_argument("--ref", action="append", default=[], help="參考圖片路徑（可重複指定）")
    parser.add_argument("--start-model", help="起始嘗試模型 ID（例：gemini-nano-banana-2.1）")
    parser.add_argument("--models", help="以逗號分隔的自訂降級模型清單")
    parser.add_argument(
        "--timeout-ms",
        type=int,
        default=DEFAULT_TIMEOUT_MS,
        help=f"單一模型請求逾時毫秒數（預設 {DEFAULT_TIMEOUT_MS}）",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="離線預覽降級階梯與請求規格（不呼叫 API）"
    )
    parser.add_argument("--json", action="store_true", help="以 JSON 格式輸出結果")
    return parser


def _preview(ladder: List[str], specs: List[Dict[str, Any]], as_json: bool) -> None:
    if not as_json:
        print("降級階梯：", " -> ".join(f"{m} ({MODEL_DISPLAY_NAMES.get(m, m)})" for m in ladder))
        for s in specs:
            print(
                f"  - {s['params']['model']} [{s['api_version']}] "
                f"format={s['params']['response_format']} sanitizations={s['sanitizations']}"
            )
        return
    payload = {
        "status": "dry_run",
        "api": "interactions",
        "ladder": [{"model": m, "display_name": MODEL_DISPLAY_NAMES.get(m, m)} for m in ladder],
        "requests": [
            {
                "model": s["params"]["model"],
                "api_version": s["api_version"],
                "response_format": s["params"]["response_format"],
                "sanitizations": s["sanitizations"],
            }
            for s in specs
        ],
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _show_result(result: Dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif result["status"] == "ok":
        print(
            f"[OK] 使用模型：{result['selected_model']} ({result['selected_model_name']}) "
            f"| downgraded={result['downgraded']} | 檔案：{result['output_path']}"
        )
    else:
        print(f"[FAIL] 狀態：{result['status']} | 嘗試紀錄：{result['attempts']}", file=sys.stderr)


def _connect() -> Any:
    """連線用的工廠；沒有金鑰或套件就說明原因並回傳 None。"""
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        print(
            "錯誤：未偵測到環境變數 GEMINI_API_KEY（或 GOOGLE_API_KEY）。"
            "請先於環境變數設定後再執行。",
            file=sys.stderr,
        )
        return None
    try:
        return _default_client_factory(api_key)
    except ImportError:
        print(
            '錯誤：缺少 google-genai 套件，請改用：uv run --with "google-genai>=3.8.0" '
            "python <skill_dir>/scripts/generate_image.py ...",
            file=sys.stderr,
        )
        return None


def main(argv: Optional[Sequence[str]] = None) -> int:
    """程式進入點；回傳結束碼。"""
    args = _build_parser().parse_args(argv)
    prompt = args.prompt
    if args.prompt_file:
        prompt = Path(args.prompt_file).read_text(encoding="utf-8").strip()
    if not prompt or not prompt.strip():
        print("錯誤：請提供 --prompt 或 --prompt-file。", file=sys.stderr)
        return 2
    if not args.dry_run and not args.output:
        print("錯誤：執行生圖時必須指定 --output。", file=sys.stderr)
        return 2

    custom_models = [m.strip() for m in args.models.split(",")] if args.models else None
    look = {
        "aspect_ratio": args.aspect_ratio,
        "image_size": args.image_size,
        "background": args.background,
        "mime_type": args.mime_type,
        "thinking_level": args.thinking_level,
    }
    try:
        look["ref_images"] = _load_ref_images(args.ref) if args.ref else []
        ladder = resolve_model_ladder(start_model=args.start_model, custom_models=custom_models)
        specs = [build_request_spec(model=m, prompt=prompt, **look) for m in ladder]
    except (ValueError, FileNotFoundError) as exc:
        print(f"參數錯誤：{exc}", file=sys.stderr)
        return 2
    if args.dry_run:
        _preview(ladder, specs, args.json)
        return 0

    factory = _connect()
    if factory is None:
        return 2
    result = generate_with_fallback(
        prompt=prompt,
        output_path=Path(args.output),
        start_model=args.start_model,
        custom_models=custom_models,
        timeout_ms=args.timeout_ms,
        client_factory=factory,
        **look,
    )
    _show_result(result, args.json)
    return 0 if result["status"] == "ok" else 1
