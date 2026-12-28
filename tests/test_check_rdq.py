"""需求規格和驗收條件的檢查。"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness_case import REPO_ROOT, load_module  # noqa: E402 - 要先加路徑

check_rdq = load_module("check_rdq", ".agents", "skills", "rdq", "scripts", "check_rdq.py")

GOOD_SPEC = (
    "---\n"
    "rdq_version: 2\n"
    "domain: dev\n"
    "project_scale: lightweight\n"
    "status: draft\n"
    "---\n\n"
    "# RDQ 需求規格：班級抽籤工具\n\n"
    "## 一句話任務\n"
    "為導師打造單檔 HTML 班級座號抽籤網頁。\n\n"
    "## ❓ 假設\n"
    "- 預設座號 1–35 號\n\n"
    "## ❌ 排除項\n"
    "- 不串接雲端資料庫、不收學生真實姓名\n\n"
    "## 📋 一段式需求規格\n"
    "產出 **單檔 HTML** 抽籤工具，僅輸入 **班級與座號範圍**，支援防重複抽出與重置。\n"
)


BAD_SPEC = (
    "---\n"
    "domain: unknown\n"
    "project_scale: huge\n"
    "status: pending\n"
    "---\n\n"
    "# 壞規格\n"
    "## 一句話任務\n"
    "功能 TBD，細節如上所述。\n"
)


class TestCheckRdq(unittest.TestCase):
    def test_valid_spec_rubric_and_deliberate_vague_or_draft_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            good_spec = root / "需求.md"
            good_spec.write_text(
                GOOD_SPEC,
                encoding="utf-8",
            )
            good_rubric = root / "rubric.md"
            good_rubric.write_text(
                "# 驗收條件表（凍結版）\n\n"
                "> 規則：禁用良好、美觀等模糊詞。\n\n"
                "## 一、硬檢核（Deterministic）\n"
                "- [ ] **H1**：執行 `python3 scripts/workspace_doctor.py --offline` 回傳 Exit Code `0`。\n"
                "- [ ] **H2**：程式碼內不含學生姓名輸入欄位。\n",
                encoding="utf-8",
            )

            # Draft passes default check, but fails --require-confirmed gate
            d_spec_ok, _ = check_rdq.check_spec_file(good_spec, require_confirmed=False)
            self.assertEqual(d_spec_ok, [], d_spec_ok)
            d_spec_gate, _ = check_rdq.check_spec_file(good_spec, require_confirmed=True)
            self.assertTrue(any("硬停點阻擋" in d for d in d_spec_gate), d_spec_gate)

            d_rubric_ok, _ = check_rdq.check_rubric_file(good_rubric)
            self.assertEqual(d_rubric_ok, [], d_rubric_ok)

            # Real repo rubric.md must also pass without false positives
            d_repo_rubric, _ = check_rdq.check_rubric_file(REPO_ROOT / "rubric.md")
            self.assertEqual(d_repo_rubric, [], d_repo_rubric)

            # Deliberate errors: bad scale, TBD, vague adjectives 美觀/良好, missing freeze & hard check
            bad_spec = root / "bad-spec.md"
            bad_spec.write_text(
                BAD_SPEC,
                encoding="utf-8",
            )
            bad_rubric = root / "bad-rubric.md"
            bad_rubric.write_text(
                "# 驗收清單\n\n- [ ] 介面美觀、體驗流暢且效能良好。\n",
                encoding="utf-8",
            )
            proc_bad = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / ".agents" / "skills" / "rdq" / "scripts" / "check_rdq.py"),
                    "--spec",
                    str(bad_spec),
                    "--rubric",
                    str(bad_rubric),
                    "--json",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            self.assertEqual(proc_bad.returncode, 1)
            payload = json.loads(proc_bad.stdout)
            self.assertEqual(payload["status"], "FAIL")
            joined = "\n".join(payload["defects"])
            self.assertIn("domain", joined)
            self.assertIn("project_scale", joined)
            self.assertIn("TBD", joined)
            self.assertIn("如上所述", joined)
            self.assertIn("美觀", joined)
            self.assertIn("流暢", joined)
            self.assertIn("良好", joined)
            self.assertIn("凍結", joined)


if __name__ == "__main__":
    unittest.main()
