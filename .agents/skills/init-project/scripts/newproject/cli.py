"""讀指令、印結果。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from wrapup.errors import StopError

from . import flow, place, publish
from .spec import Spec

HELP = """建立新專案，或替舊專案補齊缺少的檔。已經有的檔一律不覆蓋。

  不加 --go    只預覽，什麼都不動
  --go         建立骨架、門禁、文件地圖、駕駛艙，並做第一次提交
  --github     再建立「私有」的 GitHub repo 並推上去（要先得到使用者同意）
"""
TRAITS = {
    "kb": "知識庫專案：多三個資料夾，原始資料鎖成唯讀",
    "edu": "教學 App：加上只收班級＋座號的規定和驗收條件",
    "files": "有非私密的大檔，要放 Google 雲端硬碟",
    "loop": "加上自動修復迴圈 scripts/run_loop.py",
    "mcp": "加上專案自己的 MCP 設定範例",
}


def _parse(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=HELP, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("name", help="專案名稱，給人看的，可以用中文")
    parser.add_argument("--repo", required=True, help="英文代號，資料夾和 GitHub 用，例如 my-app")
    parser.add_argument("--goal", required=True, help="一段話：解決誰的什麼問題、交付什麼")
    parser.add_argument("--full", action="store_true", help="完整規模（多技術規格和審查員）")
    for trait, about in TRAITS.items():
        parser.add_argument(f"--{trait}", action="store_true", help=about)
    parser.add_argument("--path", type=Path, help="專案資料夾，預設是 ~/Projects/<英文代號>")
    parser.add_argument("--owner", default="", help="GitHub 帳號，預設用 gh 登入的那個")
    parser.add_argument("--sign", default="", help="提交的署名，例如「Claude <noreply@…>」")
    parser.add_argument("--go", action="store_true", help="真的建立")
    parser.add_argument("--github", action="store_true", help="建立私有 GitHub repo 並推送")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """程式進入點。

    Args:
        argv: 指令參數；None 就用命令列的。

    Returns:
        結束碼：0 全部成功，1 停下了，3 專案建好了但有附加項目沒做成。
    """
    for stream in (sys.stdout, sys.stderr):  # Windows 終端機預設不是 UTF-8，印中文會壞
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    args = _parse(argv)
    given = (args.path or place.default_root(args.repo)).expanduser().absolute()
    if place.is_link(given):
        print(f"[停下] {given} 是連到別處的捷徑，請直接給真正的位置：{given.resolve()}")
        return 1
    root = given.resolve()
    traits = frozenset(trait for trait in TRAITS if getattr(args, trait))
    scale = "full" if args.full else "lightweight"
    spec = Spec(args.name, args.repo, args.goal, root, scale, traits)
    options = flow.Options(args.go, args.github, args.owner or publish.account(), args.sign)
    try:
        problems = flow.create(spec, options, print)
    except StopError as error:
        print(f"[停下] {error}")
        return 1
    if problems:
        print("[注意] 專案建好了，但這些沒有做成，修好後再跑一次同樣的指令就會補上：")
        print(*(f"  {text}" for text in problems), sep="\n")
        return 3
    return 0
