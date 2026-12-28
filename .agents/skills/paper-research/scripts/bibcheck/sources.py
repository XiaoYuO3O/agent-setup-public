"""向 arXiv、DOI、ACL、GitHub、專利網站查官方紀錄。"""

from __future__ import annotations

import html
import json
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any, Callable, Dict, List, Optional, Tuple

UA = {"User-Agent": "Mozilla/5.0 (research-bib-check)"}


ATOM = {"a": "http://www.w3.org/2005/Atom"}


NET_ERROR = -1


_last = [0.0]


# ---------------- 連網（只有 --online 會用到） ----------------
def get(
    url: str, timeout: float = 25.0, gap: float = 1.0, maxbytes: int = 600_000
) -> Tuple[int, str]:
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
        chunk = ids[i : i + 40]
        code, body = get(
            "http://export.arxiv.org/api/query?max_results=100&id_list=" + ",".join(chunk), gap=3.0
        )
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
        return {
            "title": d.get("title") or "",
            "year": d.get("publication_year"),
            "authors": [
                a.get("author", {}).get("display_name", "") for a in d.get("authorships", [])
            ],
            "abstract": inv_abstract(d.get("abstract_inverted_index")),
            "via": "openalex",
        }
    code2, body = get("https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="/"))
    if code2 == 200 and body:
        m = json.loads(body)["message"]
        yr = (m.get("issued", {}).get("date-parts") or [[None]])[0][0]
        return {
            "title": (m.get("title") or [""])[0],
            "year": yr,
            "authors": [
                f"{a.get('given', '')} {a.get('family', '')}".strip() for a in m.get("author", [])
            ],
            "abstract": strip_tags(m.get("abstract", "")),
            "via": "crossref",
        }
    return {"status_code": code2 if code2 != 200 else code, "via": "doi"}


def fetch_acl(aid: str) -> Optional[dict]:
    code, bib = get(f"https://aclanthology.org/{aid}.bib")
    if code != 200:
        return {"status_code": code, "via": "acl"}
    t = re.search(r'title\s*=\s*"(.+?)",\s*\n', bib, re.S)
    y = re.search(r'year\s*=\s*"(\d{4})"', bib)
    au = re.search(r'author\s*=\s*"(.+?)",\s*\n', bib, re.S)
    _, page = get(f"https://aclanthology.org/{aid}/")
    ab = re.search(r"acl-abstract[^>]*>.*?<span[^>]*>(.*?)</span>", page or "", re.S)
    return {
        "title": re.sub(r"[{}]", "", re.sub(r"\s+", " ", t.group(1))) if t else "",
        "year": int(y.group(1)) if y else None,
        "authors": [
            re.sub(r"\s+", " ", a).strip() for a in (au.group(1).split(" and ") if au else [])
        ],
        "abstract": strip_tags(ab.group(1)) if ab else "",
        "via": "acl",
    }


def fetch_github(repo: str) -> Optional[dict]:
    try:
        r = subprocess.run(
            [
                "gh",
                "api",
                f"repos/{repo}",
                "--jq",
                "{full_name,description,created_at,pushed_at,stargazers_count,license:(.license.spdx_id)}",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return {"status_code": NET_ERROR, "via": "github"}
    if r.returncode != 0 or not r.stdout.strip():
        return {"status_code": 404, "via": "github"}
    d = json.loads(r.stdout)
    return {
        "title": d.get("full_name", ""),
        "year": int((d.get("created_at") or "0000")[:4]),
        "authors": [repo.split("/")[0]],
        "abstract": d.get("description") or "",
        "extra": {k: d.get(k) for k in ("pushed_at", "stargazers_count", "license")},
        "via": "github",
    }


def fetch_patent(no: str) -> Optional[dict]:
    code, page = get(f"https://patents.google.com/patent/{no}/en", maxbytes=400_000)
    if code != 200 or not page:
        return {"status_code": code, "via": "patents"}

    def meta(n: str) -> List[str]:
        return [
            html.unescape(x).strip()
            for x in re.findall(rf'<meta name="{n}" content="([^"]*)"', page)
        ]

    dt = meta("DC.date")
    ab = re.search(r'<meta name="DC.description" content="([^"]*)"', page)
    return {
        "title": (meta("DC.title") or [""])[0],
        "authors": meta("DC.contributor"),
        "year": int(dt[0][:4]) if dt and dt[0][:4].isdigit() else None,
        "abstract": html.unescape(ab.group(1)).strip() if ab else "",
        "via": "patents",
    }


def fetch_page(url: str) -> Optional[dict]:
    if not url.startswith(("http://", "https://")):
        return None
    code, page = get(url)
    if code != 200:
        return {"status_code": code, "via": "page"}
    t = re.search(r"<title[^>]*>(.*?)</title>", page, re.S | re.I)
    desc = re.search(r'<meta (?:name|property)="(?:og:)?description" content="([^"]*)"', page, re.I)
    return {
        "title": strip_tags(t.group(1)) if t else "",
        "authors": [],
        "year": None,
        "abstract": html.unescape(desc.group(1)).strip() if desc else "",
        "via": "page",
        "status_code": code,
    }


ONLINE_FETCHERS: Dict[str, Callable[..., Any]] = {
    "arxiv_batch": fetch_arxiv_batch,
    "doi": fetch_doi,
    "acl": fetch_acl,
    "github": fetch_github,
    "patent": fetch_patent,
    "page": fetch_page,
}
