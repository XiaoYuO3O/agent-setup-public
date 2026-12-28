"""共用零件：執行別的程式。重點是時限一定有用，而且警告不會混進結果。"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[1] / ".agents/skills"
sys.path.insert(0, str(SKILLS / "end-work/scripts"))

from wrapup import process  # noqa: E402 - 要先加路徑才找得到

CHILD = "import subprocess, sys; subprocess.run([sys.executable, '-c', '{}'])"
SLEEP = "import time; time.sleep(30)"


class RunTest(unittest.TestCase):
    """執行一個程式。"""

    def run_code(self, code: str, timeout: float | None = None) -> process.Done:
        """用 Python 跑一小段程式。"""
        return process.run([sys.executable, "-c", code], Path.cwd(), timeout)

    def test_output_and_errors_are_kept_apart(self) -> None:
        """一般輸出和錯誤輸出分開，中文不會壞。"""
        done = self.run_code(
            "import sys; print('結果'); print('警告', file=sys.stderr); sys.exit(3)"
        )
        self.assertEqual((3, "結果\n", "警告\n"), (done.code, done.out, done.err))
        self.assertEqual("結果\n警告\n", done.text)

    def test_time_limit_also_stops_what_it_started(self) -> None:
        """它再叫出來的程式也要一起停，不能一直等。"""
        begin = time.time()
        done = self.run_code(CHILD.format(SLEEP), timeout=2)
        self.assertEqual(-1, done.code)
        self.assertIn("已經停掉", done.err)
        self.assertLess(time.time() - begin, 15)

    def test_missing_program(self) -> None:
        """程式不存在是失敗，不是當掉。"""
        self.assertEqual(-1, process.run(["沒有這個程式"], Path.cwd()).code)


class EntryTest(unittest.TestCase):
    """開工套件的入口。"""

    def test_old_shared_parts_are_explained(self) -> None:
        """只更新了其中一個技能時，要說清楚，不能丟出看不懂的錯誤。"""
        with tempfile.TemporaryDirectory() as folder:
            entry = Path(folder) / "start-work/scripts/start.py"
            entry.parent.mkdir(parents=True)
            entry.write_bytes((SKILLS / "start-work/scripts/start.py").read_bytes())
            (Path(folder) / "end-work/scripts/wrapup").mkdir(parents=True)
            words = [sys.executable, "-X", "utf8", str(entry)]
            done = subprocess.run(words, capture_output=True, encoding="utf-8")
        self.assertEqual(1, done.returncode)
        self.assertIn("兩個技能要一起同步", done.stderr)
        self.assertNotIn("Traceback", done.stderr)


if __name__ == "__main__":
    unittest.main()
