"""簡報規格檢查。"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness_case import load_module  # noqa: E402 - 要先加路徑

check_deck = load_module("check_deck", ".agents", "skills", "15-slides", "scripts", "check_deck.py")


class TestCheckDeck(unittest.TestCase):
    def test_valid_and_deliberate_bad_decks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "bg.png").write_bytes(b"fake-png")

            good_spec = root / "good.json"
            good_spec.write_text(
                json.dumps(
                    {
                        "theme": "exec-report",
                        "page_numbers": True,
                        "slides": [
                            {"layout": "title", "title": "實驗總結", "bg_image": "bg.png"},
                            {
                                "layout": "exec_summary",
                                "title": "結論先行：先維持原方案不降噪",
                                "kpis": [
                                    {
                                        "value": "0.17",
                                        "label": "錯字率",
                                        "detail": "[PASS]最佳[/PASS]",
                                    }
                                ],
                                "summary_items": ["[PASS]結論明確[/PASS]"],
                            },
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            self.assertEqual(check_deck.check_deck_spec(good_spec), [])

            # Deliberate multi-defect deck
            bad_spec = root / "bad.json"
            bad_spec.write_text(
                json.dumps(
                    {
                        "theme": "exec-report",
                        "page_numbers": False,
                        "slides": [
                            {
                                "layout": "bullets",
                                "title": "這是一個故意超過四十五個字元的超級無敵爆炸長標題用來測試溢框攔截功能到底有沒有正常運作而且再加十個字確保超過門檻",
                                "bullets": [f"item {i}" for i in range(9)],
                                "bg_image": "not_found.png",
                            },
                            {
                                "layout": "table",
                                "title": "[PASS]標籤忘了關",
                                "headers": ["A", "B"],
                                "rows": [["TODO", "student_name"]],
                                "highlight_rows": [9],
                            },
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            defects = check_deck.check_deck_spec(bad_spec, edu_mode=True)
            self.assertTrue(any("page_numbers" in d for d in defects), defects)
            self.assertTrue(any("標題過長" in d for d in defects), defects)
            self.assertTrue(any("bullets 數量過多" in d for d in defects), defects)
            self.assertTrue(any("not_found.png" in d for d in defects), defects)
            self.assertTrue(any("標籤未成對閉合" in d for d in defects), defects)
            self.assertTrue(any("highlight_rows" in d for d in defects), defects)
            self.assertTrue(any("佔位文字" in d for d in defects), defects)
            self.assertTrue(any("去識別化紅線" in d for d in defects), defects)


if __name__ == "__main__":
    unittest.main()
