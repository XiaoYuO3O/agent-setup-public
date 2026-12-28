"""修復迴圈：四種停止條件和三個紀錄檔。"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness_case import load_module  # noqa: E402 - 要先加路徑

run_loop = load_module("run_loop", "templates", "project-starter", "scripts", "run_loop.py")


class TestRunLoop(unittest.TestCase):
    def test_selftest_and_blocked_handoff_separation(self) -> None:
        # Built-in 5-ending selftest
        self.assertEqual(run_loop.run_selftest(), 0)

        # Explicitly verify Blocked vs Failed separation in loop_handoff.md
        with tempfile.TemporaryDirectory() as tmp:
            cfg = run_loop.LoopConfig(
                max_iters=3,
                state_dir=Path(tmp) / "state",
                task_name="firebase-deploy",
            )
            res = run_loop.run_repair_loop(
                verifier=lambda: ["Firestore 尚未啟用"],
                worker=lambda defects, rnd: {
                    "blocked": "需人類至 Firebase 網頁控制台點啟用 asia-east1"
                },
                config=cfg,
            )
            self.assertEqual(res.status, "HANDOFF_BLOCKED")
            assert res.handoff_file is not None
            assert res.checkpoint_file is not None
            assert res.runs_file is not None
            md = res.handoff_file.read_text(encoding="utf-8")
            self.assertIn("## ❌ 失敗／待修項目", md)
            self.assertIn("## ⏸️ 受阻／等外部條件", md)
            self.assertIn("## 🧪 未驗證項目", md)
            self.assertIn("需人類至 Firebase 網頁控制台點啟用 asia-east1", md)
            ckpt = json.loads(res.checkpoint_file.read_text(encoding="utf-8"))
            self.assertEqual(ckpt["status"], "HANDOFF_BLOCKED")
            self.assertIn("Firebase", ckpt["blocked_reason"])
            runs_lines = [
                json.loads(ln)
                for ln in res.runs_file.read_text(encoding="utf-8").splitlines()
                if ln.strip()
            ]
            self.assertEqual(runs_lines[-1]["decision"], "HANDOFF_BLOCKED")


if __name__ == "__main__":
    unittest.main()
