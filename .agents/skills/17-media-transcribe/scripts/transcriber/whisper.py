"""在本機轉文字。"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from .gpu import resolve_local_runtime
from .text import Segment


def load_whisper_model(model_name: str, device_arg: str, compute_arg: str) -> tuple[Any, str, str]:
    from faster_whisper import WhisperModel
    from faster_whisper.utils import download_model

    model_source = model_name if Path(model_name).is_dir() else download_model(model_name)
    device, compute_type = resolve_local_runtime(device_arg, compute_arg)
    try:
        model = WhisperModel(model_source, device=device, compute_type=compute_type)
        return model, device, compute_type
    except Exception as exc:
        if device_arg == "auto" and device == "cuda":
            print(
                f"[警告] CUDA 載入失敗（{exc}），自動降級至 CPU int8。",
                file=sys.stderr,
            )
            model = WhisperModel(model_source, device="cpu", compute_type="int8")
            return model, "cpu", "int8"
        raise


def transcribe_local(
    model_holder: dict[str, Any],
    wav_path: Path,
    model_name: str,
    device_arg: str,
    compute_arg: str,
    lang: str,
) -> tuple[list[Segment], str, str, str]:
    if "model" not in model_holder:
        model, device, compute_type = load_whisper_model(model_name, device_arg, compute_arg)
        model_holder["model"] = model
        model_holder["device"] = device
        model_holder["compute_type"] = compute_type

    model = model_holder["model"]
    device = model_holder["device"]
    compute_type = model_holder["compute_type"]

    lang_param = None if lang == "auto" else lang
    prompt = "以下是繁體中文的語音內容，包含適當的標點符號。" if lang_param == "zh" else None

    try:
        raw_segments, info = model.transcribe(
            str(wav_path),
            language=lang_param,
            vad_filter=True,
            initial_prompt=prompt,
        )
        segments = [
            Segment(start=float(s.start), end=float(s.end), text=s.text.strip())
            for s in raw_segments
            if s.text.strip()
        ]
    except Exception as exc:
        if device_arg == "auto" and device == "cuda":
            print(
                f"[警告] CUDA 推論失敗（{exc}），自動降級至 CPU int8 重試。",
                file=sys.stderr,
            )
            from faster_whisper import WhisperModel

            model = WhisperModel(model_name, device="cpu", compute_type="int8")
            model_holder["model"] = model
            model_holder["device"] = "cpu"
            model_holder["compute_type"] = "int8"
            device = "cpu"
            compute_type = "int8"
            raw_segments, info = model.transcribe(
                str(wav_path),
                language=lang_param,
                vad_filter=True,
                initial_prompt=prompt,
            )
            segments = [
                Segment(start=float(s.start), end=float(s.end), text=s.text.strip())
                for s in raw_segments
                if s.text.strip()
            ]
        else:
            raise

    detected_lang = getattr(info, "language", None) or (lang_param or "unknown")
    return segments, detected_lang, device, compute_type
