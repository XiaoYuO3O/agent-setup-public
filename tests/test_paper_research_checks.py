#!/usr/bin/env python3
"""paper-research 交件檢核 check_raw.py 與書目核對 bib_check.py 的故意放錯測試（H7 閉環）。

- 每條規則各一筆故意不合格假資料，斷言輸出含該規則訊息（不只斷言結束碼）。
- 不帶參數在空資料夾執行要 Exit 0（Stop hook 會無參數呼叫 scripts/check_*.py）。
- 把檢核故意弄壞（突變），自測必須失敗：證明自測不是空跑通過。
全部離線，不連網。
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = REPO_ROOT / ".agents" / "skills" / "paper-research" / "scripts"
CHECK_RAW = SCRIPTS / "check_raw.py"
BIB_CHECK = SCRIPTS / "bib_check.py"

os.environ.setdefault("PYTHONIOENCODING", "utf-8")


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


check_raw = _load("pr_check_raw", CHECK_RAW)
bib_check = _load("pr_bib_check", BIB_CHECK)


def _cli(script: Path, *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    return subprocess.run(
        [sys.executable, "-X", "utf8", str(script), *args],
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=120,
        check=False,
    )


def _quiet(fn):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = fn()
    return code, buf.getvalue()


class TestCheckRaw(unittest.TestCase):
    def test_self_test_cli_every_rule_caught(self) -> None:
        r = _cli(CHECK_RAW, "--self-test")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("[自測 PASS]", r.stdout)
        self.assertNotIn("NG ", r.stdout)
        self.assertGreaterEqual(r.stdout.count("[自測] OK"), 30)

    def test_each_rule_reports_its_own_message(self) -> None:
        for name, mutate, want_code, want_msg, overrides in check_raw.self_test_cases():
            with self.subTest(rule=name):
                code, out = check_raw._run_case(mutate, replace(check_raw.Config(), **overrides))
                self.assertEqual(code, want_code, out)
                self.assertIn(want_msg, out)

    def test_no_args_in_empty_folder_exit_0(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            r = _cli(CHECK_RAW, cwd=Path(tmp))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("沒有東西要驗", r.stdout)

    def test_explicit_missing_data_exit_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            r = _cli(CHECK_RAW, "--dir", "research/antigravity_raw", cwd=Path(tmp))
            self.assertEqual(r.returncode, 2, r.stdout)
            r = _cli(CHECK_RAW, "--dims", "3", cwd=Path(tmp))
            self.assertEqual(r.returncode, 2, r.stdout)
            self.assertIn("缺檔", r.stdout)

    def test_no_args_checks_existing_files_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "research" / "antigravity_raw"
            raw.mkdir(parents=True)
            for d in ("D1", "D2"):  # 只放兩個維度：不帶參數時不要求 D3 之後
                (raw / f"{d}.json").write_text(
                    json.dumps(check_raw._good_dim(d), ensure_ascii=False), encoding="utf-8"
                )
            r = _cli(CHECK_RAW, cwd=Path(tmp))
            self.assertEqual(r.returncode, 0, r.stdout)
            bad = check_raw._good_dim("D2")
            bad["sources"][0]["url"] = "ftp://x"
            (raw / "D2.json").write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
            r = _cli(CHECK_RAW, cwd=Path(tmp))
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("D2:D2-1 url 須為 http(s)", r.stdout)

    def test_mutated_checker_makes_self_test_fail(self) -> None:
        with mock.patch("rawcheck.check.LICENSED_TYPES", set()):
            code, out = _quiet(lambda: check_raw.self_test(check_raw.main))
        self.assertEqual(code, 1)
        self.assertIn("NG  授權缺欄位", out)
        with mock.patch("rawcheck.check.DATE_RE", re.compile(r".*")):
            code, out = _quiet(lambda: check_raw.self_test(check_raw.main))
        self.assertEqual(code, 1)
        self.assertIn("NG  查閱日格式", out)

    def test_codes_dims_and_profiles(self) -> None:
        self.assertEqual(
            check_raw.parse_codes("S1-S3,R1-2,M9"), {"S1", "S2", "S3", "R1", "R2", "M9"}
        )
        with self.assertRaises(ValueError):
            check_raw.parse_codes("S3-S1")
        self.assertEqual(check_raw.parse_dims("3"), ["D1", "D2", "D3"])
        self.assertEqual(check_raw.parse_dims("D2,D5"), ["D2", "D5"])
        no_survey = lambda d: [s.update(category="sota") for k in d for s in d[k]["sources"]]  # noqa: E731
        code, _ = check_raw._run_case(no_survey, check_raw.Config())
        self.assertEqual(code, 1)  # paper：要綜述與反例
        sol = check_raw.Config(required_categories=(), min_recent_ratio=0.0)
        code, out = check_raw._run_case(no_survey, sol)
        self.assertEqual(code, 0, out)  # solutions／naming：不要求


class TestBibCheck(unittest.TestCase):
    def test_self_test_cli_every_rule_caught(self) -> None:
        r = _cli(BIB_CHECK, "--self-test")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("[自測 PASS]", r.stdout)
        self.assertNotIn("NG ", r.stdout)

    def test_each_rule_reports_its_own_message(self) -> None:
        for name, mutate, want_code, want_msg in bib_check.self_test_cases():
            with self.subTest(rule=name):
                code, out = bib_check.run_case(mutate)
                self.assertEqual(code, want_code, out)
                self.assertIn(want_msg, out)

    def test_no_args_in_empty_folder_exit_0(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            r = _cli(BIB_CHECK, cwd=Path(tmp))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("沒有東西要驗", r.stdout)

    def test_no_args_never_goes_online(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bib_check._write_raw(Path(tmp), bib_check._fake_sources())
            with mock.patch("bibcheck.sources.get", side_effect=AssertionError("不帶參數不得連網")):
                code, out = _quiet(lambda: bib_check.main([], cwd=Path(tmp)))
            self.assertEqual(code, 0, out)
            self.assertIn("還沒核對", out)

    def test_mutated_checker_makes_self_test_fail(self) -> None:
        with mock.patch("bibcheck.compare.TITLE_MIN", 0.0):
            code, out = _quiet(lambda: bib_check.self_test(bib_check.main))
        self.assertEqual(code, 1)
        self.assertIn("NG  標題不符", out)


if __name__ == "__main__":
    unittest.main()
