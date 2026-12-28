"""讀指令列。"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

from .gpu import prepare
from .job import process_one_file
from .media import collect_media_files, require_ffmpeg_tools
from .subtitles import default_hard_font


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Local offline video/audio to .srt + .md transcriber with optional ffmpeg subtitle embedding."
    )
    parser.add_argument("input", type=str, help="Input media file or directory path.")
    parser.add_argument(
        "--out-dir",
        type=str,
        default=None,
        help="Output directory (defaults to source file directory).",
    )
    parser.add_argument(
        "--recursive",
        action="store_true",
        help="Recursively scan subdirectories when input is a folder.",
    )
    parser.add_argument(
        "--overwrite", action="store_true", help="Overwrite existing .srt/.md and embedded videos."
    )
    parser.add_argument(
        "--backend",
        choices=("auto", "local", "groq"),
        default="auto",
        help="Transcription backend (default: auto -> local).",
    )
    parser.add_argument(
        "--model",
        type=str,
        default="large-v3-turbo",
        help="Whisper model name (default: large-v3-turbo).",
    )
    parser.add_argument(
        "--lang", type=str, default="zh", help="Language code or 'auto' (default: zh)."
    )
    parser.add_argument(
        "--device",
        choices=("auto", "cuda", "cpu"),
        default="auto",
        help="Local inference device (default: auto).",
    )
    parser.add_argument(
        "--compute-type",
        choices=("auto", "float16", "int8_float16", "int8"),
        default="auto",
        help="CTranslate2 compute type (default: auto).",
    )
    parser.add_argument(
        "--no-opencc",
        action="store_true",
        help="Disable OpenCC s2twp Simplified-to-Traditional conversion.",
    )
    parser.add_argument(
        "--embed",
        choices=("none", "soft", "hard"),
        default="none",
        help="Optionally mux soft subtitles or burn hard subtitles into a new MP4 (default: none).",
    )
    parser.add_argument(
        "--font", type=str, default=default_hard_font(), help="Font name for --embed hard."
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    prepare()
    parser = build_parser()
    args = parser.parse_args(argv)

    groq_key = os.environ.get("GROQ_API_KEY", "").strip()
    if args.backend == "groq" and not groq_key:
        print(
            "[錯誤] 已指定 `--backend groq`，但環境變數 `GROQ_API_KEY` 未設定。\n"
            '請先於目前終端機設定 `GROQ_API_KEY`（例：PowerShell 執行 `$env:GROQ_API_KEY = "..."`），'
            "或改用預設本機離線模式。",
            file=sys.stderr,
        )
        return 2

    try:
        ffmpeg_bin, ffprobe_bin = require_ffmpeg_tools()
        files = collect_media_files(Path(args.input).expanduser(), recursive=args.recursive)
    except Exception as exc:
        print(f"[錯誤] {exc}", file=sys.stderr)
        return 2

    if not files:
        print(f"[警告] 目錄中找不到支援的影音檔：{args.input}", file=sys.stderr)
        return 1

    model_holder: dict[str, Any] = {}
    ok_count = 0
    skip_count = 0
    fail_count = 0

    for idx, fpath in enumerate(files, start=1):
        if len(files) > 1:
            print(f"\n=== [{idx}/{len(files)}] 處理：{fpath.name} ===", flush=True)
        try:
            res = process_one_file(fpath, args, ffmpeg_bin, ffprobe_bin, model_holder, groq_key)
            if res == "skipped":
                skip_count += 1
            else:
                ok_count += 1
        except Exception as exc:
            fail_count += 1
            print(f"[FAIL] {fpath.name}：{exc}", file=sys.stderr)

    print(f"\n[SUMMARY] 總計={len(files)}, 完成={ok_count}, 跳過={skip_count}, 失敗={fail_count}")
    return 0 if fail_count == 0 else 1
