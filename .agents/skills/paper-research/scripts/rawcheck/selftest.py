"""故意放錯，確認檢查抓得到。"""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
from dataclasses import replace
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

from .check import run
from .rules import THIS_YEAR, Config

# ---------------- 自測：每條規則一筆故意不合格的假資料 ----------------
SELF_TEST_DIMS = ["D1", "D2", "D3"]


def _good_source(dim: str, n: int, year: int, category: str) -> Dict[str, Any]:
    return {
        "id_local": f"{dim}-{n}",
        "title": "假標題",
        "authors": "假作者",
        "year": year,
        "venue": "假會議",
        "url": "https://example.org/a",
        "verified_by": "https://api.openalex.org/works/x",
        "type": "paper",
        "category": category,
        "accessed": "2026-12-21",
        "adopt": True,
        "reason_zh": "假理由",
        "relevance_zh": "假關聯",
        "spec_refs": ["S1"],
        "key_claims": [{"text_zh": "假主張", "evidence": "Sec 1"}],
        "patent_meta": None,
    }


def _good_dim(dim: str, n_sources: int = 4) -> Dict[str, Any]:
    cats = ["survey", "counterexample", "sota", "classic"]
    return {
        "dimension": dim,
        "summary_zh": "假摘要",
        "sources": [
            _good_source(dim, i + 1, THIS_YEAR - 1 if i % 2 else 2019, cats[i % 4])
            for i in range(n_sources)
        ],
        "not_adopted": [],
        "design_implications": ["假"],
        "rdq_candidates": [],
        "pitfalls": ["假"],
    }


def _src(d: Dict[str, Any], dim: str = "D1", i: int = 0) -> Dict[str, Any]:
    return d[dim]["sources"][i]


SENTINEL = "不該出現在輸出的機密標題"


Mutator = Callable[[Dict[str, Any]], Any]


def _shape_cases(codes: Dict[str, Any]) -> List[Tuple[str, Mutator, int, str, Dict[str, Any]]]:
    """整份檔案的樣子。"""
    return [
        ("合格基準", lambda d: None, 0, "[PASS]", {}),
        ("合格基準（限定代號）", lambda d: None, 0, "[PASS]", codes),
        ("頂層不是物件", lambda d: d.__setitem__("D2", []), 1, "D2 頂層須為物件", {}),
        ("缺 summary_zh", lambda d: d["D2"].update(summary_zh=""), 1, "D2 缺 summary_zh", {}),
        (
            "清單欄位型別錯",
            lambda d: d["D2"].update(design_implications="假"),
            1,
            "design_implications 須為清單",
            {},
        ),
        (
            "來源不足",
            lambda d: d["D3"].update(sources=d["D3"]["sources"][:2]),
            1,
            "sources 至少 4 項",
            {},
        ),
        (
            "sources 內非物件",
            lambda d: d["D3"]["sources"].append("字串"),
            1,
            "sources 內有非物件項目",
            {},
        ),
        (
            "id 對錯維度",
            lambda d: _src(d, "D2").update(id_local="D3-99"),
            1,
            "id_local 須為 D2-<序號>",
            {},
        ),
    ]


def _field_cases(codes: Dict[str, Any]) -> List[Tuple[str, Mutator, int, str, Dict[str, Any]]]:
    """每一筆來源的欄位。"""
    return [
        ("id 重複", lambda d: _src(d, "D1", 1).update(id_local="D1-1"), 1, "id_local 重複", {}),
        ("缺必填文字欄位", lambda d: _src(d).update(venue=""), 1, "缺 venue", {}),
        ("年份越界", lambda d: _src(d).update(year=THIS_YEAR + 5), 1, "year 須為", {}),
        ("年份是布林", lambda d: _src(d).update(year=True), 1, "year 須為", {}),
        ("url 不是連結", lambda d: _src(d).update(url="原文在書上"), 1, "url 須為 http(s)", {}),
        (
            "verified_by 不是連結",
            lambda d: _src(d).update(verified_by=""),
            1,
            "verified_by 須為官方紀錄連結",
            {},
        ),
        ("type 不在允許值", lambda d: _src(d).update(type="blog"), 1, "type 不在允許值", {}),
        (
            "category 不在允許值",
            lambda d: _src(d).update(category="misc"),
            1,
            "category 不在允許值",
            {},
        ),
        (
            "查閱日格式",
            lambda d: _src(d).update(accessed="12/21"),
            1,
            "accessed 須為 YYYY-MM-DD",
            {},
        ),
        ("adopt 不是布林", lambda d: _src(d).update(adopt="yes"), 1, "adopt 須為 true/false", {}),
        ("key_claims 空", lambda d: _src(d).update(key_claims=[]), 1, "key_claims 至少 1 條", {}),
        (
            "缺 evidence",
            lambda d: _src(d)["key_claims"][0].update(evidence=""),
            1,
            "key_claims 第 1 條缺",
            {},
        ),
        (
            "spec_refs 不是清單",
            lambda d: _src(d).update(spec_refs="S1"),
            1,
            "spec_refs 須為清單",
            {},
        ),
        ("採用但沒對到規格", lambda d: _src(d).update(spec_refs=[]), 1, "spec_refs 至少 1 項", {}),
    ]


def _quota_cases(codes: Dict[str, Any]) -> List[Tuple[str, Mutator, int, str, Dict[str, Any]]]:
    """代號、專利、授權和配額。"""
    return [
        (
            "代號不在清單",
            lambda d: _src(d).update(spec_refs=["S99"]),
            1,
            "不在允許的代號清單",
            codes,
        ),
        (
            "專利缺欄位",
            lambda d: _src(d).update(type="patent", patent_meta={"number": "X"}),
            1,
            "專利須填 patent_meta",
            {},
        ),
        (
            "授權缺欄位",
            lambda d: _src(d).update(type="code", license="MIT"),
            1,
            "須填 license 與 license_url",
            {},
        ),
        (
            "未採用缺欄位",
            lambda d: d["D1"]["not_adopted"].append({"title": "假"}),
            1,
            "not_adopted 第 1 項缺",
            {},
        ),
        (
            "沒有綜述",
            lambda d: [
                s.update(category="sota")
                for k in d
                for s in d[k]["sources"]
                if s["category"] == "survey"
            ],
            1,
            "category=survey",
            {},
        ),
        (
            "沒有反例",
            lambda d: [
                s.update(category="sota")
                for k in d
                for s in d[k]["sources"]
                if s["category"] == "counterexample"
            ],
            1,
            "category=counterexample",
            {},
        ),
        (
            "近年比例不足",
            lambda d: [s.update(year=2010) for k in d for s in d[k]["sources"]],
            1,
            "年以後來源比例",
            {},
        ),
    ]


def self_test_cases() -> List[Tuple[str, Mutator, int, str, Dict[str, Any]]]:
    """(名稱, 突變, 預期結束碼, 輸出必含的規則訊息, Config 覆寫)。"""
    codes = {"allowed_codes": {"S1", "R1"}}
    return _shape_cases(codes) + _field_cases(codes) + _quota_cases(codes)


def _run_case(mutate: Mutator, cfg: Config) -> Tuple[int, str]:
    with tempfile.TemporaryDirectory() as tmp:
        data: Dict[str, Any] = {d: _good_dim(d) for d in SELF_TEST_DIMS}
        mutate(data)
        for d, v in data.items():
            (Path(tmp) / f"{d}.json").write_text(
                json.dumps(v, ensure_ascii=False), encoding="utf-8"
            )
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = run(Path(tmp), SELF_TEST_DIMS, cfg)
        return code, buf.getvalue()


def _capture(fn: Callable[[], int]) -> Tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = fn()
    return code, buf.getvalue()


def self_test(main: Callable[..., int]) -> int:
    """每條規則各放一筆故意不合格的假資料，斷言結束碼與輸出含該規則的訊息（不只斷言回 1）。

    main 由指令列那一層傳進來，這裡才不用反過來引用它。
    """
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
