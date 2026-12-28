"""調研交件檢核：research/antigravity_raw/D<n>.json 的格式、欄位完整度與配額。

只查格式與配額，不判斷內容真假（真假由派單者審核時重開原文抽驗，見 project-kickoff
references/review-checklist.md）。輸出只印檔名、id_local 與數字，不印標題或主張內文：
任何欄位都假設可能被貼進內容。

用法（Windows 用 python，macOS 用 python3）：
  python -X utf8 check_raw.py                 # 只驗 research/antigravity_raw/ 現有的 D*.json；沒有檔就印用法回 0
  python -X utf8 check_raw.py --dims 9        # 要求 D1–D9 都在（缺檔回 2）
  python -X utf8 check_raw.py --dir research/raw --profile paper --min-sources 4 \
      --recent-since 2023 --min-recent-ratio 0.3 --spec-refs "S1-S9,R1-R7"
  python -X utf8 check_raw.py --self-test     # 每條規則各一筆故意不合格的假資料，斷言輸出含該規則訊息

調研型別（--profile，對應 project-kickoff 調研單三型）：
  paper      論文：全體至少 1 筆 survey、1 筆 counterexample，近年來源比例預設 ≥ 0.30
  solutions  現成方案與授權：不要求綜述與近年比例
  naming     命名與相容性防撞：不要求綜述與近年比例
  三型共通：type 為 product／code／dataset／model 的來源必填 license 與 license_url。

結束碼：0 通過（或不帶參數且沒有檔）；1 有不合格項；2 沒查成（指定的目錄或檔案不存在、JSON 壞掉）——2 不得當成通過。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional, Sequence

from .check import run
from .rules import (
    DEFAULT_REL_DIR,
    PROFILES,
    THIS_YEAR,
    Config,
    discover_dims,
    parse_codes,
    parse_dims,
)
from .selftest import self_test


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--self-test", action="store_true", help="跑自測（假資料，不讀專案檔）")
    ap.add_argument("--dir", type=Path, help=f"交件目錄（預設 {DEFAULT_REL_DIR.as_posix()}）")
    ap.add_argument("--dims", help="要求的維度：'9'＝D1–D9，或 'D1,D3'；不給就只驗現有檔")
    ap.add_argument(
        "--profile", choices=sorted(PROFILES), default="paper", help="調研型別（預設 paper）"
    )
    ap.add_argument("--min-sources", type=int, default=4, help="每個維度最少來源數（預設 4）")
    ap.add_argument(
        "--recent-since", type=int, default=THIS_YEAR - 3, help=f"近年起點（預設 {THIS_YEAR - 3}）"
    )
    ap.add_argument(
        "--min-recent-ratio", type=float, help="近年來源比例下限（預設依 profile；0 表示不檢查）"
    )
    ap.add_argument(
        "--year-max", type=int, default=THIS_YEAR, help=f"year 上限（預設 {THIS_YEAR}）"
    )
    ap.add_argument("--spec-refs", help="允許的 spec_refs 代號，例：'S1-S9,R1-R7'；不給就不限代號")
    return ap


def main(argv: Optional[Sequence[str]] = None, cwd: Optional[Path] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    args = build_parser().parse_args(argv)
    if args.self_test:
        return self_test(main)
    base = cwd or Path.cwd()
    raw_dir = args.dir if args.dir is not None else base / DEFAULT_REL_DIR
    if args.dir is not None and not raw_dir.is_absolute():
        raw_dir = base / raw_dir
    prof = PROFILES[args.profile]
    try:
        cfg = Config(
            min_sources=args.min_sources,
            recent_since=args.recent_since,
            min_recent_ratio=prof["min_recent_ratio"]
            if args.min_recent_ratio is None
            else args.min_recent_ratio,
            year_max=args.year_max,
            required_categories=tuple(prof["required_categories"]),
            allowed_codes=parse_codes(args.spec_refs) if args.spec_refs else None,
        )
        dims = parse_dims(args.dims) if args.dims else discover_dims(raw_dir)
    except ValueError as exc:
        print(f"[環境錯誤] 參數不對：{exc}")
        return 2
    if not dims:
        if not argv:  # Stop hook 等不帶參數的呼叫：沒有交件就沒有東西要驗
            print(
                f"[提示] 找不到 {DEFAULT_REL_DIR.as_posix()}/D<n>.json，沒有東西要驗（Exit 0）。"
                "用法：check_raw.py [--dir 目錄] [--dims 9] [--profile paper|solutions|naming] | --self-test"
            )
            return 0
        print(f"[環境錯誤] {raw_dir} 沒有 D<n>.json")
        return 2
    return run(raw_dir, dims, cfg)
