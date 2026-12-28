"""用 Groq 雲端轉文字（使用者要求才用）。"""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any
from urllib import error as url_error
from urllib import request as url_request

from .media import probe_media, run_ffmpeg
from .text import Segment

GROQ_MAX_BYTES = 20 * 1024 * 1024


GROQ_ENDPOINT = "https://api.groq.com/openai/v1/audio/transcriptions"


def _post_groq_multipart(
    api_key: str,
    audio_path: Path,
    model_name: str,
    lang: str,
) -> dict[str, Any]:
    boundary = f"----MediaTranscribe{uuid.uuid4().hex}"
    parts: list[bytes] = []

    def add_field(name: str, value: str) -> None:
        parts.append(
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'
            ).encode("utf-8")
        )

    add_field("model", model_name)
    add_field("response_format", "verbose_json")
    if lang != "auto":
        add_field("language", lang)

    file_bytes = audio_path.read_bytes()
    parts.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{audio_path.name}"\r\n'
            f"Content-Type: audio/mpeg\r\n\r\n"
        ).encode("utf-8")
    )
    parts.append(file_bytes)
    parts.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(parts)

    req = url_request.Request(
        GROQ_ENDPOINT,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
    )
    try:
        with url_request.urlopen(req, timeout=300) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except url_error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Groq API 回傳錯誤（HTTP {exc.code}）：{err_body}") from exc
    except url_error.URLError as exc:
        raise RuntimeError(f"無法連線至 Groq API：{exc.reason}") from exc


def _cut_audio(ffmpeg_bin: str, src_path: Path, tmp_dir: Path) -> list[Path]:
    """轉成小檔；還是超過上限就每 10 分鐘切一段。"""
    mp3_path = tmp_dir / "groq_audio.mp3"
    run_ffmpeg(
        [
            ffmpeg_bin,
            "-y",
            "-i",
            str(src_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-b:a",
            "32k",
            str(mp3_path),
        ]
    )

    if mp3_path.stat().st_size <= GROQ_MAX_BYTES:
        return [mp3_path]
    seg_pattern = tmp_dir / "groq_chunk_%03d.mp3"
    run_ffmpeg(
        [
            ffmpeg_bin,
            "-y",
            "-i",
            str(mp3_path),
            "-f",
            "segment",
            "-segment_time",
            "600",
            "-c",
            "copy",
            str(seg_pattern),
        ]
    )
    return sorted(tmp_dir.glob("groq_chunk_*.mp3"))


def transcribe_groq(
    ffmpeg_bin: str,
    ffprobe_bin: str,
    src_path: Path,
    tmp_dir: Path,
    model_name: str,
    lang: str,
    api_key: str,
) -> tuple[list[Segment], str]:
    groq_model = "whisper-large-v3-turbo" if model_name == "large-v3-turbo" else model_name
    chunks = _cut_audio(ffmpeg_bin, src_path, tmp_dir)
    segments: list[Segment] = []
    offset = 0.0
    detected_lang = lang if lang != "auto" else "unknown"
    for chunk in chunks:
        payload = _post_groq_multipart(api_key, chunk, groq_model, lang)
        if payload.get("language"):
            detected_lang = str(payload["language"])
        chunk_segs = payload.get("segments") or []
        if chunk_segs:
            for item in chunk_segs:
                txt = str(item.get("text") or "").strip()
                if txt:
                    segments.append(
                        Segment(
                            start=offset + float(item.get("start") or 0.0),
                            end=offset + float(item.get("end") or 0.0),
                            text=txt,
                        )
                    )
        else:
            full_text = str(payload.get("text") or "").strip()
            chunk_info = probe_media(ffprobe_bin, chunk)
            if full_text:
                segments.append(
                    Segment(start=offset, end=offset + chunk_info.duration, text=full_text)
                )
        offset += probe_media(ffprobe_bin, chunk).duration

    return segments, detected_lang
