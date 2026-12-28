"""守門程式認不認得繞道的 git 寫法，以及哪些指令可以自動放行。只判斷文字，不執行。"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness_case import load_module  # noqa: E402 - 要先加路徑

guard = load_module(
    "guard_git_case", "templates", "project-starter", ".agents", "hooks", "pre_tool_guard.py"
)

FORCED = (
    "git push --force",
    "git push --force-with-lease origin main",
    "git push -uf origin main",
    "git push origin +main",
    'git push origin "+main"',
    "git -C . push --force",
    'git -C "C:/my repo" push --force',
    "git -c push.default=current push -f",
    "git --no-pager push origin main --force",
    "git --git-dir=x/.git --work-tree x push -f",
    "git.exe push --force",
    "echo ok && git -C . push -f",
)
PLAIN = (
    "git push origin main",
    "git -C . push origin main",
    "git --no-pager push",
    "git push origin feature-f",
    "git push --follow-tags",
    "git push origin main && rm -f x",
)


class GuardGitTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def decide(self, command: str) -> str:
        event = {"toolCall": {"name": "run_command", "args": {"CommandLine": command}}}
        return guard.evaluate_pre_tool(event, self.root)["decision"]

    def claude(self, command: str) -> str:
        event = {"tool_name": "Bash", "tool_input": {"command": command}}
        return guard.evaluate_claude_pre_tool(event, self.root)["decision"]

    def test_every_form_of_forced_push_is_denied(self) -> None:
        for command in FORCED:
            self.assertEqual(self.decide(command), "deny", command)
            self.assertEqual(self.claude(command), "deny", command)

    def test_plain_push_only_asks(self) -> None:
        for command in PLAIN:
            self.assertEqual(self.decide(command), "force_ask", command)
            self.assertEqual(self.claude(command), "ask", command)  # 交給 Claude 自己的權限規則

    def test_hard_reset_behind_options_needs_a_person(self) -> None:
        for command in ("git reset --hard", "git --no-pager reset -q --hard HEAD~1"):
            self.assertEqual(self.decide(command), "force_ask", command)
        self.assertEqual(self.decide("git reset --soft HEAD~1"), "ask")

    def test_commit_message_is_not_a_command(self) -> None:
        for command in ("git commit -m 'git -C . push --force'", "git -C . log --grep push"):
            self.assertEqual(self.decide(command), "ask", command)

    def test_only_real_check_scripts_run_without_asking(self) -> None:
        for command in ("python scripts/check_skills.py --all", "python3 scripts/check_kb.py"):
            self.assertEqual(self.decide(command), "allow", command)
        for command in (
            "python scripts/check_/../evil.py",
            "python scripts/check_x/evil.py",
            "python scripts/check_privacy.py ../other",
        ):
            self.assertEqual(self.decide(command), "ask", command)

    def test_home_folder_is_outside_the_project(self) -> None:
        for name, key in (("read_file", "Path"), ("write_file", "Path")):
            event = {"toolCall": {"name": name, "args": {key: "~/notes.txt"}}}
            self.assertEqual(guard.evaluate_pre_tool(event, self.root)["decision"], "ask", name)

    def test_long_input_does_not_hang(self) -> None:
        self.assertEqual(self.decide("git " + "--a b " * 4000 + "x"), "ask")


if __name__ == "__main__":
    unittest.main()
