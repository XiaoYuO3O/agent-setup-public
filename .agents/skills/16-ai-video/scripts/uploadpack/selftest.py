"""故意放錯，確認每一項檢查都抓得到。"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from .cases_files import covers, paths, srt, srt_gaps
from .cases_words import notice, notice_wording, settings, social, words
from .trial import Trial

TOPICS = (words, social, settings, notice, notice_wording, covers, srt, srt_gaps, paths)


def selftest():
    """跑全部的假資料；回傳結束碼。"""
    try:
        import PIL  # noqa: F401 - 只確認有裝
    except ImportError:
        print(
            "ERROR：這個 Python 沒有 Pillow，selftest 沒辦法跑。改用 C:\\AI\\Voice\\venv\\Scripts\\python.exe 跑"
        )
        return 2
    tmp = Path(tempfile.mkdtemp(prefix="check_pack_selftest_"))
    trial = Trial(tmp)
    try:
        for topic in TOPICS:
            topic(trial)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("selftest " + ("全部通過" if trial.ok else "有失敗"))
    return 0 if trial.ok else 1
