"""故意放錯，確認檢查抓得到；不連網。"""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .files import DEFAULT_REL_DIR, DEFAULT_REL_OUT
from .lookup import classify, run
from .sources import NET_ERROR

# ---------------- 自測：離線假官方紀錄 ----------------
SENTINEL = "不該出現在輸出的機密標題"


def _fake_sources() -> List[Dict[str, Any]]:
    return [
        {
            "id_local": "D1-1",
            "title": "Attention Is All You Need",
            "authors": "Ashish Vaswani, Noam Shazeer",
            "year": 2017,
            "url": "https://arxiv.org/abs/1706.03762",
            "verified_by": "http://export.arxiv.org/api/query?id_list=1706.03762",
        },
        {
            "id_local": "D1-2",
            "title": "Deep Residual Learning for Image Recognition",
            "authors": "Kaiming He, Xiangyu Zhang",
            "year": 2016,
            "url": "https://doi.org/10.1109/CVPR.2016.90",
            "verified_by": "https://api.openalex.org/works/doi:10.1109/CVPR.2016.90",
        },
        {
            "id_local": "D2-1",
            "title": "Example Project Docs",
            "authors": "Example Org",
            "year": 2025,
            "url": "https://example.org/docs",
            "verified_by": "https://example.org/docs",
        },
        {
            "id_local": "D2-2",
            "title": "octo/widget",
            "authors": "octo",
            "year": 2024,
            "url": "https://github.com/octo/widget",
            "verified_by": "https://github.com/octo/widget",
        },
    ]


def _fake_records() -> Dict[str, Dict[str, Any]]:
    return {
        "1706.03762": {
            "title": "Attention Is All You Need",
            "authors": ["Ashish Vaswani", "Noam Shazeer"],
            "year": 2017,
            "via": "arxiv",
        },
        "10.1109/CVPR.2016.90": {
            "title": "Deep Residual Learning for Image Recognition",
            "authors": ["Kaiming He"],
            "year": 2016,
            "via": "openalex",
        },
        "https://example.org/docs": {
            "title": "Example Project Docs - Example Org",
            "authors": [],
            "year": None,
            "via": "page",
            "status_code": 200,
        },
        "octo/widget": {"title": "octo/widget", "authors": ["octo"], "year": 2024, "via": "github"},
    }


def _fake_fetchers(recs: Dict[str, Dict[str, Any]]) -> Dict[str, Callable[..., Any]]:
    def one(key: str) -> Optional[dict]:
        return recs.get(key)

    return {
        "arxiv_batch": lambda ids: {i: recs[i] for i in ids if i in recs},
        "doi": one,
        "acl": one,
        "github": one,
        "patent": one,
        "page": one,
    }


def _all_net_down() -> Dict[str, Callable[..., Any]]:
    down = {"status_code": NET_ERROR}
    return {
        "arxiv_batch": lambda ids: {"__error__": NET_ERROR},
        "doi": lambda k: down,
        "acl": lambda k: down,
        "github": lambda k: down,
        "patent": lambda k: down,
        "page": lambda k: down,
    }


Mutator = Callable[[List[Dict[str, Any]], Dict[str, Dict[str, Any]]], Any]


def self_test_cases() -> List[Tuple[str, Mutator, int, str]]:
    """(名稱, 突變(來源, 官方紀錄), 預期結束碼, 輸出必含的規則訊息)；全部走 --online 路徑但用假官方紀錄。"""
    return [
        ("合格基準", lambda s, r: None, 0, "[PASS]"),
        (
            "標題不符",
            lambda s, r: r["1706.03762"].update(title="A Totally Different Paper On Cats"),
            1,
            "標題相似度",
        ),
        (
            "第一作者不符",
            lambda s, r: r["10.1109/CVPR.2016.90"].update(authors=["Someone Else", "Kaiming He"]),
            1,
            "第一作者不符",
        ),
        ("年份差超過 1", lambda s, r: s[0].update(year=2021), 1, "年份差超過 1"),
        ("查無官方紀錄", lambda s, r: r.pop("octo/widget"), 1, "查無官方紀錄"),
        (
            "HTTP 錯誤碼",
            lambda s, r: r["https://example.org/docs"].update(status_code=404),
            1,
            "查無官方紀錄（HTTP 404）",
        ),
        (
            "網頁標題差異大",
            lambda s, r: r["https://example.org/docs"].update(title="Login"),
            1,
            "網頁標題與來源差異大",
        ),
    ]


def _write_raw(tmp: Path, sources: List[Dict[str, Any]]) -> Path:
    raw = tmp / DEFAULT_REL_DIR
    raw.mkdir(parents=True, exist_ok=True)
    by_dim: Dict[str, List[Dict[str, Any]]] = {}
    for s in sources:
        by_dim.setdefault(str(s.get("id_local") or "D1").split("-")[0], []).append(s)
    for dim, srcs in by_dim.items():
        (raw / f"{dim}.json").write_text(
            json.dumps({"dimension": dim, "sources": srcs}, ensure_ascii=False), encoding="utf-8"
        )
    return raw


def _capture(fn: Callable[[], int]) -> Tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = fn()
    return code, buf.getvalue()


def run_case(
    mutate: Mutator, online: bool = True, fetchers: Optional[Dict[str, Callable[..., Any]]] = None
) -> Tuple[int, str]:
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        sources, recs = _fake_sources(), _fake_records()
        mutate(sources, recs)
        raw = _write_raw(tmp, sources)
        return _capture(
            lambda: run(raw, tmp / DEFAULT_REL_OUT, online, fetchers or _fake_fetchers(recs))
        )


def self_test(main: Callable[..., int]) -> int:
    """每條規則各放一筆故意不合格的假資料，斷言結束碼與輸出含該規則的訊息（不只斷言回 1）。

    main 由指令列那一層傳進來，這裡才不用反過來引用它。
    """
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
