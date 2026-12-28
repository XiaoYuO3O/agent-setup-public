"""比對標題、第一作者、年份。"""

from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional, Sequence

from .sources import NET_ERROR

TITLE_MIN = 0.85  # 論文／專利標題相似度門檻


LOOSE_TITLE_MIN = 0.5  # 網頁、GitHub 的 <title> 常帶網站名，門檻放寬


AUTHOR_KINDS = ("arxiv", "doi", "acl", "patent")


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


def judge(src: Dict[str, Any], kind: str, rec: Optional[dict]) -> Dict[str, Any]:
    row: Dict[str, Any] = {
        "kind": kind,
        "src_title": src.get("title"),
        "src_year": src.get("year"),
        "src_first_author": first_surname(src.get("authors", "")),
        "url": src.get("url"),
    }
    reasons: List[str] = []
    code = (rec or {}).get("status_code")
    if not rec or code not in (None, 200) or (kind != "page" and not rec.get("title")):
        row["status"] = "not_found"
        row["net_error"] = code == NET_ERROR
        reasons.append(
            "查無官方紀錄" + (f"（HTTP {code}）" if isinstance(code, int) and code > 0 else "")
        )
        row.update(reasons=reasons, detail=rec or {})
        return row
    sim = title_sim(src.get("title", ""), rec.get("title", ""))
    aok = (
        author_ok(src.get("authors", ""), rec.get("authors") or [])
        if kind in AUTHOR_KINDS
        else None
    )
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
            reasons.append(
                f"年份差超過 1（來源 {src.get('year') if isinstance(src.get('year'), int) else '非數字'}、官方 {yr}）"
            )
        status = "match" if not reasons else "mismatch"
    row.update(
        status=status,
        reasons=reasons,
        title_sim=sim,
        author_ok=aok,
        year_ok=yok,
        fetched_title=rec.get("title"),
        fetched_year=yr,
        fetched_authors=(rec.get("authors") or [])[:6],
        via=rec.get("via"),
        abstract=(rec.get("abstract") or "")[:4000],
        extra=rec.get("extra"),
    )
    return row
