"""開工的先後順序：健檢 → 同步 → 任務單 → 讀交接單和駕駛艙。

一定要先同步再讀，不然讀到的是舊的交接單。
健檢和同步會動到檔案，沒跑成就擋下；其他每一段各自獨立，壞了只少那一段。
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from wrapup.bulkhead import attempt

from . import blueprint, health, locate, progress, sync, tasks
from . import dotfiles as shared


@dataclass
class Result:
    """開工看到的全部東西。problems 是沒有讀成的段落和原因。"""

    root: Path
    health: health.Health
    project: sync.State | None = None
    dotfiles: shared.Dotfiles | None = None
    vault: Path | None = None
    vault_is_cloud: bool = False
    vault_state: sync.State | None = None
    tasks: list[str] = field(default_factory=list)
    handoff: progress.Handoff | None = None
    cockpit: progress.Cockpit | None = None
    blueprint: blueprint.Blueprint = field(default_factory=blueprint.Blueprint)
    problems: list[str] = field(default_factory=list)


def _check(root: Path) -> health.Health:
    trouble: list[str] = []
    found = attempt("健檢", lambda: health.check(root), trouble, health.Health())
    # 健檢壞了不能當作健康：擋下來，也不自動更新
    found.blocks += trouble
    return found


def _check_and_sync(root: Path) -> tuple[health.Health, sync.State | None]:
    found = _check(root)
    if found.unusable or not (root / ".git").exists():
        return found, None
    may_pull, trouble = not found.blocks, []
    state = attempt("和遠端同步", lambda: sync.update(root, may_pull), trouble, None)
    found.blocks += trouble
    if state and state.broken:
        found.blocks.append("更新到一半失敗，先處理好再開始，見下面【同步】")
    return found, state


def _sync_vault(result: Result) -> sync.State | None:
    if not result.vault or not (result.vault / ".git").exists():
        return None
    if health.in_cloud(result.vault):
        result.health.warnings.append("Obsidian 庫裡有 .git 又放在雲端硬碟，容易弄壞")
        return None
    # 有阻擋時什麼都不更新，庫也一樣
    return sync.update(result.vault, may_pull=not result.health.blocks)


def _read_handoff(root: Path) -> progress.Handoff | None:
    path = root / "handoff.md"
    return progress.read_handoff(path) if path.is_file() else None


def _read_cockpit(root: Path, vault: Path | None) -> progress.Cockpit | None:
    path = locate.cockpit_file(root, vault) if vault else None
    return progress.read_cockpit(path) if path else None


def start(root: Path) -> Result:
    """跑完整個開工流程。

    Args:
        root: 專案資料夾。

    Returns:
        要回報的全部內容。.git 壞了或位置不對時，只有健檢結果。
    """
    problems: list[str] = []
    with ThreadPoolExecutor(2) as pool:
        project = pool.submit(_check_and_sync, root)
        look = pool.submit(attempt, "dotfiles", lambda: shared.look(root), problems, None)
        found, state = project.result()
        result = Result(root, found, state, look.result(), problems=problems)
    if found.unusable:
        return result
    result.tasks = attempt("任務單", lambda: tasks.listing(root), problems, [])
    result.handoff = attempt("交接單", lambda: _read_handoff(root), problems, None)
    vault = attempt("Obsidian 庫", locate.obsidian, problems, (None, False))
    result.vault, result.vault_is_cloud = vault
    result.vault_state = attempt("Obsidian 庫同步", lambda: _sync_vault(result), problems, None)
    result.cockpit = attempt("駕駛艙", lambda: _read_cockpit(root, result.vault), problems, None)
    empty = blueprint.Blueprint()
    result.blueprint = attempt("規則檔", lambda: blueprint.read(root), problems, empty)
    return result
