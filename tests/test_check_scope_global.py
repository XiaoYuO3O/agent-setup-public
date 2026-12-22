#!/usr/bin/env python3
"""全域技能 11-workspace/scripts/check_scope.py 的故意放錯測試（H7 閉環）。

每個不合格案例都斷言 [不合格]／[環境錯誤] 行含「必須由哪條規則抓到」的訊息，只斷言回 1／2 不算；
每組都附陽性對照（合格案例回 0），證明檢核真的有在比對，不是空跑通過。
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / ".agents" / "skills" / "11-workspace" / "scripts" / "check_scope.py"
PROTOCOL = REPO_ROOT / ".agents" / "skills" / "11-workspace" / "references" / "agent-tasks-protocol.md"
TID = "CC-2099-01-01-01"
TASK = f"docs/agent-tasks/{TID}-test.md"

os.environ.setdefault("PYTHONIOENCODING", "utf-8")


def git(repo: Path, *args: str) -> str:
    r = subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com",
         "-c", "core.autocrlf=false", *args],
        capture_output=True, encoding="utf-8", errors="replace", check=True,
    )
    return r.stdout


def put(repo: Path, rel: str, text: str = "x\n") -> None:
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")


def task_text(task_id: str, status: str, scope: list[str]) -> str:
    body = "\n".join(f"  - {s}" for s in scope)
    return f"---\ntask_id: {task_id}\nassignee: AntiGravity\nstatus: {status}\nwrite_scope:\n{body}\n---\n\n# {task_id}\n"


class CheckScopeGlobalTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name) / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        put(self.repo, TASK, task_text(TID, "claimed", ["research/", TASK, "handoff.md"]))
        put(self.repo, "docs/agent-tasks/README.md", PROTOCOL.read_text(encoding="utf-8"))
        for rel in ("handoff.md", "src/app.py", "research/old.md"):
            put(self.repo, rel)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "init")
        self.base = git(self.repo, "rev-parse", "HEAD").strip()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run_cs(self, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.repo, capture_output=True,
                              encoding="utf-8", errors="replace", timeout=120, env=env)

    def commit(self, msg: str, *rels: str) -> str:
        for rel in rels:
            put(self.repo, rel)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", msg)
        return git(self.repo, "rev-parse", "HEAD").strip()

    def assert_pass(self, r: subprocess.CompletedProcess[str]) -> None:
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("[不合格]", r.stdout)
        self.assertNotIn("[環境錯誤]", r.stdout)

    def assert_caught(self, r: subprocess.CompletedProcess[str], expect: str) -> None:
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        lines = [ln for ln in r.stdout.splitlines() if ln.startswith("[不合格]")]
        self.assertTrue(any(expect in ln for ln in lines), f"[不合格] 行應含「{expect}」\n{r.stdout}")

    def assert_env(self, r: subprocess.CompletedProcess[str], expect: str) -> None:
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn(expect, r.stdout + r.stderr)

    # ---------------------------------------------------------------- 受派者收工自檢
    def test_in_scope_passes_and_out_of_scope_is_caught(self) -> None:
        put(self.repo, "research/new.md")
        self.assert_pass(self.run_cs(TASK))
        put(self.repo, "src/sneaky.py")
        self.assert_caught(self.run_cs(TASK), f"src/sneaky.py 不在 {TID} 的 write_scope")

    def test_staged_ignores_other_agents_unstaged_files(self) -> None:
        put(self.repo, "research/new.md")
        put(self.repo, "src/other_agent.py")
        git(self.repo, "add", "research/new.md")
        self.assert_pass(self.run_cs(TASK, "--staged"))
        git(self.repo, "add", "src/other_agent.py")
        self.assert_caught(self.run_cs(TASK, "--staged"), "src/other_agent.py 不在")

    # ---------------------------------------------------------------- 開工 --list／交集
    def test_list_and_overlap(self) -> None:
        put(self.repo, "docs/agent-tasks/AG-2099-01-01-02-b.md",
            task_text("AG-2099-01-01-02", "claimed", ["src/", "handoff.md"]))
        r = self.run_cs("--list")
        self.assert_pass(r)                                     # handoff.md 是共用索引：只提示
        self.assertIn("[任務單] claimed｜AG-2099-01-01-02", r.stdout)
        self.assertIn("共用索引 handoff.md", r.stdout)
        put(self.repo, "docs/agent-tasks/AG-2099-01-01-03-c.md",
            task_text("AG-2099-01-01-03", "claimed", ["research/m2/"]))
        self.assert_caught(self.run_cs("--list"), f"AG-2099-01-01-03 與 {TID} 的 write_scope 交集：research/m2/ ∩ research/")

    def test_missing_write_scope_is_env_error_not_pass(self) -> None:
        put(self.repo, "docs/agent-tasks/AG-2099-01-01-04-d.md", "---\ntask_id: AG-2099-01-01-04\nstatus: open\n---\n")
        self.assert_env(self.run_cs("--static"), "AG-2099-01-01-04 缺 write_scope")

    def test_no_tasks_dir_is_env_error(self) -> None:
        empty = Path(self._tmp.name) / "empty"
        empty.mkdir()
        git(empty, "init", "-q")
        r = subprocess.run([sys.executable, str(SCRIPT), "--list"], cwd=empty, capture_output=True,
                           encoding="utf-8", errors="replace", timeout=120)
        self.assert_env(r, "找不到任務單資料夾")

    # ---------------------------------------------------------------- 派單者驗收 --accept
    def test_accept_counts_only_task_commits(self) -> None:
        last = self.commit(f"docs: 查證（{TID}）", "research/report.md")
        self.commit("feat: 別的 Agent 改程式", "src/other.py")
        put(self.repo, "src/dirty.py")
        self.assert_pass(self.run_cs(TASK, "--base", self.base, "--accept"))
        self.commit(f"docs: 派單者驗收 {TID} 並改規格", "specs/x.md")
        self.assert_caught(self.run_cs(TASK, "--base", self.base, "--accept"), "specs/x.md 不在")
        self.assert_pass(self.run_cs(TASK, "--base", self.base, "--accept", "--head", last))

    def test_accept_without_task_commits_is_env_error(self) -> None:
        self.commit("沒寫 task_id", "research/report.md")
        self.assert_env(self.run_cs(TASK, "--base", self.base, "--accept"), f"沒有提交訊息含 {TID} 的提交，無從驗收")

    # ---------------------------------------------------------------- 沒裝 PyYAML
    def test_runs_without_pyyaml(self) -> None:
        block = Path(self._tmp.name) / "noyaml"
        block.mkdir()
        (block / "yaml.py").write_text("raise ImportError('模擬沒裝 PyYAML')\n", encoding="utf-8")
        env = {**os.environ, "PYTHONPATH": str(block)}
        self.assert_pass(self.run_cs("--static", env=env))      # 陽性對照：協定範本與正常任務單讀得懂
        put(self.repo, "src/sneaky.py")
        self.assert_caught(self.run_cs(TASK, env=env), "src/sneaky.py 不在")
        put(self.repo, "docs/agent-tasks/AG-2099-01-01-05-e.md",
            "---\ntask_id: AG-2099-01-01-05\nstatus: open\nwrite_scope: |\n  a/\n---\n")
        self.assert_env(self.run_cs("--static", env=env), "未裝 PyYAML，精簡解析器")

    def test_protocol_template_parses(self) -> None:
        """協定裡的任務單範本本身要能通過檢核（範本壞了，照抄的人全都會回 2）。"""
        text = PROTOCOL.read_text(encoding="utf-8")
        start = text.index("```markdown\n---\n") + len("```markdown\n")
        end = text.index("```", start)
        put(self.repo, "docs/agent-tasks/AG-2099-01-01-06-template.md", text[start:end])
        r = self.run_cs("--static")
        self.assert_pass(r)
        self.assertIn("任務單 2 張", r.stdout)


if __name__ == "__main__":
    unittest.main()
