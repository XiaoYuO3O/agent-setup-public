"""逐筆檢查格式和配額。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Sequence, Set, Tuple

from .rules import (
    CATEGORIES,
    DATE_RE,
    ID_RE,
    LICENSED_TYPES,
    SOURCE_TYPES,
    Config,
    _http,
    _nonempty_str,
)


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
    if (
        isinstance(year, bool)
        or not isinstance(year, int)
        or not (cfg.year_min <= year <= cfg.year_max)
    ):
        errs.append(f"{tag} year 須為 {cfg.year_min}–{cfg.year_max} 的整數")
    if not _http(s.get("url")):
        errs.append(f"{tag} url 須為 http(s) 連結")
    if not _http(s.get("verified_by")):
        errs.append(
            f"{tag} verified_by 須為官方紀錄連結（arXiv API／OpenAlex／Crossref／ACL Anthology／專利局／法規資料庫／授權頁）"
        )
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
            if not (
                isinstance(c, dict)
                and _nonempty_str(c.get("text_zh"))
                and _nonempty_str(c.get("evidence"))
            ):
                errs.append(f"{tag} key_claims 第 {i} 條缺 text_zh 或 evidence（章節／表號／頁碼）")
    refs = s.get("spec_refs")
    if not isinstance(refs, list):
        errs.append(f"{tag} spec_refs 須為清單")
    else:
        if s.get("adopt") is True and not refs:
            errs.append(
                f"{tag} adopt=true 時 spec_refs 至少 1 項（對到需求規格或 rubric 的哪一條）"
            )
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
            errs.append(
                f"{tag} type={stype} 須填 license 與 license_url（授權頁連結；查不到 license 寫「原文未載」）"
            )
    return errs


def check_dimension(
    dim: str, data: Any, seen: Set[str], cfg: Config
) -> Tuple[List[str], List[Dict[str, Any]]]:
    errs: List[str] = []
    if not isinstance(data, dict):
        return [f"{dim} 頂層須為物件"], []
    for key in ("dimension", "summary_zh"):
        if not _nonempty_str(data.get(key)):
            errs.append(f"{dim} 缺 {key}")
    for key, min_len in (
        ("sources", cfg.min_sources),
        ("not_adopted", 0),
        ("design_implications", 1),
        ("rdq_candidates", 0),
        ("pitfalls", 1),
    ):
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
        if not (
            isinstance(n, dict)
            and all(_nonempty_str(n.get(k)) for k in ("title", "type", "reason_zh"))
            and _http(n.get("url"))
            and isinstance(n.get("accessed"), str)
            and DATE_RE.match(n["accessed"])
        ):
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
            print(
                f"[環境錯誤] {d}.json 無法解析：{type(exc).__name__} 第 {getattr(exc, 'lineno', '?')} 行"
            )
            return 2
        e, srcs = check_dimension(d, data, seen, cfg)
        errs.extend(e)
        all_sources.extend(srcs)
        n_adopt = sum(1 for s in srcs if s.get("adopt") is True)
        n_not = (
            len(data.get("not_adopted") or [])
            if isinstance(data, dict) and isinstance(data.get("not_adopted"), list)
            else 0
        )
        print(f"[統計] {d}：來源 {len(srcs)} 筆（採用 {n_adopt}）、未採用 {n_not} 筆")

    cats = {s.get("category") for s in all_sources}
    for need in cfg.required_categories:
        if need not in cats:
            errs.append(f"全體 至少要有 1 筆 category={need}")
    years = [
        s.get("year")
        for s in all_sources
        if isinstance(s.get("year"), int) and not isinstance(s.get("year"), bool)
    ]
    recent = sum(1 for y in years if y >= cfg.recent_since)
    ratio = recent / len(years) if years else 0.0
    print(
        f"[統計] 全體：來源 {len(all_sources)} 筆，{cfg.recent_since} 年以後 {recent} 筆（比例 {ratio:.4f}）"
    )
    # 用原值判定，四捨五入只在顯示時做
    if cfg.min_recent_ratio > 0 and ratio < cfg.min_recent_ratio:
        errs.append(
            f"全體 {cfg.recent_since} 年以後來源比例 {ratio:.4f} 低於 {cfg.min_recent_ratio}"
        )

    for e in errs:
        print(f"[不合格] {e}")
    if errs:
        print(f"[FAIL] 共 {len(errs)} 項不合格")
        return 1
    print("[PASS] 交件格式與配額全部通過（內容真假待派單者重開原文抽驗）")
    return 0
