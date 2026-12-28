"""讀任務單。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .front_matter import read_front_matter
from .report import EnvError, Report
from .scope import ScopeEntry, key, parse_entry

TASKS_REL = "docs/agent-tasks"


TASK_NAME = re.compile(r"^[A-Z]{2,4}-\d{4}-\d{2}-\d{2}-\d{2}-.+\.md$")


STATUSES = ("open", "claimed", "done", "blocked")


# ---------------------------------------------------------------- 任務單
@dataclass
class Task:
    file: Path
    task_id: str
    status: str
    scope: list[ScopeEntry]
    assignee: str = ""
    claimed_at: str = ""


def load_task(path: Path) -> Task:
    data = read_front_matter(path)
    task_id = data.get("task_id")
    if task_id is None or not str(task_id).strip():
        raise EnvError(f"{path.name} 缺 task_id")
    task_id = str(task_id).strip()
    status = data.get("status")
    if status not in STATUSES:
        raise EnvError(f"{task_id} 的 status 應為 {'/'.join(STATUSES)} 之一，實際 {status!r}")
    raw_scope = data.get("write_scope")
    if raw_scope is None:
        raise EnvError(f"{task_id} 缺 write_scope（沒有範圍就無從比對，不能當成通過）")
    if not isinstance(raw_scope, list) or not raw_scope:
        raise EnvError(f"{task_id} 的 write_scope 必須是非空清單，實際 {raw_scope!r}")
    try:
        scope = [parse_entry(x) for x in raw_scope]
    except EnvError as exc:
        raise EnvError(f"{task_id}：{exc}") from None
    return Task(
        file=path,
        task_id=task_id,
        status=status,
        scope=scope,
        assignee=str(data.get("assignee") or "").strip(),
        claimed_at=str(data.get("claimed_at") or "").strip(),
    )


def is_task_file(path: Path) -> bool:
    if TASK_NAME.match(path.name):
        return True
    try:
        first = path.read_text(encoding="utf-8-sig").split("\n", 1)[0]
    except (OSError, UnicodeDecodeError):
        return False
    return first.strip() == "---"


def load_task_dir(tasks_dir: Path, rep: Report) -> list[Task] | None:
    if not tasks_dir.is_dir():
        rep.env(f"找不到任務單資料夾 {tasks_dir}")
        return None
    tasks, skipped = [], []
    for f in sorted(tasks_dir.glob("*.md")):
        if not is_task_file(f):
            skipped.append(f.name)
            continue
        try:
            tasks.append(load_task(f))
        except EnvError as exc:
            rep.env(str(exc))
    if skipped:
        rep.note(
            f"{tasks_dir.name}/ 內非任務單（檔名不符且沒有 YAML 前言）略過：{'、'.join(skipped)}"
        )
    ids: dict[str, str] = {}
    for t in tasks:
        if key(t.task_id) in ids:
            rep.env(f"task_id {t.task_id} 重複：{ids[key(t.task_id)]} 與 {t.file.name}")
        ids[key(t.task_id)] = t.file.name
    return tasks


def print_list(tasks: list[Task]) -> None:
    """開工用：列出 open／claimed 任務單（一行一張），其餘狀態只計數。"""
    active = [t for t in tasks if t.status in ("open", "claimed")]
    for t in sorted(active, key=lambda t: (t.status != "claimed", t.file.name)):
        when = f"｜認領 {t.claimed_at}" if t.claimed_at else ""
        print(
            f"[任務單] {t.status}｜{t.task_id}｜{t.assignee or '（未填 assignee）'}{when}｜{t.file.name}"
            f"｜write_scope：{'、'.join(e.path for e in t.scope)}"
        )
    rest = {s: sum(t.status == s for t in tasks) for s in ("done", "blocked")}
    print(
        f"[任務單] open {sum(t.status == 'open' for t in tasks)} 張、claimed {sum(t.status == 'claimed' for t in tasks)} 張、"
        f"done {rest['done']} 張、blocked {rest['blocked']} 張"
    )
