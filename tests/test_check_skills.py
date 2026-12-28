"""技能檢查：好的要過，故意弄壞的要抓到。"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness_case import load_module  # noqa: E402 - 要先加路徑

check_skills = load_module("check_skills", "scripts", "check_skills.py")
sync_skills = load_module("sync_skills", "scripts", "sync_skills.py")


class TestCheckSkills(unittest.TestCase):
    def test_valid_skill_passes_and_deliberate_errors_are_caught(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            s_dir = root / ".agents" / "skills"

            # Valid skill
            ok = s_dir / "demo-skill"
            (ok / "references").mkdir(parents=True)
            (ok / "references" / "guide.md").write_text("# guide\n", encoding="utf-8")
            (ok / "SKILL.md").write_text(
                "---\nname: demo-skill\ndescription: Demo valid skill.\n---\n\nSee `references/guide.md`.\n",
                encoding="utf-8",
            )
            self.assertEqual(check_skills.check_skills_dir(s_dir), [])

            # Deliberate error 1: missing frontmatter
            bad1 = s_dir / "no-fm"
            bad1.mkdir()
            (bad1 / "SKILL.md").write_text("# No frontmatter here\n", encoding="utf-8")
            defects = check_skills.check_skills_dir(s_dir)
            self.assertTrue(any("no-fm" in d and "frontmatter" in d for d in defects), defects)

            # Deliberate error 2: name mismatch + missing reference + >500 lines
            bad2 = s_dir / "mismatch-skill"
            bad2.mkdir()
            long_body = "\n".join(f"line {i}" for i in range(510))
            (bad2 / "SKILL.md").write_text(
                "---\nname: wrong-name\ndescription: Has errors.\n---\n\n"
                "Broken ref `references/missing.md`.\n" + long_body,
                encoding="utf-8",
            )
            defects = check_skills.check_skills_dir(s_dir)
            self.assertTrue(any("wrong-name" in d and "不一致" in d for d in defects), defects)
            self.assertTrue(any("references/missing.md" in d for d in defects), defects)
            self.assertTrue(any("超過 Progressive Disclosure 上限" in d for d in defects), defects)

    def test_sibling_skill_references_must_exist(self) -> None:
        """H2：`../<技能>/scripts|references/...` 跨技能引用要指向真的檔（start-work／end-work 共用 check_scope.py）。"""
        with tempfile.TemporaryDirectory() as tmp:
            s_dir = Path(tmp) / ".agents" / "skills"
            shared = s_dir / "shared-skill"
            (shared / "scripts").mkdir(parents=True)
            (shared / "scripts" / "tool.py").write_text("print('ok')\n", encoding="utf-8")
            (shared / "SKILL.md").write_text(
                "---\nname: shared-skill\ndescription: Shared.\n---\n\nRun `scripts/tool.py`.\n",
                encoding="utf-8",
            )
            user = s_dir / "user-skill"
            user.mkdir()
            (user / "SKILL.md").write_text(
                "---\nname: user-skill\ndescription: Uses a sibling.\n---\n\n"
                "Run `../shared-skill/scripts/tool.py`; template `../shared-skill/references/<name>.md`.\n",
                encoding="utf-8",
            )
            self.assertEqual(
                check_skills.check_skills_dir(s_dir), []
            )  # 陽性對照：存在就通過、<佔位> 略過

            (user / "SKILL.md").write_text(
                "---\nname: user-skill\ndescription: Uses a sibling.\n---\n\n"
                "Run `../shared-skill/scripts/renamed.py` and `../ghost-skill/references/x.md`.\n",
                encoding="utf-8",
            )
            defects = check_skills.check_skills_dir(s_dir)
            self.assertTrue(
                any(
                    "引用了不存在的同層技能附檔：../shared-skill/scripts/renamed.py" in d
                    for d in defects
                ),
                defects,
            )
            self.assertTrue(
                any(
                    "引用了不存在的同層技能附檔：../ghost-skill/references/x.md" in d
                    for d in defects
                ),
                defects,
            )

    def test_sync_parity_and_preserved_dirs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "src_skills"
            dst = root / "dst_skills"
            (src / "alpha").mkdir(parents=True)
            (src / "alpha" / "SKILL.md").write_text(
                "---\nname: alpha\ndescription: alpha\n---\nhello\n", encoding="utf-8"
            )
            # Preserved dirs in destination (e.g. ~/.claude/skills/synced)
            (dst / "synced").mkdir(parents=True)
            (dst / "synced" / "keep.txt").write_text("do not delete", encoding="utf-8")

            # Before sync: drift MUST be caught
            defects = check_skills.check_sync_parity(src, [dst])
            self.assertTrue(any("缺少" in d for d in defects), defects)

            # Dry-run must NOT modify dst
            sync_skills.sync_to_target(src, dst, apply=False)
            self.assertFalse((dst / "alpha").exists())

            # Apply sync -> parity passes AND preserved synced/ stays intact
            sync_skills.sync_to_target(src, dst, apply=True)
            self.assertEqual(check_skills.check_sync_parity(src, [dst]), [])
            self.assertTrue((dst / "synced" / "keep.txt").is_file())

            # Deliberately tamper dst -> drift MUST be caught
            (dst / "alpha" / "SKILL.md").write_text("tampered", encoding="utf-8")
            defects = check_skills.check_sync_parity(src, [dst])
            self.assertTrue(any("內容與來源不一致" in d for d in defects), defects)

    def test_skills_of_the_user_are_kept_unless_pruned(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp) / "src", Path(tmp) / "dst"
            for folder in (src / "alpha", dst / "alpha", dst / "my-own"):
                folder.mkdir(parents=True)
                (folder / "SKILL.md").write_text(folder.name, encoding="utf-8")
            (dst / "alpha" / "old.md").write_text("過時", encoding="utf-8")

            self.assertEqual(sync_skills.unknown_skills(src, dst), ["my-own"])
            stats = sync_skills.sync_to_target(src, dst, apply=True)
            self.assertEqual((stats["kept"], stats["removed"]), (1, 1))
            self.assertEqual((dst / "my-own/SKILL.md").read_text(encoding="utf-8"), "my-own")
            self.assertFalse((dst / "alpha/old.md").exists())

            sync_skills.sync_to_target(src, dst, apply=False, prune=True)
            self.assertTrue((dst / "my-own").is_dir())
            sync_skills.sync_to_target(src, dst, apply=True, prune=True)
            self.assertFalse((dst / "my-own").exists())

    def test_global_rules_readme_and_security_catches(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Global rules drift & >200 lines
            r1 = root / "GEMINI.md"
            r2 = root / "CLAUDE.md"
            r1.write_text("# Rules\n" + ("- item\n" * 205), encoding="utf-8")
            r2.write_text("# Different\n", encoding="utf-8")
            defects = check_skills.check_global_rules([r1, r2])
            self.assertTrue(any("超過官方建議上限 200 行" in d for d in defects), defects)
            self.assertTrue(any("內容飄移不一致" in d for d in defects), defects)

            # README mismatch (missing skill & ghost skill)
            (root / ".agents" / "skills" / "real-skill").mkdir(parents=True)
            (root / "README.md").write_text(
                "| 編號 | 技能 | 用途 |\n|---|---|---|\n| 1 | `ghost-skill` | fake |\n",
                encoding="utf-8",
            )
            r_defects = check_skills.check_readme_skills(root)
            self.assertTrue(any("real-skill" in d and "遺漏" in d for d in r_defects), r_defects)
            self.assertTrue(any("ghost-skill" in d and "不存在" in d for d in r_defects), r_defects)

            # Security check: synthetic fake key + .env file MUST be caught
            fake_key = "AIza" + ("0123456789abcdefABCDEF" * 2)
            (root / "leak.md").write_text(f"token={fake_key}\n", encoding="utf-8")
            (root / ".env").write_text("SECRET=1\n", encoding="utf-8")
            s_defects = check_skills.check_security(root)
            self.assertTrue(any("Google API Key" in d for d in s_defects), s_defects)
            self.assertTrue(any(".env" in d for d in s_defects), s_defects)

    def test_encoding_check_catches_locale_dependent_io(self):
        """H6c：故意植入 Windows 中文語系會出錯的寫法必須被抓到，正確寫法不可誤報。"""
        bad = (
            "import subprocess\n"
            "subprocess.run(['git'], capture_output=True, text=True)\n"
            "open('a.txt')\n"
            "open('a.txt', 'w')\n"
            "Path('a').read_text()\n"
            "Path('a').write_text('x')\n"
        )
        good = (
            "import subprocess\n"
            "subprocess.run(['git'], capture_output=True, text=True, encoding='utf-8', errors='replace')\n"
            "subprocess.run(['git'], capture_output=True)\n"
            "open('a.bin', 'rb')\n"
            "open('a.txt', encoding='utf-8')\n"
            "Path('a').read_text(encoding='utf-8-sig')\n"
            "Path('a').write_text('x', encoding='utf-8')\n"
        )
        self.assertEqual(len(check_skills.find_encoding_risks(bad)), 5)
        self.assertEqual(check_skills.find_encoding_risks(good), [])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scripts").mkdir()
            (root / "scripts" / "leaky.py").write_text(bad, encoding="utf-8")
            defects = check_skills.check_encoding(root)
            self.assertTrue(
                any("leaky.py:2" in d and "subprocess.run" in d for d in defects), defects
            )


if __name__ == "__main__":
    unittest.main()
