"""逐筆查詢、判定、整理結果。"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .compare import _first, judge
from .files import EnvError, discover_files, load_sources
from .sources import NET_ERROR, ONLINE_FETCHERS


def classify(url: str, verified_by: str) -> Tuple[str, Optional[str]]:
    """依連結決定查哪個官方來源：(kind, key)。"""
    urls = (url, verified_by)
    m = _first(r"arxiv\.org/(?:abs|html|pdf)/(\d{4}\.\d{4,5})", urls)
    if m:
        return "arxiv", m.group(1)
    m = _first(r"patents\.google\.com/patent/([A-Z]{2}[0-9A-Z]+)", urls)
    if m:
        return "patent", m.group(1)
    m = _first(r"(?:github\.com|raw\.githubusercontent\.com)/([^/\s]+)/([^/\s#?]+)", urls)
    if m:
        name = m.group(2)
        return "github", f"{m.group(1)}/{name[:-4] if name.endswith('.git') else name}"
    m = _first(r"aclanthology\.org/([A-Za-z0-9.\-]+?)(?:/|\.pdf|$)", urls)
    if m:
        return "acl", m.group(1)
    m = _first(r"(10\.\d{4,9}/[^\s?#\"'<>]+)", [urllib.parse.unquote(u or "") for u in urls])
    if m:
        return "doi", m.group(1).rstrip(".)/")
    return "page", url or ""


def lookup_all(
    sources: List[Dict[str, Any]], fetchers: Dict[str, Callable[..., Any]]
) -> Dict[str, Dict[str, Any]]:
    plan = [(s, *classify(s.get("url", ""), s.get("verified_by", ""))) for s in sources]
    ax_ids = sorted({key for _, kind, key in plan if kind == "arxiv" and key})
    ax = fetchers["arxiv_batch"](ax_ids) if ax_ids else {}
    report: Dict[str, Dict[str, Any]] = {}
    for n, (s, kind, key) in enumerate(plan, 1):
        if kind == "arxiv":
            rec = ax.get(key) or (
                {"status_code": ax["__error__"], "via": "arxiv"} if "__error__" in ax else None
            )
        else:
            try:
                rec = fetchers[kind](key)
            except (
                ValueError,
                KeyError,
                TypeError,
                ET.ParseError,
            ):  # 官方回應格式壞掉：記成沒查成，不讓整批中斷
                rec = {"status_code": NET_ERROR, "via": kind}
        report[s["id_local"]] = judge(s, kind, rec)
        if n % 20 == 0:
            print(f"  已查 {n}/{len(plan)}", flush=True)
    return report


def summarize(
    report: Dict[str, Dict[str, Any]], sources: List[Dict[str, Any]], online: bool
) -> int:
    ids = [s["id_local"] for s in sources]
    problems: List[str] = []
    missing = [i for i in ids if i not in report]
    if missing:
        problems.append(
            f"報告未涵蓋 {len(missing)} 筆來源（例：{', '.join(missing[:5])}）；來源檔比報告新，請重跑 --online"
        )
    stale = [
        s["id_local"]
        for s in sources
        if s["id_local"] in report and report[s["id_local"]].get("src_title") != s.get("title")
    ]
    if stale:
        problems.append(
            f"報告過期 {len(stale)} 筆（來源標題已改，例：{', '.join(stale[:5])}）；請重跑 --online"
        )
    rows = {i: report[i] for i in ids if i in report}
    if online and rows and all(r.get("net_error") for r in rows.values()):
        print(f"[環境錯誤] 沒查成：{len(rows)} 筆查詢全部連線失敗（檢查網路後重跑）")
        return 2
    counts: Dict[str, int] = {}
    for r in rows.values():
        counts[r.get("status", "?")] = counts.get(r.get("status", "?"), 0) + 1
    print(f"[統計] 來源 {len(ids)} 筆；" + "、".join(f"{k} {v}" for k, v in sorted(counts.items())))
    for i, r in rows.items():
        if r.get("status") != "match":
            problems.append(
                f"{i} [{r.get('kind')}/{r.get('status')}] " + "；".join(r.get("reasons") or [])
            )
    for p in problems:
        print(f"[不符] {p}")
    if problems:
        print(f"[FAIL] 共 {len(problems)} 項要審核者重開原文判斷（比對內容見報告檔）")
        return 1
    print("[PASS] 全部來源與官方紀錄相符（主張內容仍待審核者抽驗）")
    return 0


def run(
    raw_dir: Path, out: Path, online: bool, fetchers: Optional[Dict[str, Callable[..., Any]]] = None
) -> int:
    files = discover_files(raw_dir)
    if not files:
        print(f"[環境錯誤] {raw_dir} 沒有 D<n>.json")
        return 2
    try:
        sources = load_sources(files)
    except EnvError as exc:
        print(f"[環境錯誤] {exc}")
        return 2
    if online:
        print(f"[查詢] 來源 {len(sources)} 筆，開始查官方紀錄", flush=True)
        report = lookup_all(sources, fetchers or ONLINE_FETCHERS)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n"
        )
        print(f"[報告] 已寫入 {out}")
    else:
        if not out.is_file():
            print(f"[環境錯誤] 找不到報告 {out}（先跑 --online）")
            return 2
        try:
            report = json.loads(out.read_text(encoding="utf-8-sig"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            print(f"[環境錯誤] 報告無法解析：{type(exc).__name__}")
            return 2
        if not isinstance(report, dict):
            print("[環境錯誤] 報告頂層須為物件")
            return 2
    return summarize(report, sources, online)
