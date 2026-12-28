"""文獻筆記核對：來源、引用編號、頁碼證據。"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness_case import REPO_ROOT, load_module  # noqa: E402 - 要先加路徑

verify_citations = load_module(
    "verify_citations", ".agents", "skills", "paper-research", "scripts", "verify_citations.py"
)

GOOD_KB = (
    "---\n"
    'project: "Demo"\n'
    'updated: "2026-12-03"\n'
    "source_count: 2\n"
    "tags: [paper-research, literature-review]\n"
    "---\n\n"
    "# Demo 調研\n\n"
    "## 4. 必讀代表性論文精要卡片\n"
    "### [1] Lost in the Middle（2024）\n"
    "- **出處**：https://arxiv.org/abs/2307.03172\n"
    "- **核心方法與數據**：20 份文件 QA 測試下降逾 20%（Section 3.2, p.4）；顯存需求：原文未載。\n\n"
    "### [2] Survey on Long Context（2025）\n"
    "- **出處**：https://doi.org/10.1145/1234567\n"
    "- **核心方法與數據**：比較長文檢索限制（Table 2）。\n\n"
    "## 5. Survey 綜述與限制／反例提醒\n"
    "- 見 [2] 指出長文檢索的算力門檻。\n\n"
    "## 7. 參考文獻清單\n"
    "- [1] Liu et al. (2024). Lost in the Middle. https://arxiv.org/abs/2307.03172\n"
    "- [2] Chen et al. (2025). Survey. https://doi.org/10.1145/1234567\n"
)


BAD_KB = (
    "---\n"
    'project: "Demo"\n'
    'updated: "2026-12-03"\n'
    "source_count: 1\n"
    "tags: [paper-research, literature-review]\n"
    "---\n\n"
    "# Demo 壞範例\n\n"
    "## 4. 必讀代表性論文精要卡片\n"
    "### [1] Fake Paper（2025）\n"
    "- **出處**：https://example.com/fake\n"
    "- **核心方法與數據**：效果非常好，參考 [9]，細節 TBD。\n\n"
    "## 7. 參考文獻清單\n"
    "- [1] Fake Paper. https://example.com/fake\n"
)


class TestVerifyCitations(unittest.TestCase):
    def test_valid_kb_and_deliberate_citation_structure_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            good_kb = root / "good-kb.md"
            good_kb.write_text(
                GOOD_KB,
                encoding="utf-8",
            )
            defects, stats = verify_citations.verify_file(good_kb)
            self.assertEqual(defects, [], defects)
            self.assertEqual(stats["refs"], 2)
            self.assertEqual(stats["cards_checked"], 2)

            # Verify --json CLI output on PASS
            proc_ok = subprocess.run(
                [
                    sys.executable,
                    str(
                        REPO_ROOT
                        / ".agents"
                        / "skills"
                        / "paper-research"
                        / "scripts"
                        / "verify_citations.py"
                    ),
                    str(good_kb),
                    "--json",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            self.assertEqual(proc_ok.returncode, 0, proc_ok.stderr)
            payload_ok = json.loads(proc_ok.stdout)
            self.assertEqual(payload_ok["status"], "PASS")
            self.assertEqual(payload_ok["defect_count"], 0)

            # Deliberate errors: fake URL, orphan cite [9], TBD, missing Survey section, card missing page/section evidence
            bad_kb = root / "bad-kb.md"
            bad_kb.write_text(
                BAD_KB,
                encoding="utf-8",
            )
            bad_defects, _ = verify_citations.verify_file(bad_kb)
            self.assertTrue(any("假網址" in d for d in bad_defects), bad_defects)
            self.assertTrue(any("孤兒引用編號 [9]" in d for d in bad_defects), bad_defects)
            self.assertTrue(any("TBD" in d for d in bad_defects), bad_defects)
            self.assertTrue(any("Survey／綜述／限制與反例" in d for d in bad_defects), bad_defects)
            self.assertTrue(
                any("缺少頁碼／章節／圖表證據線索" in d for d in bad_defects), bad_defects
            )

            # Verify --json CLI output on FAIL returns exit code 1
            proc_bad = subprocess.run(
                [
                    sys.executable,
                    str(
                        REPO_ROOT
                        / ".agents"
                        / "skills"
                        / "paper-research"
                        / "scripts"
                        / "verify_citations.py"
                    ),
                    str(bad_kb),
                    "--json",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            self.assertEqual(proc_bad.returncode, 1)
            payload_bad = json.loads(proc_bad.stdout)
            self.assertEqual(payload_bad["status"], "FAIL")
            self.assertGreaterEqual(payload_bad["defect_count"], 5)

    def test_patent_sources_claims_and_excluded_table(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            good_patent_kb = root / "patent-good.md"
            good_patent_kb.write_text(
                "---\n"
                'project: "PatentDemo"\n'
                'updated: "2026-12-11"\n'
                "source_count: 2\n"
                "tags: [paper-research, literature-review]\n"
                "---\n\n"
                "# PatentDemo 專利與文獻調研\n\n"
                "## 4. 必讀代表性論文精要卡片\n"
                "### [1] 智慧排程方法專利（2024）\n"
                "- **出處**：US 10,123,456 B2\n"
                "- **核心方法與數據**：請求項 1 提出雙階段排程機制。\n\n"
                "### [2] 教學回饋裝置專利（2025）\n"
                "- **出處**：TW I789012 B\n"
                "- **核心方法與數據**：Claim 2 描述跨班去識別化記錄方式。\n\n"
                "## 5. Survey 綜述與限制／反例提醒\n"
                "- 參考 [1] 與 [2] 的實務限制。\n\n"
                "## 7. 參考文獻清單\n"
                "- [1] Acme Corp. (2024). *智慧排程方法專利*. US 10,123,456 B2\n"
                "- [2] Beta Lab (2025). *教學回饋裝置專利*. TW I789012 B\n\n"
                "## 已查未採用（全收錄制：查過的都留紀錄）\n"
                "| 標題 | 類型 | 連結 | 查閱日 | 排除理由 |\n"
                "| :--- | :--- | :--- | :--- | :--- |\n"
                "| 舊式排程專利 | 專利 | US 9,000,001 B1 | 2026-12-11 | 任務不同 |\n",
                encoding="utf-8",
            )
            defects, stats = verify_citations.verify_file(good_patent_kb)
            self.assertEqual(defects, [], defects)
            self.assertEqual(stats["refs"], 2)
            self.assertEqual(stats["cards_checked"], 2)

            bad_patent_kb = root / "patent-bad.md"
            bad_patent_kb.write_text(
                "---\n"
                'project: "PatentDemo"\n'
                'updated: "2026-12-11"\n'
                "source_count: 1\n"
                "tags: [paper-research, literature-review]\n"
                "---\n\n"
                "# PatentDemo 壞範例\n\n"
                "## 4. 必讀代表性論文精要卡片\n"
                "### [1] 未附合法專利號與證據\n"
                "- **出處**：假專利 123\n"
                "- **核心方法與數據**：效果不錯。\n\n"
                "## 5. Survey 綜述與限制／反例提醒\n"
                "- 參考 [1]。\n\n"
                "## 7. 參考文獻清單\n"
                "- [1] Fake Patent (2025). 假專利 123\n",
                encoding="utf-8",
            )
            bad_defects, _ = verify_citations.verify_file(bad_patent_kb)
            self.assertTrue(any("缺少真實來源" in d for d in bad_defects), bad_defects)
            self.assertTrue(
                any("缺少頁碼／章節／圖表證據線索" in d for d in bad_defects), bad_defects
            )


if __name__ == "__main__":
    unittest.main()
