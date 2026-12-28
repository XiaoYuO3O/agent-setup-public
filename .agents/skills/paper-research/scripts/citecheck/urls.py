"""連網址，看是不是已經失效。"""

from __future__ import annotations

import urllib.error
import urllib.request
from typing import List, Optional, Set, Tuple

from .references import References


def probe_url(url: str, timeout: float = 10.0) -> Optional[str]:
    """Return error string if URL appears unreachable/dead, else None."""
    clean_url = url.rstrip(".,;:)")
    headers = {"User-Agent": "paper-research-verifier/1.0 (+https://github.com)"}
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(clean_url, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                status = getattr(resp, "status", 200)
                if 200 <= status < 400:
                    return None
                return f"HTTP {status}"
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 405, 429) and method == "HEAD":
                continue
            if exc.code in (403, 429):
                # Academic publishers often block automated bots with 403/429; warn only if 404/410
                return None
            return f"HTTP {exc.code}"
        except Exception as exc:
            if method == "HEAD":
                continue
            return f"連線失敗（{exc}）"
    return None


def _check_urls(name: str, refs: References, timeout: float) -> Tuple[List[str], int]:
    """每個網址連一次；回傳（缺陷, 連了幾個）。"""
    defects = []
    seen: Set[str] = set()
    for ref_id in sorted(refs.urls):
        for url in refs.urls[ref_id]:
            if url in seen:
                continue
            seen.add(url)
            if err := probe_url(url, timeout=timeout):
                defects.append(f"{name}: 參考文獻 [{ref_id}] URL 無法連線或失效（{err}）：{url}")
    return defects, len(seen)
