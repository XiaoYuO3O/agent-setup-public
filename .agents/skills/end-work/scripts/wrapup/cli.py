"""讀指令、印結果。實際的工作都在別的檔案。"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from . import flow, gitrepo, phone, settings, skills, summary
from .errors import StopError

HELP = """AI 只寫一份摘要，其餘固定步驟由程式做。

  look <專案>                          看現況：分支、落後或領先、改了哪些檔
  go <專案> 摘要.md --dry              跑檢查並預覽，不寫任何檔
  go <專案> 摘要.md [--push]           真的收工；其他要提交的檔用 --only a b 或 --all
  skills <專案> <技能...> [--go]       全域技能同步到各處和 chezmoi；不加 --go 只預覽
  phone [--go]                         只把卡片複製到 iPhone；不加 --go 只預覽

摘要格式（用不到的段落不用寫）：
  標題：類型(範圍): 一句話說做了什麼（類型用 feat、fix、docs、refactor、test、chore）
  署名：模型名字 <email>
  ## 完成
  - 做了什麼（檢查結果）
  ## 失敗 ／ ## 受阻 ／ ## 未驗證 ／ ## 下一步
  - 會加進交接單對應的段落
  ## 解決
  - 交接單裡已經解決的那一條，抄其中一小段
"""


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=HELP, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    look = commands.add_parser("look")
    look.add_argument("project")
    go = commands.add_parser("go")
    go.add_argument("project")
    go.add_argument("summary", type=Path)
    go.add_argument("--only", nargs="+", default=[])
    go.add_argument("--all", action="store_true", dest="everything")
    go.add_argument("--push", action="store_true")
    go.add_argument("--dry", action="store_true")
    sync = commands.add_parser("skills")
    sync.add_argument("project")
    sync.add_argument("skills", nargs="+")
    sync.add_argument("--sign", default="")
    sync.add_argument("--go", action="store_true")
    copy = commands.add_parser("phone")
    copy.add_argument("--go", action="store_true")
    return parser


def _look(args: argparse.Namespace) -> None:
    root = settings.load_project(args.project).path
    branch, behind, ahead = gitrepo.position(root)
    files = gitrepo.changed(root)
    last = gitrepo.git(root, "log", "-1", "--format=%h %cs %s").strip()
    print(f"{args.project}｜{branch}｜落後 {behind}、領先 {ahead}｜沒提交 {len(files)} 個｜{last}")
    for name in files[:30]:
        print(f"  {name}")


def _go(args: argparse.Namespace) -> None:
    project, text = settings.load_project(args.project), summary.load(args.summary)
    options = flow.Options(args.only, args.everything, args.push, args.dry)
    settings.LOGS.mkdir(parents=True, exist_ok=True)
    path = settings.LOGS / f"{time.strftime('%Y%m%d-%H%M%S')} {args.project}.log"
    print(f"=== {args.project}{'（預覽）' if args.dry else ''} ===")
    with path.open("w", encoding="utf-8", newline="\n") as file:
        flow.wrap_up(project, text, options, print, lambda line: file.write(line + "\n"))
    print(f"=== 完成，詳細輸出：{path} ===")


def _skills(args: argparse.Namespace) -> None:
    print(f"=== 同步技能{'' if args.go else '（預覽）'} ===")
    skills.sync(settings.load_project(args.project), args.skills, args.sign, args.go, print)


def _phone(args: argparse.Namespace) -> None:
    job = phone.copy if args.go else phone.make_plan
    plan = job(settings.find_vault(), settings.phone_vault(), settings.LOGS / "iPhone")
    print(f"=== {'複製完成，逐檔核對一致' if args.go else '只是預覽，沒有寫任何檔'} ===")
    print(
        f"  全部 {len(plan.cards)} 個，要寫 {len(plan.write)} 個，來源已刪 {len(plan.removed)} 個"
    )
    for title, names in (
        ("手機上被改過", plan.edited_on_phone),
        ("手機上多出來的", plan.extra_on_phone),
        ("不是卡片所以沒複製", plan.skipped),
    ):
        if names:
            print(f"  {title} {len(names)} 個：{names[:10]}")


def main(argv: list[str] | None = None) -> int:
    """程式進入點。

    Args:
        argv: 指令參數；None 就用命令列的。

    Returns:
        結束碼，0 是成功，1 是停下。
    """
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    args = _parser().parse_args(argv)
    try:
        {"look": _look, "go": _go, "skills": _skills, "phone": _phone}[args.command](args)
    except StopError as reason:
        print(f"[停下] {reason}")
        return 1
    return 0
