"""辨認文獻編號、來源、佔位字和頁碼證據的樣式。"""

from __future__ import annotations

import re
from typing import List, Tuple

REQUIRED_FM_KEYS = ("project", "updated", "source_count")


# Matches list/heading reference definitions like:
#   - [1] Title ... https://arxiv.org/abs/...
#   * [2] ...
#   1. [3] ...
#   ### [4] ...
REF_DEF_RE = re.compile(r"^\s*(?:[-*]|\d+\.|#{2,4})\s*\[(\d{1,3})\](?!\()\s+(.+)$")


# Valid verifiable source patterns inside a reference entry
SOURCE_RE = re.compile(
    r"(https?://[^\s)\]>\"'`]+|\bdoi:\s*10\.\d{4,9}/\S+|\barXiv:\s*\d{4}\.\d{4,5}(?:v\d+)?\b|\b(?:US|EP|WO|TW|CN|JP|KR)\s*[IMD]?\d[\d,/\-]{4,}\s*[A-Z]\d?\b)",
    re.IGNORECASE,
)


FAKE_HOST_RE = re.compile(
    r"https?://(?:www\.)?(?:example\.com|example\.org|placeholder\.|localhost\b|127\.0\.0\.1\b)",
    re.IGNORECASE,
)


# Ghost placeholder tokens that indicate unfinished output
PLACEHOLDER_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("TBD", re.compile(r"\bTBD\b")),
    ("TODO", re.compile(r"\bTODO\b")),
    ("INSERT_URL", re.compile(r"\bINSERT_URL\b", re.IGNORECASE)),
    ("待補", re.compile(r"待補")),
    ("URL待查", re.compile(r"URL\s*待查", re.IGNORECASE)),
    ("待確認連結", re.compile(r"待確認連結")),
    ("xxxx.xxxxx 範例假連結", re.compile(r"arxiv\.org/abs/x{4}\.x{4,5}", re.IGNORECASE)),
    ("10.xxxx 範例假 DOI", re.compile(r"doi\.org/10\.x{4}/", re.IGNORECASE)),
]


# In-text citation [k], excluding markdown links [k](...) and image/wiki brackets
INLINE_CITE_RE = re.compile(r"(?<!\[)\[(\d{1,3})\](?!\(|\]|:)")


# Structured KB checks (Five-Layer Harness: structure + page/section evidence)
SURVEY_HEADING_RE = re.compile(r"^\s*#{2,3}\s+.*(?:Survey|綜述|限制|反例)", re.IGNORECASE)


CARD_HEADING_RE = re.compile(r"^\s*###\s*\[(\d{1,3})\]\s+(.+)$")


EVIDENCE_RE = re.compile(
    r"(?:\bp\.?\s*\d+|\bpp\.?\s*\d+|第\s*\d+\s*頁|\d+\s*頁|\b(?:Section|Sec\.?|Table|Tab\.?|Figure|Fig\.?|Appendix|Algorithm|Claims?)\s*[A-Za-z0-9.]+|表\s*\d+|圖\s*\d+|請求項\s*\d+|第\s*[0-9一二三四五六七八九十]+\s*[章節]|原文未載)",
    re.IGNORECASE,
)
