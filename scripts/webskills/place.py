"""找 Google Drive 上的存放位置。"""

from __future__ import annotations

import sys
from pathlib import Path


def detect_google_drive_web_skills_dir(home: Path | None = None) -> Path | None:
    """Auto-detect Google Drive `Ai agent/gemini-web-skills` without hardcoding emails."""
    resolved_home = home or Path.home()
    if sys.platform == "win32":
        for cand in (
            Path("g:/我的雲端硬碟/Ai agent/gemini-web-skills"),
            Path("g:/My Drive/Ai agent/gemini-web-skills"),
        ):
            if cand.parent.exists():
                return cand
        return None

    cloud_root = resolved_home / "Library" / "CloudStorage"
    if cloud_root.is_dir():
        for gd_dir in sorted(cloud_root.glob("GoogleDrive-*")):
            for drive_name in ("My Drive", "我的雲端硬碟"):
                cand = gd_dir / drive_name / "Ai agent" / "gemini-web-skills"
                if cand.parent.exists():
                    return cand
    return None
