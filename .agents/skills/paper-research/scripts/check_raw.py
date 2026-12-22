#!/usr/bin/env python3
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
import contextlib
import io
import json
import re
import sys
import tempfile
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

DEFAULT_REL_DIR = Path("research") / "antigravity_raw"
THIS_YEAR = date.today().year

SOURCE_TYPES = {"paper", "patent", "report", "law", "product", "code", "dataset", "model", "work"}
CATEGORIES = {
    "classic", "sota", "survey", "counterexample", "benchmark", "law", "prior_art",
    "alternative", "license", "conflict", "dependency",
}
LICENSED_TYPES = {"product", "code", "dataset", "model"}
PROFILES: Dict[str, Dict[str, Any]] = {
    "paper": {"required_categories": ("survey", "counterexample"), "min_recent_ratio": 0.30},
    "solutions": {"required_categories": (), "min_recent_ratio": 0.0},
    "naming": {"required_categories": (), "min_recent_ratio": 0.0},
}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ID_RE = re.compile(r"^D(\d+)-(\d+)$")
FILE_RE = re.compile(r"^D(\d+)\.json$")


@dataclass
class Config:
    min_sources: int = 4
    recent_since: int = THIS_YEAR - 3
    min_recent_ratio: float = 0.30
    year_min: int = 1900
    year_max: int = THIS_YEAR
    required_categories: Tuple[str, ...] = ("survey", "counterexample")
    allowed_codes: Optional[Set[str]] = field(default=None)


def _nonempty_str(v: Any) -> bool:
    return isinstance(v, str) and v.strip() != ""


def _http(v: Any) -> bool:
    return isinstance(v, str) and v.startswith(("http://", "https://"))


def parse_codes(spec: str) -> Set[str]:
    """'S1-S9,R1-R7,M2' → {'S1',…,'S9','R1',…,'R7','M2'}；範圍也可寫 'S1-9'。"""
    out: Set[str] = set()
    for part in (p.strip() for p in spec.split(",")):
        if not part:
            continue
        m = re.fullmatch(r"([A-Za-z_]*)(\d+)-(?:\1)?(\d+)", part)
        if m:
            lo, hi = int(m.group(2)), int(m.group(3))
            if lo > hi:
                raise ValueError(f"代號範圍顛倒：{part}")
            out.update(f"{m.group(1)}{i}" for i in range(lo, hi + 1))
        else:
            out.add(part)
    return out


def parse_dims(spec: str) -> List[str]:
    """'9' → D1…D9；'D1,D3' → [D1, D3]。"""
    spec = spec.strip()
    if spec.isdigit():
        return [f"D{i}" for i in range(1, int(spec) + 1)]
    dims = [d.strip() for d in spec.split(",") if d.strip()]
    for d in dims:
        if not re.fullmatch(r"D\d+", d):
            raise ValueError(f"維度要寫成 D<n>：{d}")
    return dims


def discover_dims(raw_dir: Path) -> List[str]:
    if not raw_dir.is_dir():
        return []
    nums = sorted(int(m.group(1)) for p in raw_dir.iterdir() if (m := FILE_RE.match(p.name)))
    return [f"D{n}" for n in nums]


def check_source(dim: str, idx: int, s: Dict[str, Any], seen: Set[str], cfg: Config) -> List[str]:
    errs: List[str] = []
    sid = s.get("id_local")
    m = ID_RE.match(sid) if isinstance(sid, str) else None
    # 標籤只用合格的 id_local 或位置序號，不把欄位原文印出來
    tag = f"{dim}:{sid}" if m else f"{dim}:第{idx}筆"
    if not m or f"D{m.group(1)}" != dim:
        errs.append(f"{tag} id_local 須為 {dim}-<序號>")
    elif sid in seen:
        errs.append(f"{tag} id_local 重複")
    if isinstance(sid, str):
        seen.add(sid)
    for key in ("title", "authors", "venue", "relevance_zh", "reason_zh"):
        if not _nonempty_str(s.get(key)):
            errs.append(f"{tag} 缺 {key}")
    year = s.get("year")
    if isinstance(year, bool) or not isinstance(year, int) or not (cfg.year_min <= year <= cfg.year_max):
        errs.append(f"{tag} year 須為 {cfg.year_min}–{cfg.year_max} 的整數")
    if not _http(s.get("url")):
        errs.append(f"{tag} url 須為 http(s) 連結")
    if not _http(s.get("verified_by")):
        errs.append(f"{tag} verified_by 須為官方紀錄連結（arXiv API／OpenAlex／Crossref／ACL Anthology／專利局／法規資料庫／授權頁）")
    stype = s.get("type")
    if stype not in SOURCE_TYPES:
        errs.append(f"{tag} type 不在允許值")
    if s.get("category") not in CATEGORIES:
        errs.append(f"{tag} category 不在允許值")
    if not (isinstance(s.get("accessed"), str) and DATE_RE.match(s["accessed"])):
        errs.append(f"{tag} accessed 須為 YYYY-MM-DD 查閱日")
    if not isinstance(s.get("adopt"), bool):
        errs.append(f"{tag} adopt 須為 true/false")
    claims = s.get("key_claims")
    if not isinstance(claims, list) or not claims:
        errs.append(f"{tag} key_claims 至少 1 條")
    else:
        for i, c in enumerate(claims, 1):
            if not (isinstance(c, dict) and _nonempty_str(c.get("text_zh")) and _nonempty_str(c.get("evidence"))):
                errs.append(f"{tag} key_claims 第 {i} 條缺 text_zh 或 evidence（章節／表號／頁碼）")
    refs = s.get("spec_refs")
    if not isinstance(refs, list):
        errs.append(f"{tag} spec_refs 須為清單")
    else:
        if s.get("adopt") is True and not refs:
            errs.append(f"{tag} adopt=true 時 spec_refs 至少 1 項（對到需求規格或 rubric 的哪一條）")
        if cfg.allowed_codes is not None:
            bad = [r for r in refs if not (isinstance(r, str) and r in cfg.allowed_codes)]
            if bad:
                errs.append(f"{tag} spec_refs 有 {len(bad)} 個代號不在允許的代號清單")
    if stype == "patent":
        pm = s.get("patent_meta")
        need = ("number", "assignee", "filing_date", "legal_status")
        if not (isinstance(pm, dict) and all(_nonempty_str(pm.get(k)) for k in need)):
            errs.append(f"{tag} 專利須填 patent_meta 的 {', '.join(need)}（查不到寫「原文未載」）")
    if stype in LICENSED_TYPES:
        if not (_nonempty_str(s.get("license")) and _http(s.get("license_url"))):
            errs.append(f"{tag} type={stype} 須填 license 與 license_url（授權頁連結；查不到 license 寫「原文未載」）")
    return errs


def check_dimension(dim: str, data: Any, seen: Set[str], cfg: Config) -> Tuple[List[str], List[Dict[str, Any]]]:
    errs: List[str] = []
    if not isinstance(data, dict):
        return [f"{dim} 頂層須為物件"], []
    for key in ("dimension", "summary_zh"):
        if not _nonempty_str(data.get(key)):
            errs.append(f"{dim} 缺 {key}")
    for key, min_len in (("sources", cfg.min_sources), ("not_adopted", 0), ("design_implications", 1),
                         ("rdq_candidates", 0), ("pitfalls", 1)):
        v = data.get(key)
        if not isinstance(v, list):
            errs.append(f"{dim} {key} 須為清單")
        elif len(v) < min_len:
            errs.append(f"{dim} {key} 至少 {min_len} 項（目前 {len(v)}）")
    sources = data.get("sources") if isinstance(data.get("sources"), list) else []
    for idx, s in enumerate(sources, 1):
        if isinstance(s, dict):
            errs.extend(check_source(dim, idx, s, seen, cfg))
        else:
            errs.append(f"{dim} sources 內有非物件項目（第 {idx} 筆）")
    not_adopted = data.get("not_adopted") if isinstance(data.get("not_adopted"), list) else []
    for i, n in enumerate(not_adopted, 1):
        if not (isinstance(n, dict) and all(_nonempty_str(n.get(k)) for k in ("title", "type", "reason_zh"))
                and _http(n.get("url")) and isinstance(n.get("accessed"), str) and DATE_RE.match(n["accessed"])):
            errs.append(f"{dim} not_adopted 第 {i} 項缺 title／type／url／accessed／reason_zh")
    return errs, [s for s in sources if isinstance(s, dict)]


def run(raw_dir: Path, dims: Sequence[str], cfg: Config) -> int:
    missing = [d for d in dims if not (raw_dir / f"{d}.json").is_file()]
    if missing:
        print(f"[環境錯誤] 缺檔：{', '.join(missing)}（目錄 {raw_dir}）")
        return 2
    errs: List[str] = []
    all_sources: List[Dict[str, Any]] = []
    seen: Set[str] = set()
    for d in dims:
        try:
            data = json.loads((raw_dir / f"{d}.json").read_text(encoding="utf-8-sig"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            print(f"[環境錯誤] {d}.json 無法解析：{type(exc).__name__} 第 {getattr(exc, 'lineno', '?')} 行")
            return 2
        e, srcs = check_dimension(d, data, seen, cfg)
        errs.extend(e)
        all_sources.extend(srcs)
        n_adopt = sum(1 for s in srcs if s.get("adopt") is True)
        n_not = len(data.get("not_adopted") or []) if isinstance(data, dict) and isinstance(data.get("not_adopted"), list) else 0
        print(f"[統計] {d}：來源 {len(srcs)} 筆（採用 {n_adopt}）、未採用 {n_not} 筆")

    cats = {s.get("category") for s in all_sources}
    for need in cfg.required_categories:
        if need not in cats:
            errs.append(f"全體 至少要有 1 筆 category={need}")
    years = [s.get("year") for s in all_sources if isinstance(s.get("year"), int) and not isinstance(s.get("year"), bool)]
    recent = sum(1 for y in years if y >= cfg.recent_since)
    ratio = recent / len(years) if years else 0.0
    print(f"[統計] 全體：來源 {len(all_sources)} 筆，{cfg.recent_since} 年以後 {recent} 筆（比例 {ratio:.4f}）")
    # 用原值判定，四捨五入只在顯示時做
    if cfg.min_recent_ratio > 0 and ratio < cfg.min_recent_ratio:
        errs.append(f"全體 {cfg.recent_since} 年以後來源比例 {ratio:.4f} 低於 {cfg.min_recent_ratio}")

    for e in errs:
        print(f"[不合格] {e}")
    if errs:
        print(f"[FAIL] 共 {len(errs)} 項不合格")
        return 1
    print("[PASS] 交件格式與配額全部通過（內容真假待派單者重開原文抽驗）")
    return 0


# ---------------- 自測：每條規則一筆故意不合格的假資料 ----------------
SELF_TEST_DIMS = ["D1", "D2", "D3"]


def _good_source(dim: str, n: int, year: int, category: str) -> Dict[str, Any]:
    return {
        "id_local": f"{dim}-{n}", "title": "假標題", "authors": "假作者", "year": year, "venue": "假會議",
        "url": "https://example.org/a", "verified_by": "https://api.openalex.org/works/x", "type": "paper",
        "category": category, "accessed": "2026-12-21", "adopt": True, "reason_zh": "假理由",
        "relevance_zh": "假關聯", "spec_refs": ["S1"],
        "key_claims": [{"text_zh": "假主張", "evidence": "Sec 1"}], "patent_meta": None,
    }


def _good_dim(dim: str, n_sources: int = 4) -> Dict[str, Any]:
    cats = ["survey", "counterexample", "sota", "classic"]
    return {
        "dimension": dim, "summary_zh": "假摘要",
        "sources": [_good_source(dim, i + 1, THIS_YEAR - 1 if i % 2 else 2019, cats[i % 4]) for i in range(n_sources)],
        "not_adopted": [], "design_implications": ["假"], "rdq_candidates": [], "pitfalls": ["假"],
    }


def _src(d: Dict[str, Any], dim: str = "D1", i: int = 0) -> Dict[str, Any]:
    return d[dim]["sources"][i]


SENTINEL = "不該出現在輸出的機密標題"
Mutator = Callable[[Dict[str, Any]], Any]


def self_test_cases() -> List[Tuple[str, Mutator, int, str, Dict[str, Any]]]:
    """(名稱, 突變, 預期結束碼, 輸出必含的規則訊息, Config 覆寫)。"""
    codes = {"allowed_codes": {"S1", "R1"}}
    return [
        ("合格基準", lambda d: None, 0, "[PASS]", {}),
        ("合格基準（限定代號）", lambda d: None, 0, "[PASS]", codes),
        ("頂層不是物件", lambda d: d.__setitem__("D2", []), 1, "D2 頂層須為物件", {}),
        ("缺 summary_zh", lambda d: d["D2"].update(summary_zh=""), 1, "D2 缺 summary_zh", {}),
        ("清單欄位型別錯", lambda d: d["D2"].update(design_implications="假"), 1, "design_implications 須為清單", {}),
        ("來源不足", lambda d: d["D3"].update(sources=d["D3"]["sources"][:2]), 1, "sources 至少 4 項", {}),
        ("sources 內非物件", lambda d: d["D3"]["sources"].append("字串"), 1, "sources 內有非物件項目", {}),
        ("id 對錯維度", lambda d: _src(d, "D2").update(id_local="D3-99"), 1, "id_local 須為 D2-<序號>", {}),
        ("id 重複", lambda d: _src(d, "D1", 1).update(id_local="D1-1"), 1, "id_local 重複", {}),
        ("缺必填文字欄位", lambda d: _src(d).update(venue=""), 1, "缺 venue", {}),
        ("年份越界", lambda d: _src(d).update(year=THIS_YEAR + 5), 1, "year 須為", {}),
        ("年份是布林", lambda d: _src(d).update(year=True), 1, "year 須為", {}),
        ("url 不是連結", lambda d: _src(d).update(url="原文在書上"), 1, "url 須為 http(s)", {}),
        ("verified_by 不是連結", lambda d: _src(d).update(verified_by=""), 1, "verified_by 須為官方紀錄連結", {}),
        ("type 不在允許值", lambda d: _src(d).update(type="blog"), 1, "type 不在允許值", {}),
        ("category 不在允許值", lambda d: _src(d).update(category="misc"), 1, "category 不在允許值", {}),
        ("查閱日格式", lambda d: _src(d).update(accessed="12/21"), 1, "accessed 須為 YYYY-MM-DD", {}),
        ("adopt 不是布林", lambda d: _src(d).update(adopt="yes"), 1, "adopt 須為 true/false", {}),
        ("key_claims 空", lambda d: _src(d).update(key_claims=[]), 1, "key_claims 至少 1 條", {}),
        ("缺 evidence", lambda d: _src(d)["key_claims"][0].update(evidence=""), 1, "key_claims 第 1 條缺", {}),
        ("spec_refs 不是清單", lambda d: _src(d).update(spec_refs="S1"), 1, "spec_refs 須為清單", {}),
        ("採用但沒對到規格", lambda d: _src(d).update(spec_refs=[]), 1, "spec_refs 至少 1 項", {}),
        ("代號不在清單", lambda d: _src(d).update(spec_refs=["S99"]), 1, "不在允許的代號清單", codes),
        ("專利缺欄位", lambda d: _src(d).update(type="patent", patent_meta={"number": "X"}), 1, "專利須填 patent_meta", {}),
        ("授權缺欄位", lambda d: _src(d).update(type="code", license="MIT"), 1, "須填 license 與 license_url", {}),
        ("未採用缺欄位", lambda d: d["D1"]["not_adopted"].append({"title": "假"}), 1, "not_adopted 第 1 項缺", {}),
        ("沒有綜述", lambda d: [s.update(category="sota") for k in d for s in d[k]["sources"] if s["category"] == "survey"],
         1, "category=survey", {}),
        ("沒有反例", lambda d: [s.update(category="sota") for k in d for s in d[k]["sources"] if s["category"] == "counterexample"],
         1, "category=counterexample", {}),
        ("近年比例不足", lambda d: [s.update(year=2010) for k in d for s in d[k]["sources"]], 1, "年以後來源比例", {}),
    ]


def _run_case(mutate: Mutator, cfg: Config) -> Tuple[int, str]:
    with tempfile.TemporaryDirectory() as tmp:
        data: Dict[str, Any] = {d: _good_dim(d) for d in SELF_TEST_DIMS}
        mutate(data)
        for d, v in data.items():
            (Path(tmp) / f"{d}.json").write_text(json.dumps(v, ensure_ascii=False), encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = run(Path(tmp), SELF_TEST_DIMS, cfg)
        return code, buf.getvalue()


def _capture(fn: Callable[[], int]) -> Tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = fn()
    return code, buf.getvalue()


def self_test() -> int:
    """每條規則各放一筆故意不合格的假資料，斷言結束碼與輸出含該規則的訊息（不只斷言回 1）。"""
    failed = 0

    def report(name: str, ok: bool, code: int, want: int) -> None:
        nonlocal failed
        failed += 0 if ok else 1
        print(f"[自測] {'OK ' if ok else 'NG '} {name}：Exit {code}（預期 {want}）")

    for name, mutate, want_code, want_msg, overrides in self_test_cases():
        code, out = _run_case(mutate, replace(Config(), **overrides))
        report(name, code == want_code and want_msg in out, code, want_code)

    # 輸出不帶內容：不合格來源的標題是機密字串，輸出不得出現
    code, out = _run_case(lambda d: _src(d).update(title=SENTINEL, year=1), Config())
    report("輸出不帶標題內容", code == 1 and SENTINEL not in out, code, 1)
    code, out = _run_case(lambda d: _src(d).update(id_local=SENTINEL), Config())
    report("壞 id_local 不回顯", code == 1 and SENTINEL not in out and "D1:第1筆" in out, code, 1)

    with tempfile.TemporaryDirectory() as tmp:
        code, out = _capture(lambda: run(Path(tmp), SELF_TEST_DIMS, Config()))
        report("指定維度缺檔回 2", code == 2 and "缺檔" in out, code, 2)
        (Path(tmp) / "D1.json").write_text("{壞掉", encoding="utf-8")
        code, out = _capture(lambda: run(Path(tmp), ["D1"], Config()))
        report("JSON 壞掉回 2", code == 2 and "無法解析" in out, code, 2)
    with tempfile.TemporaryDirectory() as tmp:
        code, out = _capture(lambda: main([], cwd=Path(tmp)))
        report("不帶參數且沒有檔回 0", code == 0 and "沒有東西要驗" in out, code, 0)
        code, out = _capture(lambda: main(["--dir", str(Path(tmp) / "nope")], cwd=Path(tmp)))
        report("指定目錄卻沒有檔回 2", code == 2 and "沒有 D<n>.json" in out, code, 2)
    print("[自測 PASS]" if failed == 0 else f"[自測 FAIL] {failed} 項")
    return 0 if failed == 0 else 1


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="跑自測（假資料，不讀專案檔）")
    ap.add_argument("--dir", type=Path, help=f"交件目錄（預設 {DEFAULT_REL_DIR.as_posix()}）")
    ap.add_argument("--dims", help="要求的維度：'9'＝D1–D9，或 'D1,D3'；不給就只驗現有檔")
    ap.add_argument("--profile", choices=sorted(PROFILES), default="paper", help="調研型別（預設 paper）")
    ap.add_argument("--min-sources", type=int, default=4, help="每個維度最少來源數（預設 4）")
    ap.add_argument("--recent-since", type=int, default=THIS_YEAR - 3, help=f"近年起點（預設 {THIS_YEAR - 3}）")
    ap.add_argument("--min-recent-ratio", type=float, help="近年來源比例下限（預設依 profile；0 表示不檢查）")
    ap.add_argument("--year-max", type=int, default=THIS_YEAR, help=f"year 上限（預設 {THIS_YEAR}）")
    ap.add_argument("--spec-refs", help="允許的 spec_refs 代號，例：'S1-S9,R1-R7'；不給就不限代號")
    return ap


def main(argv: Optional[Sequence[str]] = None, cwd: Optional[Path] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    args = build_parser().parse_args(argv)
    if args.self_test:
        return self_test()
    base = cwd or Path.cwd()
    raw_dir = args.dir if args.dir is not None else base / DEFAULT_REL_DIR
    if args.dir is not None and not raw_dir.is_absolute():
        raw_dir = base / raw_dir
    prof = PROFILES[args.profile]
    try:
        cfg = Config(
            min_sources=args.min_sources,
            recent_since=args.recent_since,
            min_recent_ratio=prof["min_recent_ratio"] if args.min_recent_ratio is None else args.min_recent_ratio,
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
            print(f"[提示] 找不到 {DEFAULT_REL_DIR.as_posix()}/D<n>.json，沒有東西要驗（Exit 0）。"
                  "用法：check_raw.py [--dir 目錄] [--dims 9] [--profile paper|solutions|naming] | --self-test")
            return 0
        print(f"[環境錯誤] {raw_dir} 沒有 D<n>.json")
        return 2
    return run(raw_dir, dims, cfg)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
