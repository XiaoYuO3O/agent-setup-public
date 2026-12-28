"""欄位、配額的規定和設定。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

DEFAULT_REL_DIR = Path("research") / "antigravity_raw"


THIS_YEAR = date.today().year


SOURCE_TYPES = {"paper", "patent", "report", "law", "product", "code", "dataset", "model", "work"}


CATEGORIES = {
    "classic",
    "sota",
    "survey",
    "counterexample",
    "benchmark",
    "law",
    "prior_art",
    "alternative",
    "license",
    "conflict",
    "dependency",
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
