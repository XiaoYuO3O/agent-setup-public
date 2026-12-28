"""逐項檢查上架包，印出結果。"""

from __future__ import annotations

from pathlib import Path

from .check_files import covers, subtitles
from .check_upload import ai_notice, upload_settings
from .check_words import keywords, needed_sections, social_posts, titles
from .pack import Pack

CHECKS = (
    needed_sections,
    titles,
    keywords,
    social_posts,
    ai_notice,
    upload_settings,
    covers,
    subtitles,
)
BY_EYE = (
    "封面逐字看過（含字形）、手指數與左右手、縮到 320x180 主標還清楚",
    "說明欄主體 ≤300 字、前 100 字有主關鍵字、章節時間碼對過成片且第一章 0:00、結尾有 AI 聲明與 hashtag",
    "用了 MiniMax Music 3／Suno 的有寫配樂與歌的來源；畫面裡的真人若是 H3 生成的有寫",
    "srt 的段數跟成片的字幕句數對得上（上傳後在字幕編輯器看一眼）；三張封面是三個不同的概念",
)


def check(target):
    """回傳 (回傳碼, 結果清單)。結果清單每筆是 (通過／不通過／要人看, 項目, 說明)。"""
    d = Path(target)
    md = d / "metadata.md" if d.is_dir() else d
    if not md.is_file():
        return 2, [("沒檢查到", f"找不到 {md}", "")]
    try:
        import PIL  # noqa: F401 - 只確認有裝；沒裝時封面檢查不了
    except ImportError:
        return 2, [
            (
                "沒檢查到",
                "這個 Python 沒有 Pillow，封面沒辦法檢查",
                "改用 C:\\AI\\Voice\\venv\\Scripts\\python.exe 跑",
            )
        ]
    pack = Pack(md.parent, md.read_text(encoding="utf-8"))
    for one in CHECKS:
        one(pack)
    for item in BY_EYE:
        pack.add(None, item)
    return (1 if any(r[0] == "不通過" for r in pack.results) else 0), pack.results


def tally(res):
    """各種結果各有幾筆（直接數，不用相減）。"""
    return {st: sum(r[0] == st for r in res) for st in ("沒檢查到", "不通過", "要人看", "通過")}


def report(target, rc, res):
    for st in ("沒檢查到", "不通過", "要人看", "通過"):
        for r in res:
            if r[0] == st:
                print(f"[{st}] {r[1]}" + (f"　—　{r[2]}" if r[2] else ""))
    n = tally(res)
    if n["沒檢查到"]:
        print(f"\n{target}：沒檢查到（回傳 2），這份上架包一項都還沒查")
    else:
        print(
            f"\n{target}：不通過 {n['不通過']}、要人看 {n['要人看']}（這支查不了，逐項看過才算完成）、通過 {n['通過']}"
        )
