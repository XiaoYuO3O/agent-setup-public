"""讀指令、決定順序、印結果。實際的工作都在別的檔案。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from xml.etree import ElementTree

from . import vault
from .checks import check, stale, steps_from
from .config import Config, load
from .documents import list_docs
from .draft import draft
from .picture import picture
from .topics import parse_map

ROOT = Path(__file__).resolve().parents[2]
HELP = """檢查 docs/MAP.md、產生 Obsidian 卡片和全貌圖。

  --draft        列出還沒登記的文件，印成可以貼進地圖的表格列
  --check        漏登記、重複登記、壞連結、走不到，有一項就是結束碼 1
  --stale        提醒：反引號裡寫的 .md 路徑已經搬走（不擋）
  --cards        重畫 docs/MAP.svg，檢查過了才更新 Obsidian 卡片
  --check-cards  卡片是不是最新、內容有沒有超出標題、主題、路徑、連結
"""


def _parse(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=HELP, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    for name in ("draft", "check", "stale", "cards", "check-cards"):
        parser.add_argument(f"--{name}", action="store_true")
    parser.add_argument("--vault", type=Path, help="Obsidian 庫的位置；不給就找 Google Drive")
    return parser.parse_args(argv)


def _draw(root: Path, cfg: Config) -> bytes | None:
    # 圖是附加的：畫不出來就沿用舊圖，檢查和卡片照做，最後的結束碼會是 1
    try:
        svg = picture(root, cfg).encode("utf-8")
        ElementTree.fromstring(svg)  # 格式不對的圖打不開，不能蓋掉舊的
        (root / cfg.map).with_suffix(".svg").write_bytes(svg)
    except (OSError, ValueError, ArithmeticError, LookupError, SyntaxError) as error:
        print(f"  [FAIL] 全貌圖沒畫成，沿用舊圖，其他照做：{error!r}")
        return None
    return svg


def _sync_cards(root: Path, cfg: Config, given: Path | None, write: bool) -> int:
    svg = _draw(root, cfg) if write else None
    docs = [d.path for t in parse_map(root, cfg) for d in t.docs]
    if missing := [path for path in docs if not (root / path).is_file()]:
        print("  [FAIL] 這台電腦少了還沒提交的檔，卡片會不完整，請在有這些檔的電腦產生：")
        print(*(f"    {path}" for path in missing), sep="\n")
        return 1
    place = vault.find_vault(given)
    if not place:
        print("  [FAIL] 找不到 Obsidian 庫（Google Drive 沒開？）")
        return 1
    if write:
        total, changed = vault.write_cards(place, root, cfg)
        if svg:
            vault.write_picture(place, cfg, svg)
        print(f"  卡片 {total} 張，更新 {changed} 張" + ("；全貌圖已重畫" if svg else ""))
    bad = vault.check_cards(place, root, cfg)
    print(*(f"  [FAIL] {x}" for x in bad), sep="\n") if bad else print(
        "  卡片都是最新的，連結都找得到"
    )
    return 1 if bad or (write and not svg) else 0


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    """程式進入點。

    Args:
        argv: 指令參數；None 就用命令列的。
        root: 專案資料夾。

    Returns:
        結束碼，0 是通過。
    """
    for stream in (sys.stdout, sys.stderr):  # Windows 終端機預設不是 UTF-8，印中文會壞
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    args, cfg = _parse(argv), load(root)
    if args.draft:
        print(draft(root, cfg))
        return 0
    picture_path = (root / cfg.map).with_suffix(".svg")
    if args.cards and not picture_path.is_file():
        _draw(root, cfg)  # 地圖自己連到這張圖，第一次要先畫，不然會被當成壞連結
    files = list_docs(root, cfg)
    if args.stale:
        old = stale(root, cfg, files)
        print(f"反引號裡的舊路徑 {len(old)} 處", *(f"  {x}" for x in old), sep="\n")
        return 0
    if bad := check(root, cfg, files):
        print("=== 文件地圖：FAIL ===", *(f"  [FAIL] {x}" for x in bad), sep="\n")
        return 1
    farthest = max(steps_from(root, cfg, files).values())
    print("=== 文件地圖：PASS ===")
    print(f"  {len(files)} 份文件都登記一次、壞連結 0、最遠 {farthest} 步")
    if not (args.cards or args.check_cards):
        return 0
    try:
        return _sync_cards(root, cfg, args.vault, write=args.cards)
    except OSError as error:  # 雲端硬碟斷線、檔案被別的程式開著
        print(f"  [FAIL] 地圖本身沒問題，但卡片沒有讀寫成功：{error}")
        return 1
