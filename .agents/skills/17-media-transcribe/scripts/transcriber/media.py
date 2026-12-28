"""找影音檔、看長度、抽出聲音。"""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

VIDEO_EXTS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".ts", ".flv"}


AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac", ".wma", ".opus"}


MEDIA_EXTS = VIDEO_EXTS | AUDIO_EXTS


GENERATED_SUFFIXES = ("_sub_soft", "_sub_hard")


@dataclass
class MediaInfo:
    duration: float
    has_video: bool
    has_audio: bool


def require_ffmpeg_tools() -> tuple[str, str]:
    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    if not ffmpeg_bin or not ffprobe_bin:
        raise RuntimeError("找不到 `ffmpeg` 或 `ffprobe`，請確認已安裝並加入系統 PATH。")
    return ffmpeg_bin, ffprobe_bin


def probe_media(ffprobe_bin: str, media_path: Path) -> MediaInfo:
    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-show_entries",
        "format=duration:stream=codec_type",
        "-of",
        "json",
        str(media_path),
    ]
    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(f"ffprobe 無法解析檔案 {media_path.name}：{res.stderr.strip()}")
    data = json.loads(res.stdout or "{}")
    duration = float(data.get("format", {}).get("duration") or 0.0)
    streams = data.get("streams") or []
    has_video = any(s.get("codec_type") == "video" for s in streams)
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    return MediaInfo(duration=duration, has_video=has_video, has_audio=has_audio)


def run_ffmpeg(cmd: list[str], cwd: Path | None = None) -> None:
    res = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if res.returncode != 0:
        tail = "\n".join(res.stderr.strip().splitlines()[-10:])
        raise RuntimeError(f"ffmpeg 執行失敗（exit={res.returncode}）：\n{tail}")


def extract_wav_16k(ffmpeg_bin: str, src: Path, dst_wav: Path) -> None:
    run_ffmpeg(
        [
            ffmpeg_bin,
            "-y",
            "-i",
            str(src),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "pcm_s16le",
            str(dst_wav),
        ]
    )


def collect_media_files(target: Path, recursive: bool) -> list[Path]:
    if target.is_file():
        if target.suffix.lower() not in MEDIA_EXTS:
            raise ValueError(f"不支援的影音副檔名：{target.name}")
        return [target.resolve()]
    if target.is_dir():
        iterator = target.rglob("*") if recursive else target.iterdir()
        files = [
            p.resolve()
            for p in iterator
            if p.is_file()
            and p.suffix.lower() in MEDIA_EXTS
            and not p.stem.endswith(GENERATED_SUFFIXES)
        ]
        return sorted(files)
    raise FileNotFoundError(f"找不到輸入路徑：{target}")
