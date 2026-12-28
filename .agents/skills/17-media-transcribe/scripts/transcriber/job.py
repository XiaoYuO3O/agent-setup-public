"""處理一個檔：轉文字、存檔、上字幕。"""

from __future__ import annotations

import argparse
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .groq_api import transcribe_groq
from .media import extract_wav_16k, probe_media
from .subtitles import embed_subtitles
from .text import Segment, apply_opencc_if_needed, write_markdown, write_srt
from .whisper import transcribe_local


@dataclass
class _Heard:
    """轉出來的內容，和是怎麼轉的。"""

    segments: list[Segment]
    language: str
    backend: str
    model: str
    device: str
    compute: str


def _listen(
    src: Path,
    args: argparse.Namespace,
    tools: tuple[str, str],
    model_holder: dict[str, Any],
    groq_key: str,
    tmp_dir: Path,
) -> _Heard:
    ffmpeg_bin, ffprobe_bin = tools
    if args.backend == "groq":
        segments, language = transcribe_groq(
            ffmpeg_bin, ffprobe_bin, src, tmp_dir, args.model, args.lang, groq_key
        )
        model = "whisper-large-v3-turbo" if args.model == "large-v3-turbo" else args.model
        return _Heard(segments, language, "groq-api", model, "cloud", "api")
    wav_path = tmp_dir / "audio_16k.wav"
    extract_wav_16k(ffmpeg_bin, src, wav_path)
    segments, language, device, compute = transcribe_local(
        model_holder, wav_path, args.model, args.device, args.compute_type, args.lang
    )
    return _Heard(segments, language, "faster-whisper", args.model, device, compute)


def _save(
    src: Path, args: argparse.Namespace, heard: _Heard, duration: float, srt: Path, md: Path
) -> None:
    segments, opencc_mode = apply_opencc_if_needed(
        heard.segments, heard.language, args.lang, args.no_opencc
    )
    write_srt(segments, srt)
    write_markdown(
        md_path=md,
        src_path=src,
        duration=duration,
        backend_label=heard.backend,
        model_name=heard.model,
        device_label=heard.device,
        compute_label=heard.compute,
        detected_lang=heard.language,
        opencc_mode=opencc_mode,
        srt_path=srt,
        segments=segments,
    )
    print(
        f"[OK] 轉錄完成：{src.name} -> {srt.name}, {md.name} "
        f"(backend={heard.backend}, model={heard.model}, device={heard.device}, "
        f"compute={heard.compute}, opencc={opencc_mode})"
    )


def _has_content(path: Path) -> bool:
    return path.is_file() and path.stat().st_size > 0


def process_one_file(
    src: Path,
    args: argparse.Namespace,
    ffmpeg_bin: str,
    ffprobe_bin: str,
    model_holder: dict[str, Any],
    groq_key: str,
) -> str:
    """處理一個影音檔，回傳 ok 或 skipped。"""
    out_dir = Path(args.out_dir).expanduser().resolve() if args.out_dir else src.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    srt_path, md_path = out_dir / f"{src.stem}.srt", out_dir / f"{src.stem}.md"
    info = probe_media(ffprobe_bin, src)
    if not info.has_audio:
        raise RuntimeError(f"檔案不含音軌，無法轉錄：{src.name}")

    status = "ok"
    if _has_content(srt_path) and _has_content(md_path) and not args.overwrite:
        print(f"[SKIP] 既有字幕與逐字稿已存在，跳過轉錄：{src.name}")
        status = "skipped"
    else:
        with tempfile.TemporaryDirectory(prefix="media_tr_") as tmp:
            tools = ffmpeg_bin, ffprobe_bin
            heard = _listen(src, args, tools, model_holder, groq_key, Path(tmp))
            _save(src, args, heard, info.duration, srt_path, md_path)

    if args.embed != "none" and not info.has_video:
        print(f"[INFO] 純音檔略過壓字幕（--embed {args.embed}）：{src.name}")
    elif args.embed != "none":
        embed_subtitles(
            ffmpeg_bin=ffmpeg_bin,
            src_video=src,
            srt_path=srt_path,
            out_dir=out_dir,
            embed_mode=args.embed,
            font_name=args.font,
            overwrite=args.overwrite,
        )
    return status
