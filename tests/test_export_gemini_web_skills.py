"""Unit tests for scripts/export_gemini_web_skills.py."""

from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import export_gemini_web_skills as exporter  # noqa: E402


class ExportGeminiWebSkillsTests(unittest.TestCase):
    def test_dry_run_does_not_write_and_apply_exports_10_clean_cloud_skills(self) -> None:
        source_skills = REPO_ROOT / ".agents" / "skills"
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "gemini-web-skills"

            # Dry-run must not create out_dir
            dry_stats = exporter.export_cloud_skills(source_skills, out_dir, apply=False)
            self.assertEqual(dry_stats["skills"], 10)
            self.assertFalse(out_dir.exists())

            # Pre-seed stale folder and junk file that --apply must prune
            stale_dir = out_dir / "old-removed-skill"
            stale_dir.mkdir(parents=True)
            (stale_dir / "SKILL.md").write_text("old", encoding="utf-8")
            (out_dir / "stale.zip").write_text("junk", encoding="utf-8")

            stale_inside = out_dir / "slides" / "scripts"
            stale_inside.mkdir(parents=True)
            (stale_inside / "legacy.py").write_text("print(1)\n", encoding="utf-8")
            (out_dir / "slides" / ".DS_Store").write_text("junk", encoding="utf-8")

            apply_stats = exporter.export_cloud_skills(source_skills, out_dir, apply=True)
            self.assertEqual(apply_stats["skills"], 10)
            self.assertFalse(stale_dir.exists())
            self.assertFalse((out_dir / "stale.zip").exists())
            self.assertFalse(stale_inside.exists())
            self.assertFalse((out_dir / "slides" / ".DS_Store").exists())
            self.assertTrue((out_dir / "README.md").is_file())

            exported_dirs = sorted(p.name for p in out_dir.iterdir() if p.is_dir())
            expected_names = sorted(spec.cloud_name for spec in exporter.SELECTED_CLOUD_SKILLS)
            self.assertEqual(exported_dirs, expected_names)

            for cloud_name in exported_dirs:
                skill_dir = out_dir / cloud_name
                self.assertRegex(cloud_name, r"^[a-z][a-z0-9-]*$")
                skill_md = skill_dir / "SKILL.md"
                self.assertTrue(skill_md.is_file())
                text = skill_md.read_text(encoding="utf-8")
                self.assertIn(f"\nname: {cloud_name}\n", text)
                self.assertIn("[Gemini 網頁／App 雲端適配]", text)

                desc_match = re.search(r"^description:\s*(.+)$", text, re.MULTILINE)
                self.assertIsNotNone(desc_match)
                parsed_desc = json.loads(desc_match.group(1))
                self.assertGreater(len(parsed_desc), 0)
                self.assertLessEqual(len(parsed_desc), 500)
                self.assertLessEqual(
                    len(parsed_desc.encode("utf-8")),
                    exporter.MAX_GEMINI_DESC_UTF8_BYTES,
                )

                for fpath in skill_dir.rglob("*"):
                    if fpath.is_dir():
                        continue
                    rel = fpath.relative_to(skill_dir)
                    self.assertNotIn("scripts", rel.parts)
                    self.assertFalse(any(part.startswith(".") for part in rel.parts))
                    self.assertIn(fpath.suffix.lower(), exporter.ALLOWED_TEXT_EXTS)

    def test_overlong_description_rejected(self) -> None:
        raw = "---\nname: demo\ndescription: short\n---\n\n# Body\n"
        with self.assertRaises(ValueError):
            exporter._rewrite_skill_md(raw, "demo", "x" * 1025)

    def test_secret_pattern_blocks_export(self) -> None:
        fake_key = "AI" + "zaSyDemoSecretKeyForUnitTest123456789012"
        with self.assertRaises(ValueError):
            exporter._scan_for_secrets(f"key={fake_key}", "test-skill/SKILL.md")


if __name__ == "__main__":
    unittest.main()
