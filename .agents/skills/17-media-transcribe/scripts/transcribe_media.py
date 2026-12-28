#!/usr/bin/env python3
"""Local offline media-to-SRT & Markdown transcription engine with optional ffmpeg subtitle embedding."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from transcriber.cli import main  # noqa: E402 - 要先加路徑才找得到

if __name__ == "__main__":
    raise SystemExit(main())
