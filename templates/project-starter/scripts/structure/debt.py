"""舊帳：以前就有的問題先記著，不擋；但只能變少，不能變多，也不能再新增。"""

from __future__ import annotations

from .config import LIMITS, Config
from .finding import Finding

Known = dict  # {檔案: {哪一種檢查: 當時的數字}}


def new_problems(findings: list[Finding], known: Known) -> list[Finding]:
    """挑出不在舊帳裡、或比舊帳更嚴重的。

    Args:
        findings: 這次找到的全部問題。
        known: 舊帳。

    Returns:
        要擋下來的問題。
    """
    return [x for x in findings if x.value > known.get(x.path, {}).get(x.kind, 0)]


def record(findings: list[Finding]) -> Known:
    """把目前的問題全部記成舊帳。

    Args:
        findings: 這次找到的全部問題。

    Returns:
        新的舊帳。
    """
    known: Known = {}
    for item in sorted(findings, key=lambda x: (x.path, x.kind)):
        known.setdefault(item.path, {})[item.kind] = item.value
    return known


def shrink(findings: list[Finding], known: Known) -> Known:
    """修好的從舊帳拿掉，變小的改成新數字。不會變大，也不會多出新的。

    Args:
        findings: 這次找到的全部問題。
        known: 現在的舊帳。

    Returns:
        新的舊帳。
    """
    now = record(findings)
    smaller: Known = {}
    for path, kinds in known.items():
        for kind, value in kinds.items():
            if left := min(value, now.get(path, {}).get(kind, 0)):
                smaller.setdefault(path, {})[kind] = left
    return smaller


def loosened(now: Config, before: Config) -> list[str]:
    """找出比上次提交放寬的地方。只有程式擋得住「直接改設定檔」這條路。

    Args:
        now: 現在的設定。
        before: 上次提交的設定。

    Returns:
        每一處的說明。
    """
    found = [
        f"上限 {name} 從 {getattr(before, name)} 放寬到 {getattr(now, name)}"
        for name in LIMITS
        if getattr(now, name) > getattr(before, name)
    ]
    found += [f"多排除了資料夾 {name}" for name in now.exclude if name not in before.exclude]
    return found + [
        f"舊帳變多：{path} 的 {kind} 從 {old} 變成 {value}"
        for path, kinds in now.known.items()
        for kind, value in kinds.items()
        if value > (old := before.known.get(path, {}).get(kind, 0))
    ]
