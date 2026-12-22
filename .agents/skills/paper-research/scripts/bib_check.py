#!/usr/bin/env python3
"""書目核對：把 research/antigravity_raw/D<n>.json 每筆來源，和官方紀錄比對標題、第一作者、年份。

官方紀錄：arXiv API、OpenAlex／Crossref（DOI）、ACL Anthology .bib、GitHub（gh api）、Google Patents、
其他網頁的 <title>。順便快取官方摘要，給審核時核對主張用。只做 GET，不送出任何資料。

用法（Windows 用 python，macOS 用 python3）：
  python -X utf8 bib_check.py                # 離線：只驗現存的 research/verify/bib_report.json；沒有來源檔就印用法回 0
  python -X utf8 bib_check.py --online       # 連網查官方紀錄，寫 research/verify/bib_report.json
  python -X utf8 bib_check.py --online --dir research/raw --out research/verify/bib_report.json
  python -X utf8 bib_check.py --self-test    # 離線假資料：每條規則各一筆故意不合格，斷言輸出含該規則訊息

結束碼：0 全部相符；1 有不符、查無或報告沒涵蓋／過期（列編號，交審核者重開原文判斷）；
2 沒查成（指定的檔案不存在、JSON 壞掉、連線全部失敗）——2 不得當成通過。
輸出只印 id_local、類型與數字，不印標題（完整比對內容在報告檔）。
"""

from __future__ import annotations

import argparse
import contextlib
import html
import io
import json
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

DEFAULT_REL_DIR = Path("research") / "antigravity_raw"
DEFAULT_REL_OUT = Path("research") / "verify" / "bib_report.json"
UA = {"User-Agent": "Mozilla/5.0 (research-bib-check)"}
ATOM = {"a": "http://www.w3.org/2005/Atom"}
FILE_RE = re.compile(r"^D(\d+)\.json$")
ID_RE = re.compile(r"^D\d+-\d+$")
TITLE_MIN = 0.85          # 論文／專利標題相似度門檻
LOOSE_TITLE_MIN = 0.5     # 網頁、GitHub 的 <title> 常帶網站名，門檻放寬
AUTHOR_KINDS = ("arxiv", "doi", "acl", "patent")
NET_ERROR = -1
_last = [0.0]


# ---------------- 連網（只有 --online 會用到） ----------------
def get(url: str, timeout: float = 25.0, gap: float = 1.0, maxbytes: int = 600_000) -> Tuple[int, str]:
    wait = gap - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    _last[0] = time.time()
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(maxbytes).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:  # noqa: BLE001 — 任何連線失敗都記成 NET_ERROR，由上層判斷是否全部沒查成
        return NET_ERROR, f"{type(e).__name__}"


def inv_abstract(inv: Optional[dict]) -> str:
    if not inv:
        return ""
    pos: Dict[int, str] = {}
    for word, idxs in inv.items():
        for i in idxs:
            pos[i] = word
    return " ".join(pos[i] for i in sorted(pos))


def strip_tags(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def fetch_arxiv_batch(ids: List[str]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for i in range(0, len(ids), 40):
        chunk = ids[i:i + 40]
        code, body = get("http://export.arxiv.org/api/query?max_results=100&id_list=" + ",".join(chunk), gap=3.0)
        if code != 200:
            out["__error__"] = code
            continue
        try:
            root = ET.fromstring(body)
        except ET.ParseError:
            out["__error__"] = NET_ERROR
            continue
        for e in root.findall("a:entry", ATOM):
            m = re.search(r"(\d{4}\.\d{4,5})", e.findtext("a:id", "", ATOM) or "")
            if not m:
                continue
            out[m.group(1)] = {
                "title": re.sub(r"\s+", " ", e.findtext("a:title", "", ATOM)).strip(),
                "authors": [a.findtext("a:name", "", ATOM) for a in e.findall("a:author", ATOM)],
                "year": int((e.findtext("a:published", "0000", ATOM) or "0000")[:4]),
                "abstract": re.sub(r"\s+", " ", e.findtext("a:summary", "", ATOM)).strip(),
                "via": "arxiv",
            }
    return out


def fetch_doi(doi: str) -> Optional[dict]:
    code, body = get("https://api.openalex.org/works/doi:" + urllib.parse.quote(doi, safe="/"))
    if code == 200 and body:
        d = json.loads(body)
        return {"title": d.get("title") or "", "year": d.get("publication_year"),
                "authors": [a.get("author", {}).get("display_name", "") for a in d.get("authorships", [])],
                "abstract": inv_abstract(d.get("abstract_inverted_index")), "via": "openalex"}
    code2, body = get("https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="/"))
    if code2 == 200 and body:
        m = json.loads(body)["message"]
        yr = (m.get("issued", {}).get("date-parts") or [[None]])[0][0]
        return {"title": (m.get("title") or [""])[0], "year": yr,
                "authors": [f"{a.get('given', '')} {a.get('family', '')}".strip() for a in m.get("author", [])],
                "abstract": strip_tags(m.get("abstract", "")), "via": "crossref"}
    return {"status_code": code2 if code2 != 200 else code, "via": "doi"}


def fetch_acl(aid: str) -> Optional[dict]:
    code, bib = get(f"https://aclanthology.org/{aid}.bib")
    if code != 200:
        return {"status_code": code, "via": "acl"}
    t = re.search(r'title\s*=\s*"(.+?)",\s*\n', bib, re.S)
    y = re.search(r'year\s*=\s*"(\d{4})"', bib)
    au = re.search(r'author\s*=\s*"(.+?)",\s*\n', bib, re.S)
    _, page = get(f"https://aclanthology.org/{aid}/")
    ab = re.search(r'acl-abstract[^>]*>.*?<span[^>]*>(.*?)</span>', page or "", re.S)
    return {"title": re.sub(r"[{}]", "", re.sub(r"\s+", " ", t.group(1))) if t else "",
            "year": int(y.group(1)) if y else None,
            "authors": [re.sub(r"\s+", " ", a).strip() for a in (au.group(1).split(" and ") if au else [])],
            "abstract": strip_tags(ab.group(1)) if ab else "", "via": "acl"}


def fetch_github(repo: str) -> Optional[dict]:
    try:
        r = subprocess.run(
            ["gh", "api", f"repos/{repo}", "--jq",
             "{full_name,description,created_at,pushed_at,stargazers_count,license:(.license.spdx_id)}"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        return {"status_code": NET_ERROR, "via": "github"}
    if r.returncode != 0 or not r.stdout.strip():
        return {"status_code": 404, "via": "github"}
    d = json.loads(r.stdout)
    return {"title": d.get("full_name", ""), "year": int((d.get("created_at") or "0000")[:4]),
            "authors": [repo.split("/")[0]], "abstract": d.get("description") or "",
            "extra": {k: d.get(k) for k in ("pushed_at", "stargazers_count", "license")}, "via": "github"}


def fetch_patent(no: str) -> Optional[dict]:
    code, page = get(f"https://patents.google.com/patent/{no}/en", maxbytes=400_000)
    if code != 200 or not page:
        return {"status_code": code, "via": "patents"}

    def meta(n: str) -> List[str]:
        return [html.unescape(x).strip() for x in re.findall(rf'<meta name="{n}" content="([^"]*)"', page)]

    dt = meta("DC.date")
    ab = re.search(r'<meta name="DC.description" content="([^"]*)"', page)
    return {"title": (meta("DC.title") or [""])[0], "authors": meta("DC.contributor"),
            "year": int(dt[0][:4]) if dt and dt[0][:4].isdigit() else None,
            "abstract": html.unescape(ab.group(1)).strip() if ab else "", "via": "patents"}


def fetch_page(url: str) -> Optional[dict]:
    if not url.startswith(("http://", "https://")):
        return None
    code, page = get(url)
    if code != 200:
        return {"status_code": code, "via": "page"}
    t = re.search(r"<title[^>]*>(.*?)</title>", page, re.S | re.I)
    desc = re.search(r'<meta (?:name|property)="(?:og:)?description" content="([^"]*)"', page, re.I)
    return {"title": strip_tags(t.group(1)) if t else "", "authors": [], "year": None,
            "abstract": html.unescape(desc.group(1)).strip() if desc else "", "via": "page", "status_code": code}


ONLINE_FETCHERS: Dict[str, Callable[..., Any]] = {
    "arxiv_batch": fetch_arxiv_batch, "doi": fetch_doi, "acl": fetch_acl,
    "github": fetch_github, "patent": fetch_patent, "page": fetch_page,
}


# ---------------- 比對（純函式，自測與單元測試直接用） ----------------
def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", s).strip()


def title_sim(a: str, b: str) -> float:
    na, nb = norm(a), norm(b)
    if not na or not nb:
        return 0.0
    if na in nb or nb in na:
        return 1.0
    return round(SequenceMatcher(None, na, nb).ratio(), 3)


def first_surname(authors: str) -> str:
    first = re.split(r",|;| and |、|，", authors or "")[0].strip()
    toks = norm(first).split()
    return toks[-1] if toks else ""


def author_ok(src_authors: str, fetched: List[str]) -> Optional[bool]:
    sn = first_surname(src_authors)
    if not sn or not fetched or len(sn) < 2:
        return None
    # 第一作者要對到官方紀錄的「第一位」作者（順序有意義：曾有來源悄悄漏掉真正的第一作者）
    return sn in norm(fetched[0]).split()


def _first(pattern: str, urls: Sequence[str], flags: int = 0) -> Optional[re.Match]:
    for u in urls:
        m = re.search(pattern, u or "", flags)
        if m:
            return m
    return None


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


def judge(src: Dict[str, Any], kind: str, rec: Optional[dict]) -> Dict[str, Any]:
    row: Dict[str, Any] = {"kind": kind, "src_title": src.get("title"), "src_year": src.get("year"),
                           "src_first_author": first_surname(src.get("authors", "")), "url": src.get("url")}
    reasons: List[str] = []
    code = (rec or {}).get("status_code")
    if not rec or code not in (None, 200) or (kind != "page" and not rec.get("title")):
        row["status"] = "not_found"
        row["net_error"] = code == NET_ERROR
        reasons.append("查無官方紀錄" + (f"（HTTP {code}）" if isinstance(code, int) and code > 0 else ""))
        row.update(reasons=reasons, detail=rec or {})
        return row
    sim = title_sim(src.get("title", ""), rec.get("title", ""))
    aok = author_ok(src.get("authors", ""), rec.get("authors") or []) if kind in AUTHOR_KINDS else None
    yr = rec.get("year")
    yok: Optional[bool] = None
    if yr is not None and kind not in ("github", "page"):
        try:
            yok = abs(int(yr) - int(src.get("year"))) <= 1
        except (TypeError, ValueError):
            yok = False
    if kind == "page" and sim < LOOSE_TITLE_MIN:
        status = "page_title_differs"
        reasons.append(f"網頁標題與來源差異大（相似度 {sim}）")
    else:
        need = LOOSE_TITLE_MIN if kind in ("page", "github") else TITLE_MIN
        if sim < need:
            reasons.append(f"標題相似度 {sim} 低於門檻 {need}")
        if aok is False:
            reasons.append("第一作者不符")
        if yok is False:
            reasons.append(f"年份差超過 1（來源 {src.get('year') if isinstance(src.get('year'), int) else '非數字'}、官方 {yr}）")
        status = "match" if not reasons else "mismatch"
    row.update(status=status, reasons=reasons, title_sim=sim, author_ok=aok, year_ok=yok,
               fetched_title=rec.get("title"), fetched_year=yr, fetched_authors=(rec.get("authors") or [])[:6],
               via=rec.get("via"), abstract=(rec.get("abstract") or "")[:4000], extra=rec.get("extra"))
    return row


# ---------------- 讀檔、查詢、報告 ----------------
class EnvError(Exception):
    """沒查成（結束碼 2）。"""


def discover_files(raw_dir: Path) -> List[Path]:
    if not raw_dir.is_dir():
        return []
    files = [p for p in raw_dir.iterdir() if FILE_RE.match(p.name)]
    return sorted(files, key=lambda p: int(FILE_RE.match(p.name).group(1)))  # type: ignore[union-attr]


def load_sources(files: List[Path]) -> List[Dict[str, Any]]:
    sources: List[Dict[str, Any]] = []
    for f in files:
        try:
            data = json.loads(f.read_text(encoding="utf-8-sig"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise EnvError(f"{f.name} 無法解析：{type(exc).__name__} 第 {getattr(exc, 'lineno', '?')} 行")
        srcs = data.get("sources") if isinstance(data, dict) else None
        if not isinstance(srcs, list):
            raise EnvError(f"{f.name} 沒有 sources 清單（格式不對，先跑 check_raw.py）")
        for i, s in enumerate(srcs, 1):
            if not (isinstance(s, dict) and isinstance(s.get("id_local"), str) and ID_RE.match(s["id_local"])):
                raise EnvError(f"{f.name} 第 {i} 筆 id_local 格式不對（先跑 check_raw.py）")
            sources.append(s)
    return sources


def lookup_all(sources: List[Dict[str, Any]], fetchers: Dict[str, Callable[..., Any]]) -> Dict[str, Dict[str, Any]]:
    plan = [(s, *classify(s.get("url", ""), s.get("verified_by", ""))) for s in sources]
    ax_ids = sorted({key for _, kind, key in plan if kind == "arxiv" and key})
    ax = fetchers["arxiv_batch"](ax_ids) if ax_ids else {}
    report: Dict[str, Dict[str, Any]] = {}
    for n, (s, kind, key) in enumerate(plan, 1):
        if kind == "arxiv":
            rec = ax.get(key) or ({"status_code": ax["__error__"], "via": "arxiv"} if "__error__" in ax else None)
        else:
            try:
                rec = fetchers[kind](key)
            except (ValueError, KeyError, TypeError, ET.ParseError):  # 官方回應格式壞掉：記成沒查成，不讓整批中斷
                rec = {"status_code": NET_ERROR, "via": kind}
        report[s["id_local"]] = judge(s, kind, rec)
        if n % 20 == 0:
            print(f"  已查 {n}/{len(plan)}", flush=True)
    return report


def summarize(report: Dict[str, Dict[str, Any]], sources: List[Dict[str, Any]], online: bool) -> int:
    ids = [s["id_local"] for s in sources]
    problems: List[str] = []
    missing = [i for i in ids if i not in report]
    if missing:
        problems.append(f"報告未涵蓋 {len(missing)} 筆來源（例：{', '.join(missing[:5])}）；來源檔比報告新，請重跑 --online")
    stale = [s["id_local"] for s in sources if s["id_local"] in report
             and report[s["id_local"]].get("src_title") != s.get("title")]
    if stale:
        problems.append(f"報告過期 {len(stale)} 筆（來源標題已改，例：{', '.join(stale[:5])}）；請重跑 --online")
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
            problems.append(f"{i} [{r.get('kind')}/{r.get('status')}] " + "；".join(r.get("reasons") or []))
    for p in problems:
        print(f"[不符] {p}")
    if problems:
        print(f"[FAIL] 共 {len(problems)} 項要審核者重開原文判斷（比對內容見報告檔）")
        return 1
    print("[PASS] 全部來源與官方紀錄相符（主張內容仍待審核者抽驗）")
    return 0


def run(raw_dir: Path, out: Path, online: bool, fetchers: Optional[Dict[str, Callable[..., Any]]] = None) -> int:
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
        out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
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


# ---------------- 自測：離線假官方紀錄 ----------------
SENTINEL = "不該出現在輸出的機密標題"


def _fake_sources() -> List[Dict[str, Any]]:
    return [
        {"id_local": "D1-1", "title": "Attention Is All You Need", "authors": "Ashish Vaswani, Noam Shazeer",
         "year": 2017, "url": "https://arxiv.org/abs/1706.03762", "verified_by": "http://export.arxiv.org/api/query?id_list=1706.03762"},
        {"id_local": "D1-2", "title": "Deep Residual Learning for Image Recognition", "authors": "Kaiming He, Xiangyu Zhang",
         "year": 2016, "url": "https://doi.org/10.1109/CVPR.2016.90", "verified_by": "https://api.openalex.org/works/doi:10.1109/CVPR.2016.90"},
        {"id_local": "D2-1", "title": "Example Project Docs", "authors": "Example Org", "year": 2025,
         "url": "https://example.org/docs", "verified_by": "https://example.org/docs"},
        {"id_local": "D2-2", "title": "octo/widget", "authors": "octo", "year": 2024,
         "url": "https://github.com/octo/widget", "verified_by": "https://github.com/octo/widget"},
    ]


def _fake_records() -> Dict[str, Dict[str, Any]]:
    return {
        "1706.03762": {"title": "Attention Is All You Need", "authors": ["Ashish Vaswani", "Noam Shazeer"], "year": 2017, "via": "arxiv"},
        "10.1109/CVPR.2016.90": {"title": "Deep Residual Learning for Image Recognition", "authors": ["Kaiming He"], "year": 2016, "via": "openalex"},
        "https://example.org/docs": {"title": "Example Project Docs - Example Org", "authors": [], "year": None, "via": "page", "status_code": 200},
        "octo/widget": {"title": "octo/widget", "authors": ["octo"], "year": 2024, "via": "github"},
    }


def _fake_fetchers(recs: Dict[str, Dict[str, Any]]) -> Dict[str, Callable[..., Any]]:
    def one(key: str) -> Optional[dict]:
        return recs.get(key)
    return {"arxiv_batch": lambda ids: {i: recs[i] for i in ids if i in recs},
            "doi": one, "acl": one, "github": one, "patent": one, "page": one}


def _all_net_down() -> Dict[str, Callable[..., Any]]:
    down = {"status_code": NET_ERROR}
    return {"arxiv_batch": lambda ids: {"__error__": NET_ERROR}, "doi": lambda k: down, "acl": lambda k: down,
            "github": lambda k: down, "patent": lambda k: down, "page": lambda k: down}


Mutator = Callable[[List[Dict[str, Any]], Dict[str, Dict[str, Any]]], Any]


def self_test_cases() -> List[Tuple[str, Mutator, int, str]]:
    """(名稱, 突變(來源, 官方紀錄), 預期結束碼, 輸出必含的規則訊息)；全部走 --online 路徑但用假官方紀錄。"""
    return [
        ("合格基準", lambda s, r: None, 0, "[PASS]"),
        ("標題不符", lambda s, r: r["1706.03762"].update(title="A Totally Different Paper On Cats"), 1, "標題相似度"),
        ("第一作者不符", lambda s, r: r["10.1109/CVPR.2016.90"].update(authors=["Someone Else", "Kaiming He"]), 1, "第一作者不符"),
        ("年份差超過 1", lambda s, r: s[0].update(year=2021), 1, "年份差超過 1"),
        ("查無官方紀錄", lambda s, r: r.pop("octo/widget"), 1, "查無官方紀錄"),
        ("HTTP 錯誤碼", lambda s, r: r["https://example.org/docs"].update(status_code=404), 1, "查無官方紀錄（HTTP 404）"),
        ("網頁標題差異大", lambda s, r: r["https://example.org/docs"].update(title="Login"), 1, "網頁標題與來源差異大"),
    ]


def _write_raw(tmp: Path, sources: List[Dict[str, Any]]) -> Path:
    raw = tmp / DEFAULT_REL_DIR
    raw.mkdir(parents=True, exist_ok=True)
    by_dim: Dict[str, List[Dict[str, Any]]] = {}
    for s in sources:
        by_dim.setdefault(str(s.get("id_local") or "D1").split("-")[0], []).append(s)
    for dim, srcs in by_dim.items():
        (raw / f"{dim}.json").write_text(json.dumps({"dimension": dim, "sources": srcs}, ensure_ascii=False), encoding="utf-8")
    return raw


def _capture(fn: Callable[[], int]) -> Tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = fn()
    return code, buf.getvalue()


def run_case(mutate: Mutator, online: bool = True, fetchers: Optional[Dict[str, Callable[..., Any]]] = None) -> Tuple[int, str]:
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        sources, recs = _fake_sources(), _fake_records()
        mutate(sources, recs)
        raw = _write_raw(tmp, sources)
        return _capture(lambda: run(raw, tmp / DEFAULT_REL_OUT, online, fetchers or _fake_fetchers(recs)))


def self_test() -> int:
    """每條規則各放一筆故意不合格的假資料，斷言結束碼與輸出含該規則的訊息（不只斷言回 1）。"""
    failed = 0

    def report(name: str, ok: bool, code: int, want: int) -> None:
        nonlocal failed
        failed += 0 if ok else 1
        print(f"[自測] {'OK ' if ok else 'NG '} {name}：Exit {code}（預期 {want}）")

    for name, mutate, want_code, want_msg in self_test_cases():
        code, out = run_case(mutate)
        report(name, code == want_code and want_msg in out, code, want_code)

    kinds = {s["id_local"]: classify(s["url"], s["verified_by"])[0] for s in _fake_sources()}
    ok = kinds == {"D1-1": "arxiv", "D1-2": "doi", "D2-1": "page", "D2-2": "github"}
    ok = ok and classify("https://patents.google.com/patent/US1234567B2/en", "")[0] == "patent"
    ok = ok and classify("https://aclanthology.org/2023.acl-long.1/", "")[0] == "acl"
    report("連結分流到對的官方來源", ok, 0 if ok else 1, 0)

    def secret(s: List[Dict[str, Any]], r: Dict[str, Dict[str, Any]]) -> None:
        s[0].update(title=SENTINEL)
    code, out = run_case(secret)
    report("輸出不帶標題內容", code == 1 and SENTINEL not in out, code, 1)
    code, out = run_case(lambda s, r: None, fetchers=_all_net_down())
    report("連線全部失敗回 2", code == 2 and "沒查成" in out, code, 2)
    code, out = run_case(lambda s, r: s[1].pop("id_local"))
    report("來源缺 id_local 回 2", code == 2 and "id_local 格式不對" in out, code, 2)

    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        raw = _write_raw(tmp, _fake_sources())
        out_path = tmp / DEFAULT_REL_OUT
        code, out = _capture(lambda: run(raw, out_path, False))
        report("離線卻沒有報告回 2", code == 2 and "找不到報告" in out, code, 2)
        _capture(lambda: run(raw, out_path, True, _fake_fetchers(_fake_records())))
        code, out = _capture(lambda: main([], cwd=tmp))
        report("不帶參數驗現存報告（相符）回 0", code == 0 and "[PASS]" in out, code, 0)
        _write_raw(tmp, _fake_sources() + [dict(_fake_sources()[0], id_local="D1-3")])
        code, out = _capture(lambda: run(raw, out_path, False))
        report("報告未涵蓋新來源回 1", code == 1 and "報告未涵蓋" in out, code, 1)
        changed = _fake_sources()
        changed[1]["title"] = "Deep Residual Learning (revised)"
        _write_raw(tmp, changed)
        code, out = _capture(lambda: run(raw, out_path, False))
        report("來源已改、報告過期回 1", code == 1 and "報告過期" in out, code, 1)
        (raw / "D1.json").write_text("{壞掉", encoding="utf-8")
        code, out = _capture(lambda: run(raw, out_path, False))
        report("JSON 壞掉回 2", code == 2 and "無法解析" in out, code, 2)
    with tempfile.TemporaryDirectory() as t:
        code, out = _capture(lambda: main([], cwd=Path(t)))
        report("不帶參數且沒有來源檔回 0", code == 0 and "沒有東西要驗" in out, code, 0)
        code, out = _capture(lambda: main(["--online", "--dir", "nope"], cwd=Path(t)))
        report("指定目錄卻沒有檔回 2", code == 2 and "沒有 D<n>.json" in out, code, 2)
    print("[自測 PASS]" if failed == 0 else f"[自測 FAIL] {failed} 項")
    return 0 if failed == 0 else 1


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="跑自測（離線假資料）")
    ap.add_argument("--online", action="store_true", help="連網查官方紀錄並寫報告（不加就只驗現存報告）")
    ap.add_argument("--dir", type=Path, help=f"來源目錄（預設 {DEFAULT_REL_DIR.as_posix()}）")
    ap.add_argument("--out", type=Path, help=f"報告檔（預設 {DEFAULT_REL_OUT.as_posix()}）")
    return ap


def main(argv: Optional[Sequence[str]] = None, cwd: Optional[Path] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    args = build_parser().parse_args(argv)
    if args.self_test:
        return self_test()
    base = cwd or Path.cwd()

    def resolve(p: Optional[Path], default: Path) -> Path:
        p = p if p is not None else default
        return p if p.is_absolute() else base / p

    raw_dir, out = resolve(args.dir, DEFAULT_REL_DIR), resolve(args.out, DEFAULT_REL_OUT)
    if not argv:  # Stop hook 等不帶參數的呼叫：不連網；沒有來源檔或還沒核對就沒有東西要驗
        if not discover_files(raw_dir):
            print(f"[提示] 找不到 {DEFAULT_REL_DIR.as_posix()}/D<n>.json，沒有東西要驗（Exit 0）。"
                  "用法：bib_check.py [--online] [--dir 目錄] [--out 報告] | --self-test")
            return 0
        if not out.is_file():
            print(f"[提示] 有來源檔但還沒核對（沒有 {DEFAULT_REL_OUT.as_posix()}），沒有東西要驗（Exit 0）；"
                  "核對請加 --online")
            return 0
    return run(raw_dir, out, args.online)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
