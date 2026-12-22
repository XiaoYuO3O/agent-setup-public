#!/usr/bin/env python3
"""check_scope.py — 跨 Agent 任務單的寫入範圍檢核（協定見 docs/agent-tasks/README.md）。

模式（可同時給任務單與 --all-claimed）：
  TASK.md [--base COMMIT]   讀任務單 YAML 前言的 write_scope，比對 git status（含未追蹤檔）；
                            給 --base 時另比對 COMMIT...HEAD 之間提交改到的檔（git diff --name-only）
  TASK.md --staged          只比對已暫存（git add）的檔；同一工作樹有別的 Agent 在改時，commit 前用這個
  TASK.md --base COMMIT --accept [--head REV]
                            派單者驗收：只比對 COMMIT..REV（預設 HEAD）之間「提交訊息含 task_id」的提交改到的檔，
                            不看工作樹（同一工作樹裡別人的提交與未提交修改不算進來）；找不到這類提交回 2
  --all-claimed            docs/agent-tasks/ 內所有 status: claimed 的任務單，write_scope 兩兩不得交集
  --list                    開工用：逐行列出 open／claimed 任務單（[任務單] 開頭），並做 --all-claimed 檢查
  --static                  驗證 docs/agent-tasks/ 每張任務單的格式＋claimed 交集（不看 git 狀態；pytest 用）
  --fixture-dir DIR         以 DIR/task.md、DIR/changed_paths.txt、DIR/tasks/ 取代真實任務單與 git 輸出（突變測試用）

比對規則：路徑一律轉成 POSIX 形式、Unicode NFC、不分大小寫；write_scope 項目結尾為 / 是資料夾（含底下所有層），
否則是單一檔案（不做前綴比對，handoff.md 不涵蓋 handoff.md.bak）。不支援萬用字元、絕對路徑與 ..。
共用索引 handoff.md（README 規則 4：一單一行）兩張 claimed 單都列入時只記 [說明]，不判交集。

結束碼：全過 0；任一路徑越界或 write_scope 交集 1；找不到任務單、YAML 解析失敗、缺 task_id／status／write_scope、
git 指令失敗等「沒查成」一律 2（判定不合格優先）。

YAML：有 PyYAML 就用 yaml.safe_load；沒有時改用內建精簡解析器（只支援「鍵: 值」、「- 清單項目」與一層巢狀
「鍵: 值」），遇到不支援的寫法一律回 2，不猜。全域技能版（11-workspace/scripts/check_scope.py）與專案版同一份。
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path

try:
    import yaml
except ImportError:  # 全域技能在沒裝 PyYAML 的專案也要能跑
    yaml = None

TASKS_REL = "docs/agent-tasks"
TASK_NAME = re.compile(r"^[A-Z]{2,4}-\d{4}-\d{2}-\d{2}-\d{2}-.+\.md$")
STATUSES = ("open", "claimed", "done", "blocked")
SHARED_INDEX_FILES = ("handoff.md",)
WILDCARDS = set("*?[]")


class EnvError(Exception):
    """沒查成（缺檔、解析失敗、git 失敗）：回 2，不能當成通過。"""


class Report:
    def __init__(self) -> None:
        self.failures: list[str] = []
        self.env_errors: list[str] = []
        self.notes: list[str] = []

    def fail(self, msg: str) -> None:
        self.failures.append(msg)

    def env(self, msg: str) -> None:
        self.env_errors.append(msg)

    def note(self, msg: str) -> None:
        self.notes.append(msg)

    def code(self) -> int:
        return 1 if self.failures else (2 if self.env_errors else 0)

    def print(self, title: str) -> None:
        for m in self.notes:
            print(f"[說明] {m}")
        for m in self.failures:
            print(f"[不合格] {m}")
        for m in self.env_errors:
            print(f"[環境錯誤] {m}")
        state = {0: "通過", 1: "不合格", 2: "環境錯誤"}[self.code()]
        print(f"{title}：{state}（不合格 {len(self.failures)}、環境錯誤 {len(self.env_errors)}）")


# ---------------------------------------------------------------- 路徑正規化與比對
def norm_path(p: str) -> str:
    """POSIX 形式＋NFC；去掉開頭 ./ 與重複的 /。保留結尾 /（資料夾記號）。"""
    s = unicodedata.normalize("NFC", p.strip().replace("\\", "/"))
    while s.startswith("./"):
        s = s[2:]
    return re.sub(r"/{2,}", "/", s)


def key(p: str) -> str:
    return p.casefold()


@dataclass(frozen=True)
class ScopeEntry:
    raw: str
    path: str  # 正規化後；資料夾以 / 結尾
    is_dir: bool

    def covers(self, changed: str) -> bool:
        c = key(changed)
        return c.startswith(key(self.path)) if self.is_dir else c == key(self.path)


def parse_entry(raw: object) -> ScopeEntry:
    if not isinstance(raw, str) or not raw.strip():
        raise EnvError(f"write_scope 項目必須是非空字串，實際 {raw!r}")
    p = norm_path(raw)
    if not p or p == "/":
        raise EnvError(f"write_scope 項目 {raw!r} 正規化後是空的（不能把整個 repo 列為範圍）")
    if WILDCARDS & set(p):
        raise EnvError(f"write_scope 項目 {raw!r} 含萬用字元；只支援資料夾（結尾 /）或單一檔案")
    if p.startswith("/") or re.match(r"^[A-Za-z]:", p):
        raise EnvError(f"write_scope 項目 {raw!r} 是絕對路徑；請寫相對於 repo 根目錄的路徑")
    if ".." in p.rstrip("/").split("/"):
        raise EnvError(f"write_scope 項目 {raw!r} 含 ..；請寫 repo 內的路徑")
    return ScopeEntry(raw=raw.strip(), path=p, is_dir=p.endswith("/"))


def entries_overlap(a: ScopeEntry, b: ScopeEntry) -> bool:
    ka, kb = key(a.path), key(b.path)
    if a.is_dir and b.is_dir:
        return ka.startswith(kb) or kb.startswith(ka)
    if a.is_dir:
        return kb.startswith(ka)
    if b.is_dir:
        return ka.startswith(kb)
    return ka == kb


# ---------------------------------------------------------------- 任務單
@dataclass
class Task:
    file: Path
    task_id: str
    status: str
    scope: list[ScopeEntry]
    assignee: str = ""
    claimed_at: str = ""


_MINI_KEY = re.compile(r"^([A-Za-z_][\w\-]*)[ \t]*:(?:[ \t]+(.*))?$")


def _strip_comment(line: str) -> str:
    """去掉引號外、前面是空白（或行首）的 # 註解。"""
    quote = ""
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = ""
        elif ch in "'\"" and (i == 0 or line[i - 1] in " \t[,:-"):
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            return line[:i].rstrip()
    return line.rstrip()


def _mini_scalar(v: str, n: int) -> object:
    v = v.strip()
    if v in ("", "~", "null", "Null", "NULL"):
        return None
    if v[0] in "'\"":
        if len(v) < 2 or v[-1] != v[0]:
            raise ValueError(f"第 {n} 行引號沒有成對")
        return v[1:-1]
    if v[0] in "|>":
        raise ValueError(f"第 {n} 行是多行區塊字串（{v[0]}），精簡解析器不支援")
    if v[0] in "{&*!":
        raise ValueError(f"第 {n} 行用了精簡解析器不支援的 YAML 語法（{v[0]}）")
    if v[0] == "[":
        if v[-1] != "]":
            raise ValueError(f"第 {n} 行的 [ ] 清單沒有結束")
        inner = v[1:-1].strip()
        return [_mini_scalar(x, n) for x in inner.split(",")] if inner else []
    return v


def mini_yaml(text: str) -> dict:
    """沒有 PyYAML 時的精簡解析器：「鍵: 值」、「- 清單項目」、一層巢狀「鍵: 值」；其餘寫法丟 ValueError（回 2）。"""
    data: dict[str, object] = {}
    block: str | None = None  # 目前可接清單或巢狀鍵值的頂層鍵
    for n, raw in enumerate(text.splitlines(), 1):
        if "\t" in raw[: len(raw) - len(raw.lstrip())]:
            raise ValueError(f"第 {n} 行用 Tab 縮排")
        line = _strip_comment(raw)
        if not line.strip():
            continue
        indented = line[0] == " "
        s = line.strip()
        if s == "-" or s.startswith("- "):
            if block is None:
                raise ValueError(f"第 {n} 行的清單項目前面沒有鍵")
            cur = data[block]
            if cur is None:
                cur = data[block] = []
            if not isinstance(cur, list):
                raise ValueError(f"第 {n} 行：{block} 已是鍵值對，不能再接清單項目")
            cur.append(_mini_scalar(s[1:], n))
            continue
        m = _MINI_KEY.match(s)
        if not m:
            raise ValueError(f"第 {n} 行不是「鍵: 值」或「- 項目」：{s[:30]}")
        k, v = m.group(1), m.group(2) or ""
        if indented:
            if block is None:
                raise ValueError(f"第 {n} 行縮排的鍵前面沒有上層鍵")
            cur = data[block]
            if cur is None:
                cur = data[block] = {}
            if not isinstance(cur, dict):
                raise ValueError(f"第 {n} 行：{block} 已是清單，不能再接鍵值對")
            if not v.strip():
                raise ValueError(f"第 {n} 行：精簡解析器只支援一層巢狀")
            cur[k] = _mini_scalar(v, n)
            continue
        data[k] = _mini_scalar(v, n)
        block = k if data[k] is None else None
    return data


def read_front_matter(path: Path) -> dict:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise EnvError(f"找不到任務單 {path}") from None
    except (OSError, UnicodeDecodeError) as exc:
        raise EnvError(f"讀不到任務單 {path}：{type(exc).__name__}") from None
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise EnvError(f"{path.name} 開頭不是 YAML 前言（第一行要是 ---）")
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        raise EnvError(f"{path.name} 的 YAML 前言沒有結束的 ---") from None
    body = "\n".join(lines[1:end])
    if yaml is not None:
        try:
            data = yaml.safe_load(body)
        except yaml.YAMLError as exc:
            raise EnvError(f"{path.name} 的 YAML 前言解析失敗：{str(exc).splitlines()[0]}") from None
    else:
        try:
            data = mini_yaml(body)
        except ValueError as exc:
            raise EnvError(f"{path.name} 的 YAML 前言解析失敗（未裝 PyYAML，精簡解析器）：{exc}") from None
    if not isinstance(data, dict):
        raise EnvError(f"{path.name} 的 YAML 前言不是鍵值對")
    return data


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
    return Task(file=path, task_id=task_id, status=status, scope=scope,
                assignee=str(data.get("assignee") or "").strip(), claimed_at=str(data.get("claimed_at") or "").strip())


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
        rep.note(f"{tasks_dir.name}/ 內非任務單（檔名不符且沒有 YAML 前言）略過：{'、'.join(skipped)}")
    ids: dict[str, str] = {}
    for t in tasks:
        if key(t.task_id) in ids:
            rep.env(f"task_id {t.task_id} 重複：{ids[key(t.task_id)]} 與 {t.file.name}")
        ids[key(t.task_id)] = t.file.name
    return tasks


def check_claimed_overlap(tasks: list[Task], rep: Report) -> None:
    claimed = [t for t in tasks if t.status == "claimed"]
    rep.note(f"任務單 {len(tasks)} 張，其中 claimed {len(claimed)} 張：{'、'.join(t.task_id for t in claimed) or '無'}")
    for i, a in enumerate(claimed):
        for b in claimed[i + 1:]:
            for ea in a.scope:
                for eb in b.scope:
                    if not entries_overlap(ea, eb):
                        continue
                    if not ea.is_dir and not eb.is_dir and key(ea.path) in SHARED_INDEX_FILES:
                        rep.note(f"{a.task_id} 與 {b.task_id} 都列了共用索引 {ea.path}（一單一行，不判交集；"
                                 "同一工作樹內勿同時改這個檔）")
                        continue
                    rep.fail(f"{a.task_id} 與 {b.task_id} 的 write_scope 交集：{ea.path} ∩ {eb.path}")


def check_paths(task: Task, changed: list[tuple[str, str]], rep: Report) -> None:
    """changed：(路徑, 來源說明)。同一路徑多個來源只報一次。"""
    rep.note(f"{task.task_id}（status: {task.status}）write_scope：{'、'.join(e.path for e in task.scope)}")
    seen: dict[str, tuple[str, list[str]]] = {}
    for path, src in changed:
        p = norm_path(path)
        if not p:
            continue
        seen.setdefault(key(p), (p, []))[1].append(src)
    rep.note(f"比對 {len(seen)} 個變更路徑")
    for p, srcs in seen.values():
        if any(e.covers(p) for e in task.scope):
            continue
        hint = [e.path for e in task.scope if not e.is_dir and key(p).startswith(key(e.path) + "/")]
        if hint:
            rep.note(f"write_scope 的 {hint[0]} 沒有結尾 /，視為單一檔案；要涵蓋整個資料夾請寫 {hint[0]}/")
        rep.fail(f"{p} 不在 {task.task_id} 的 write_scope（{'、'.join(dict.fromkeys(srcs))}）")


def print_list(tasks: list[Task]) -> None:
    """開工用：列出 open／claimed 任務單（一行一張），其餘狀態只計數。"""
    active = [t for t in tasks if t.status in ("open", "claimed")]
    for t in sorted(active, key=lambda t: (t.status != "claimed", t.file.name)):
        when = f"｜認領 {t.claimed_at}" if t.claimed_at else ""
        print(f"[任務單] {t.status}｜{t.task_id}｜{t.assignee or '（未填 assignee）'}{when}｜{t.file.name}"
              f"｜write_scope：{'、'.join(e.path for e in t.scope)}")
    rest = {s: sum(t.status == s for t in tasks) for s in ("done", "blocked")}
    print(f"[任務單] open {sum(t.status == 'open' for t in tasks)} 張、claimed {sum(t.status == 'claimed' for t in tasks)} 張、"
          f"done {rest['done']} 張、blocked {rest['blocked']} 張")


# ---------------------------------------------------------------- git
def git(root: Path, *args: str) -> str:
    try:
        r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, encoding="utf-8",
                           errors="replace", timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise EnvError(f"執行 git {' '.join(args[:2])} 失敗：{type(exc).__name__}") from None
    if r.returncode != 0:
        msg = (r.stderr.strip().splitlines() or ["（無訊息）"])[0]
        raise EnvError(f"git {' '.join(args[:2])} 回 {r.returncode}：{msg}")
    return r.stdout


def git_toplevel(start: Path) -> Path:
    return Path(git(start, "rev-parse", "--show-toplevel").strip())


def changed_from_status(root: Path) -> list[tuple[str, str]]:
    out = git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames")
    items = []
    for entry in out.split("\0"):
        if len(entry) > 3:
            items.append((entry[3:], f"工作樹 {entry[:2].strip()}"))
    return items


def changed_from_staged(root: Path) -> list[tuple[str, str]]:
    out = git(root, "diff", "--cached", "--name-only", "-z", "--no-renames")
    return [(p, "已暫存") for p in out.split("\0") if p]


def changed_from_base(root: Path, base: str) -> list[tuple[str, str]]:
    try:
        git(root, "rev-parse", "--verify", "--quiet", f"{base}^{{commit}}")
    except EnvError:
        raise EnvError(f"--base {base} 不是這個 repo 裡的 commit") from None
    out = git(root, "diff", "--name-only", "-z", "--no-renames", f"{base}...HEAD")
    return [(p, f"{base} 之後的提交") for p in out.split("\0") if p]


def changed_from_task_commits(root: Path, base: str, head: str, task_id: str, rep: Report) -> list[tuple[str, str]]:
    """派單者驗收：base..head 之間提交訊息含 task_id 的提交改到的檔；一筆都沒有就是沒查成。"""
    try:
        git(root, "rev-parse", "--verify", "--quiet", f"{base}^{{commit}}")
    except EnvError:
        raise EnvError(f"--base {base} 不是這個 repo 裡的 commit") from None
    try:
        git(root, "rev-parse", "--verify", "--quiet", f"{head}^{{commit}}")
    except EnvError:
        raise EnvError(f"--head {head} 不是這個 repo 裡的 commit") from None
    shas = git(root, "log", "--format=%H", "--fixed-strings", f"--grep={task_id}", f"{base}..{head}").split()
    if not shas:
        raise EnvError(f"{base}..{head} 之間沒有提交訊息含 {task_id} 的提交，無從驗收（受派者提交訊息要寫 task_id）")
    rep.note(f"驗收 {len(shas)} 個含 {task_id} 的提交：{'、'.join(s[:7] for s in reversed(shas))}")
    items = []
    for sha in shas:
        out = git(root, "diff-tree", "--no-commit-id", "--name-only", "-r", "-z", "--no-renames", "--root", sha)
        items += [(p, f"提交 {sha[:7]}") for p in out.split("\0") if p]
    return items


# ---------------------------------------------------------------- 主流程
def run_fixture(fx: Path, rep: Report) -> None:
    try:
        task = load_task(fx / "task.md")
    except EnvError as exc:
        rep.env(str(exc))
        task = None
    listing = fx / "changed_paths.txt"
    if not listing.is_file():
        rep.env(f"假資料缺 {listing.name}（取代 git 輸出）")
    elif task is not None:
        lines = listing.read_text(encoding="utf-8-sig").splitlines()
        check_paths(task, [(ln, "假資料") for ln in lines if ln.strip() and not ln.startswith("#")], rep)
    tasks = load_task_dir(fx / "tasks", rep)
    if tasks is not None:
        check_claimed_overlap(tasks, rep)


def run_real(args: argparse.Namespace, rep: Report) -> None:
    try:
        root = git_toplevel(args.repo or Path.cwd())
    except EnvError as exc:
        rep.env(f"不在 git repo 內：{exc}")
        return
    if args.task:
        try:
            task = load_task(args.task)
            if args.accept:
                changed = changed_from_task_commits(root, args.base, args.head or "HEAD", task.task_id, rep)
            else:
                changed = changed_from_staged(root) if args.staged else changed_from_status(root)
                if args.base:
                    changed += changed_from_base(root, args.base)
        except EnvError as exc:
            rep.env(str(exc))
        else:
            check_paths(task, changed, rep)
    if args.all_claimed or args.static or args.list:
        tasks = load_task_dir(args.tasks_dir or root / TASKS_REL, rep)
        if tasks is not None:
            if args.list:
                print_list(tasks)
            check_claimed_overlap(tasks, rep)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("task", nargs="?", type=Path, help="任務單路徑（docs/agent-tasks/*.md）")
    ap.add_argument("--base", help="另比對 BASE...HEAD 之間提交改到的檔")
    ap.add_argument("--staged", action="store_true", help="只比對已暫存的檔（取代工作樹狀態）")
    ap.add_argument("--accept", action="store_true",
                    help="派單者驗收：只比對 --base..--head 之間提交訊息含 task_id 的提交，不看工作樹")
    ap.add_argument("--head", help="--accept 的範圍終點（預設 HEAD；派單者已有含 task_id 的後續提交時，填受派者最後一個提交）")
    ap.add_argument("--all-claimed", action="store_true", help="檢查所有 claimed 任務單的 write_scope 交集")
    ap.add_argument("--static", action="store_true", help="驗證任務單格式＋claimed 交集，不看 git 狀態")
    ap.add_argument("--list", action="store_true", help="開工用：列出 open／claimed 任務單，並做 --all-claimed 檢查")
    ap.add_argument("--tasks-dir", type=Path, help=f"任務單資料夾（預設 <repo>/{TASKS_REL}）")
    ap.add_argument("--repo", type=Path, help="repo 位置（預設目前目錄）")
    ap.add_argument("--fixture-dir", type=Path, help="以假資料取代真實任務單與 git 輸出")
    args = ap.parse_args(argv)
    if not (args.task or args.all_claimed or args.static or args.list or args.fixture_dir):
        ap.error("要給任務單路徑，或 --list／--all-claimed／--static／--fixture-dir 其中之一")
    if args.static and (args.task or args.base or args.staged):
        ap.error("--static 不看 git 狀態，不能和任務單、--base、--staged 一起用")
    if (args.base or args.staged) and not args.task:
        ap.error("--base／--staged 要搭配任務單路徑")
    if args.accept and not (args.task and args.base) or args.accept and args.staged:
        ap.error("--accept 要搭配任務單路徑與 --base，且不能和 --staged 一起用")
    if args.head and not args.accept:
        ap.error("--head 只能和 --accept 一起用")
    rep = Report()
    if args.fixture_dir:
        run_fixture(args.fixture_dir, rep)
        title = "check_scope --fixture-dir"
    else:
        run_real(args, rep)
        title = "check_scope --static" if args.static else "check_scope"
    rep.print(title)
    return rep.code()


if __name__ == "__main__":
    raise SystemExit(main())
