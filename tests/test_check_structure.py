"""程式分工檢查：擠在一起要擋、舊帳只能變少、一種檢查壞了其他照跑但不能算通過。"""

from __future__ import annotations

import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "templates" / "project-starter" / "scripts"
SCRIPTS = TEMPLATE if (TEMPLATE / "structure").is_dir() else ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

from structure import cli, config, debt  # noqa: E402 - 要先加路徑
from structure.finding import Finding  # noqa: E402 - 要先加路徑


class StructureCase(unittest.TestCase):
    """每個測試都用一個全新的假專案，上限調小比較好測。"""

    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        self.limits = {
            "max_file_lines": 20,
            "max_test_lines": 30,
            "max_function_lines": 10,
            "max_inline_lines": 5,
        }
        self.settings()

    def write(self, name: str, text: str) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))

    def settings(self, **more: object) -> None:
        self.write(config.CONFIG, json.dumps({**self.limits, **more}, ensure_ascii=False))

    def run_cli(self, *args: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(list(args), self.root)
        return code, out.getvalue()

    def assert_fails(self, *parts: str) -> None:
        code, text = self.run_cli()
        self.assertEqual(code, 1, text)
        for part in parts:
            self.assertIn(part, text)

    def assert_passes(self) -> None:
        code, text = self.run_cli()
        self.assertEqual(code, 0, text)


class CheckTest(StructureCase):
    def test_a_small_tidy_project_passes(self) -> None:
        self.write("app.py", "import tools\n\nprint(tools)\n")
        self.write("tools.py", "X = 1\n")
        self.write("index.html", '<link rel="stylesheet" href="a.css"><script src="a.js"></script>')
        self.assert_passes()

    def test_a_long_file_fails_but_tests_may_be_longer(self) -> None:
        self.write("tests/test_app.py", "x = 1\n" * 25)
        self.assert_passes()
        self.write("app.py", "x = 1\n" * 25)
        self.assert_fails("app.py：25 行，超過 20 行")

    def test_a_long_function_fails(self) -> None:
        self.write("app.py", "def big():\n" + "    x = 1\n" * 12)
        self.assert_fails("big() 13 行")

    def test_everything_inside_one_page_fails(self) -> None:
        css, js = "a{}\n" * 4, "f();\n" * 4
        self.write("index.html", f"<style>\n{css}</style><script>\n{js}</script>")
        self.assert_fails("index.html：內嵌 CSS 4 行、JavaScript 4 行")

    def test_one_very_long_line_does_not_get_around_the_limit(self) -> None:
        self.write("index.html", f"<script>{'f();' * 200}</script>")
        self.assert_fails("index.html：內嵌")

    def test_data_inside_a_page_is_not_code(self) -> None:
        data = "1,\n" * 50
        self.write("index.html", f'<script type="application/json">[{data}1]</script>')
        self.assert_passes()

    def test_a_second_long_function_is_not_hidden_by_the_first(self) -> None:
        one, two = ("def {}():\n".format(x) + "    x = 1\n" * n for x, n in (("a", 30), ("b", 15)))
        self.write("app.py", one)
        self.run_cli("--init")
        self.write("app.py", one.replace("    x = 1\n", "", 5) + two)
        self.assert_fails("a() 26 行、b() 16 行")

    def test_a_commented_out_script_is_not_code(self) -> None:
        self.write("index.html", f"<!-- <script>\n{'f();' * 200}</script> -->")
        self.assert_passes()

    def test_test_files_of_other_languages_may_be_longer(self) -> None:
        for name in ("a.test.js", "b.spec.ts", "__tests__/c.js", "conftest.py", "d_test.go"):
            self.write(name, "x = 1\n" * 25)
        self.assert_passes()

    def test_only_the_top_data_folder_is_excluded(self) -> None:
        self.write("data/big.py", "x = 1\n" * 99)
        self.assert_passes()
        self.write("app/models/user.py", "x = 1\n" * 25)
        self.assert_fails("app/models/user.py")

    def test_ignored_and_excluded_files_are_not_checked(self) -> None:
        self.write(".gitignore", "local/\n")
        for folder in ("local", "data", "web/vendor"):
            self.write(f"{folder}/big.py", "x = 1\n" * 99)
        self.write("lib.min.js", "x\n" * 99)
        self.assert_passes()


class CycleTest(StructureCase):
    def test_python_files_importing_each_other_fail(self) -> None:
        self.write("pkg/__init__.py", "")
        self.write("pkg/a.py", "from . import b\n")
        self.write("pkg/b.py", "from .c import x\n")
        self.write("pkg/c.py", "import pkg.a\nx = 1\n")
        self.assert_fails("3 個檔互相引用繞成一圈：pkg/a.py、pkg/b.py、pkg/c.py")

    def test_importing_inside_a_function_or_for_types_is_fine(self) -> None:
        self.write("a.py", "import b\n")
        lazy = "def f():\n    import a\n    return a\n"
        typing = "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import a\n"
        self.write("b.py", typing + lazy)
        self.assert_passes()

    def test_a_standard_module_with_a_similar_name_is_not_a_cycle(self) -> None:
        self.write("one/queue.py", "import json\n")
        self.write("two/json.py", "import queue\n")
        self.assert_passes()

    def test_a_package_file_named_like_a_standard_module_is_fine(self) -> None:
        self.write("app/__init__.py", "")
        self.write("app/logging.py", "from app.helpers import h\n")
        self.write("app/helpers.py", "import logging\nh = logging\n")
        self.assert_passes()

    def test_importing_a_style_sheet_is_fine(self) -> None:
        self.write("web/a.js", "import './style.css';\n")
        self.write("web/style.css", "a {}\n")
        self.assert_passes()

    def test_importing_only_types_is_fine(self) -> None:
        self.write("web/a.ts", "import { type B, type C } from './b';\n")
        self.write("web/b.ts", "import { a } from './a';\n")
        self.assert_passes()
        self.write("web/a.ts", "import { type B, c } from './b';\n")
        self.assert_fails("繞成一圈")

    def test_javascript_files_importing_each_other_fail(self) -> None:
        self.write("web/a.js", "import { b } from './b.js';\n")
        self.write("web/b.js", "import { a } from '../web/a';\n")
        self.assert_fails("2 個檔互相引用繞成一圈：web/a.js、web/b.js")


class SwallowTest(StructureCase):
    def test_hiding_every_error_fails(self) -> None:
        self.write("a.py", "try:\n    x = 1\nexcept Exception:\n    pass\n")
        self.write("b.js", "try { f(); } catch (e) {}\n")
        self.assert_fails("a.py：第 3 行接住錯誤", "b.js：第 1 行接住錯誤")

    def test_hiding_a_failed_promise_fails(self) -> None:
        for text in ("f().catch(() => {});", "f().catch(e => {});", "f().catch(function (e) {});"):
            self.write("b.js", text)
            self.assert_fails("b.js：第 1 行接住錯誤")

    def test_words_in_strings_and_comments_are_not_code(self) -> None:
        self.write(
            "b.js", "// 不要寫 catch {}\nf('catch (e) {}');\ntry { f() } catch { /* 可略過 */ }\n"
        )
        self.assert_passes()

    def test_a_named_error_or_a_written_reason_is_fine(self) -> None:
        self.write("a.py", "try:\n    x = 1\nexcept OSError:\n    pass\n")
        reason = "except Exception:\n    pass  # 關程式時的收尾，失敗也沒關係\n"
        self.write("b.py", "try:\n    x = 1\n" + reason)
        self.assert_passes()


class DebtTest(StructureCase):
    def test_old_problems_pass_until_they_grow(self) -> None:
        self.write("old.py", "x = 1\n" * 25)
        self.assertEqual(self.run_cli("--init")[0], 0)
        self.assert_passes()
        self.write("old.py", "x = 1\n" * 26)
        self.assert_fails("26 行", "舊帳是 25，只能變少")

    def test_new_problems_cannot_be_added_with_init(self) -> None:
        self.write("old.py", "x = 1\n" * 25)
        self.run_cli("--init")
        self.write("new.py", "x = 1\n" * 25)
        self.assertEqual(self.run_cli("--init")[0], 1)
        self.assert_fails("new.py")

    def test_a_clean_project_cannot_start_a_debt_later(self) -> None:
        self.run_cli("--init")
        self.write("new.py", "x = 1\n" * 25)
        self.assertEqual(self.run_cli("--init")[0], 1)
        self.assert_fails("new.py")

    def test_editing_the_settings_by_hand_is_caught(self) -> None:
        self.settings(known={})
        for words in (["config", "user.name", "t"], ["config", "user.email", "t@example.com"]):
            subprocess.run(["git", *words], cwd=self.root, check=True)
        subprocess.run(["git", "add", "-A"], cwd=self.root, check=True)
        subprocess.run(["git", "commit", "-qm", "一"], cwd=self.root, check=True)
        self.write("new.py", "x = 1\n" * 25)
        self.settings(known={"new.py": {"file_lines": 25}}, max_test_lines=99)
        self.assert_fails("舊帳變多：new.py 的 file_lines 從 0 變成 25", "從 30 放寬到 99")
        (self.root / config.CONFIG).unlink()
        self.assertEqual(self.run_cli("--init")[0], 1)

    def test_shrink_only_goes_down(self) -> None:
        before = {"a.py": {"file_lines": 30}, "b.py": {"file_lines": 30}, "c.py": {"cycle": 2}}
        now = [Finding("a.py", "file_lines", 25, ""), Finding("b.py", "file_lines", 99, "")]
        now.append(Finding("new.py", "file_lines", 99, ""))
        after = {"a.py": {"file_lines": 25}, "b.py": {"file_lines": 30}}
        self.assertEqual(debt.shrink(now, before), after)

    def test_shrink_rewrites_the_settings_and_keeps_the_limits(self) -> None:
        self.write("old.py", "x = 1\n" * 25)
        self.run_cli("--init")
        self.write("old.py", "x = 1\n")
        self.assertIn("--shrink 更新", self.run_cli()[1])
        self.assertEqual(self.run_cli("--shrink")[0], 0)
        saved = config.load(self.root)
        self.assertEqual((saved.known, saved.max_file_lines), ({}, 20))


class BrokenTest(StructureCase):
    """檢查自己壞掉的時候，不能當作沒問題。"""

    def test_one_broken_check_fails_but_the_others_still_report(self) -> None:
        self.write("bad.py", "def (\n")
        self.write("long.py", "x = 1\n" * 25)
        self.assert_fails("「函式長度」沒有跑成，不能算通過", "bad.py", "long.py：25 行")

    def test_debts_are_not_recorded_or_changed_by_a_broken_check(self) -> None:
        self.write("old.py", "x = 1\n" * 25)
        self.settings(known={"old.py": {"file_lines": 25}})
        with mock.patch.dict(cli.CHECKS, {"檔案長度": mock.Mock(side_effect=ValueError("壞"))}):
            self.assertEqual(self.run_cli("--shrink")[0], 1)
            self.assertEqual(self.run_cli("--init")[0], 1)
        self.assertEqual(config.load(self.root).known, {"old.py": {"file_lines": 25}})

    def test_unreadable_settings_fail(self) -> None:
        bad = ("{", '{"沒有這個設定": 1}', '{"max_file_lines": "400"}', '{"known": []}')
        for text in bad:
            self.write(config.CONFIG, text)
            self.assert_fails("不能算通過")

    def test_settings_saved_by_powershell_can_be_read(self) -> None:
        self.write(config.CONFIG, "\ufeff" + json.dumps(self.limits))
        self.assert_passes()


class ThisProjectTest(unittest.TestCase):
    @unittest.skipUnless((ROOT / "scripts/structure").is_dir(), "這裡沒有自己的檢查程式")
    @unittest.skipUnless((ROOT / ".git").exists(), "要在 Git 專案裡才列得出檔案")
    def test_this_project_passes(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main([], ROOT)
        self.assertEqual(code, 0, out.getvalue())

    @unittest.skipUnless(
        TEMPLATE.is_dir() and (ROOT / "scripts/structure").is_dir(), "不是設定專案"
    )
    def test_this_project_uses_the_same_version_as_the_template(self) -> None:
        folder = TEMPLATE / "structure"
        for name in ["check_structure.py", *(f"structure/{p.name}" for p in folder.glob("*.py"))]:
            want = (TEMPLATE / name).read_text(encoding="utf-8")
            have = (ROOT / "scripts" / name).read_text(encoding="utf-8")
            self.assertEqual(have, want, name)


if __name__ == "__main__":
    unittest.main()
