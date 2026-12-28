"""把字幕放進影片。"""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

from .media import run_ffmpeg


def default_hard_font() -> str:
    if sys.platform == "win32":
        return "Microsoft JhengHei"
    if sys.platform == "darwin":
        return "PingFang TC"
    return "Noto Sans CJK TC"


def embed_subtitles(
    ffmpeg_bin: str,
    src_video: Path,
    srt_path: Path,
    out_dir: Path,
    embed_mode: str,
    font_name: str,
    overwrite: bool,
) -> Path | None:
    if embed_mode == "none":
        return None
    suffix = "_sub_soft.mp4" if embed_mode == "soft" else "_sub_hard.mp4"
    out_video = out_dir / f"{src_video.stem}{suffix}"
    if out_video.exists() and not overwrite:
        print(f"[SKIP] 既有配字幕影片已存在（加 --overwrite 可覆寫）：{out_video.name}")
        return out_video

    if embed_mode == "soft":
        run_ffmpeg(
            [
                ffmpeg_bin,
                "-y",
                "-i",
                str(src_video.resolve()),
                "-i",
                str(srt_path.resolve()),
                "-map",
                "0:v",
                "-map",
                "0:a?",
                "-map",
                "1:0",
                "-c:v",
                "copy",
                "-c:a",
                "copy",
                "-c:s",
                "mov_text",
                "-metadata:s:s:0",
                "language=zho",
                str(out_video.resolve()),
            ]
        )
        print(f"[OK] 已封裝軟字幕影片：{out_video}")
        return out_video

    safe_font = font_name.replace("'", "")
    with tempfile.TemporaryDirectory(prefix="sub_burn_") as tmp_sub:
        tmp_dir = Path(tmp_sub)
        local_srt = tmp_dir / "sub.srt"
        shutil.copyfile(srt_path, local_srt)
        style = (
            f"FontName={safe_font},FontSize=20,PrimaryColour=&H00FFFFFF,"
            "OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=0,"
            "Alignment=2,MarginV=24"
        )
        run_ffmpeg(
            [
                ffmpeg_bin,
                "-y",
                "-i",
                str(src_video.resolve()),
                "-vf",
                f"subtitles=sub.srt:force_style='{style}'",
                "-c:v",
                "libx264",
                "-crf",
                "20",
                "-preset",
                "veryfast",
                "-c:a",
                "copy",
                str(out_video.resolve()),
            ],
            cwd=tmp_dir,
        )
    print(f"[OK] 已燒錄硬字幕影片：{out_video}")
    return out_video
