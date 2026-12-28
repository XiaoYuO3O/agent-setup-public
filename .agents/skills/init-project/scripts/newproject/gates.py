"""提交和推送前的檢查。有一項沒過或沒跑成就停。"""

from __future__ import annotations

from pathlib import Path

from wrapup.errors import StopError
from wrapup.process import run_python

from .place import INSTALLER
from .spec import Spec

DOCTOR = "scripts/workspace_doctor.py"
STRUCTURE = "scripts/check_structure.py"


def _run(root: Path, name: str, script: str | Path, words: list[str]) -> str:
    code, text = run_python(root, script, *words, timeout=60)
    if code:
        raise StopError(f"「{name}」沒過：\n{text.strip()[-1200:]}")
    return name


def before_commit(spec: Spec, setup: Path) -> list[str]:
    """跑門禁檢核和程式分工檢查。

    Args:
        spec: 專案基本資料。
        setup: 設定專案，門禁檢核的程式在裡面。

    Returns:
        通過的檢查名稱。

    Raises:
        StopError: 哪一項沒過、原因是什麼。
    """
    verify = ["--target", str(spec.root), "--scale", spec.scale, "--verify-only"]
    verify += ["--with-kb"] if "kb" in spec.traits else []
    return [
        _run(spec.root, "門禁檢核", setup / INSTALLER, verify),
        _run(spec.root, "程式分工", STRUCTURE, []),
    ]


def after_commit(root: Path) -> str:
    """跑工作區健檢。它要有第一個提交才跑得過，所以排在提交後、推送前。

    Args:
        root: 專案資料夾。

    Returns:
        通過的檢查名稱。

    Raises:
        StopError: 沒過；這時還沒有推送。
    """
    return _run(root, "工作區健檢", DOCTOR, ["--offline", "--block-only"])


def record_old_code(root: Path) -> str:
    """第一次裝上分工檢查時，把原本就太大的程式記成舊帳。

    Args:
        root: 專案資料夾。

    Returns:
        程式印出的說明；已經有設定就是空的。
    """
    if (root / "scripts/structure.config.json").exists():
        return ""
    code, text = run_python(root, STRUCTURE, "--init", timeout=60)
    if code:
        raise StopError(f"程式分工檢查沒有裝成：{text.strip()[-600:]}")
    return text.strip()
