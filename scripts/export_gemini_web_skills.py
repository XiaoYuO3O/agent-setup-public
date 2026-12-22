#!/usr/bin/env python3
"""Export & sanitize cloud-compatible skills for Gemini Web / Mobile App upload.

Reads the single source of truth `<repo>/.agents/skills/` (30 skills), selects the
10 skills suitable for Gemini Web / Mobile App (without local shell/Git/MCP access),
renames them to lowercase hyphenated identifiers, strips local-only `scripts/` and
hidden/binary files, injects a brief Gemini cloud adaptation note, verifies zero
secret leaks, and writes clean upload-ready folders into Google Drive
`Ai agent/gemini-web-skills/` (or a custom `--output` directory).

Defaults to `--dry-run` (read-only preview). Pass `--apply` to write changes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

ALLOWED_TEXT_EXTS: frozenset[str] = frozenset(
    {".md", ".txt", ".json", ".yaml", ".yml", ".csv", ".markdown"}
)
EXCLUDED_ROOT_DIRS: frozenset[str] = frozenset(
    {"scripts", "agents", "__pycache__", ".git", ".pytest_cache"}
)
CLOUD_NAME_RE = re.compile(r"^[a-z][a-z0-9-]*$")
MAX_GEMINI_DESC_CHARS = 1024
MAX_GEMINI_DESC_UTF8_BYTES = 1024

# Dynamic regex patterns so check_skills.py --check-security never false-triggers.
SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Google API Key", re.compile("AI" + r"za[0-9A-Za-z_-]{30,}")),
    ("OpenAI/Stripe Secret Key", re.compile(r"\b" + "sk-" + r"[A-Za-z0-9_-]{20,}")),
    ("GitHub Personal Access Token", re.compile(r"\b" + "ghp_" + r"[A-Za-z0-9]{20,}")),
    ("Private Key Block", re.compile("-----BEGIN " + r"(?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
)

CLOUD_ADAPTATION_NOTE = (
    "> **[Gemini 網頁／App 雲端適配]**：本技能已移除本機 `scripts/` 與本機工具依賴，可直接用於 "
    "Gemini 網頁版／手機 App；遇本機腳本或改檔步驟請改輸出可複製的文字／Markdown 檢核或 `inbox/` 提案單，"
    "遇圖解需求請直接使用 Gemini 內建生圖能力（不向使用者輸出原始 Mermaid）。"
    "若須搭配 Google 雲端硬碟參考，請勿與 Deep Research 或 Canvas 同時開啟。\n"
)


@dataclass(frozen=True)
class CloudSkillSpec:
    source_folder: str
    cloud_name: str
    tier: str
    purpose: str
    cloud_description: str


SELECTED_CLOUD_SKILLS: tuple[CloudSkillSpec, ...] = (
    CloudSkillSpec(
        "rdq",
        "rdq",
        "核心必裝",
        "需求探索四象限問答與是非可判定驗收表設計",
        "執行需求探索四象限（RDQ）結構化訪談，收斂目標、約束與是非可判定之凍結驗收條件（rubric.md）。使用時機：開始新專案、規劃大功能、釐清需求或撰寫驗收標準（說「RDQ」「需求探索」「寫驗收條件」）。不適用於純問答或小修。",
    ),
    CloudSkillSpec(
        "visual-explain",
        "visual-explain",
        "核心必裝",
        "輕量七段式／重工架構圖文白話解說",
        "以輕量七段式或重工四張架構圖白話解釋系統、工作流、工具與程式碼架構，並直接使用內建生圖呈現圖解（不輸出原始 Mermaid）。使用時機：說「請解釋」「圖文解釋」「畫圖給我看」「系統架構圖」「狀態機」。不適用於做簡報投影片。",
    ),
    CloudSkillSpec(
        "rubric-grader",
        "rubric-grader",
        "核心必裝",
        "依驗收表先列證據後判 PASS/FAIL 與紅隊挑錯",
        "擔任獨立唯讀驗收審查官，依凍結驗收表先逐條引用原文／行號證據，最後才判 PASS/FAIL 與單步修法，並支援紅隊挑錯。使用時機：說「獨立審查」「跑驗收」「依 rubric 評分」「紅隊挑錯」。審查過程嚴禁放寬門檻。",
    ),
    CloudSkillSpec(
        "14-stock-trading",
        "stock-trading",
        "核心必裝",
        "金融與股市四維度分析、點位設定與支撐壓力圖",
        "進行金融與大盤全維度走勢推理、個股四維度診斷、六大操作模式（長線／波段／短線／當沖／做多／做空）點位與停損停利設定，並規劃 K 線支撐壓力圖。使用時機：股市分析、個股診斷或進出點位規劃。不提供保證獲利投資建議。",
    ),
    CloudSkillSpec(
        "12-draw",
        "draw",
        "核心必裝",
        "視覺風格設計、提示詞結構與分鏡／三視圖規劃",
        "規劃教材插圖、無字簡報底圖、角色三視圖、Sprite Sheet 與策略概念圖之構圖與提示詞，並使用內建生圖產出高品質圖像。使用時機：說「生圖」「畫圖」「教材插圖」「視覺素材」。不適用於技術架構圖（改用 visual-explain）或完整簡報。",
    ),
    CloudSkillSpec(
        "15-slides",
        "slides",
        "核心必裝",
        "簡報結構規劃、雙色排版、講稿與投影片檢核標準",
        "規劃教學、匯報與商業簡報的頁序結構、認知科學雙色重點、無字視覺底圖概念、講者逐字稿與品質檢核標準（優先 Talk Mode 精簡頁＋完整講稿）。使用時機：說「做簡報」「簡報大綱」「進度報告」「演講稿」「PPT 規劃」。",
    ),
    CloudSkillSpec(
        "16-ai-video",
        "ai-video",
        "核心必裝",
        "短劇／解說腳本、4 秒分鏡表、Flow 提示詞與上架文案",
        "規劃 1–3 分鐘 AI 短劇或知識短片腳本、4 秒分鏡表（每鏡 <= 12 中文字）、角色與關鍵影格提示詞、Google Flow 製作規格與 YouTube/Shorts 上架文案。使用時機：說「做影片」「AI 短片」「寫短劇劇本」「排鏡表」「做上架包」。",
    ),
    CloudSkillSpec(
        "paper-research",
        "paper-research",
        "核心必裝",
        "技術演進與論文調研規劃、時間窗與反例檢核模板",
        "執行結構化歷年技術演進、方法比較與論文調研規劃，包含時間窗與反例檢核、已查未採用清單、Obsidian 筆記結構與論文素材日誌格式。使用時機：說「找論文」「論文調研」「文獻探討」「選 Baseline」「整理論文素材」。",
    ),
    CloudSkillSpec(
        "06-second-brain",
        "second-brain",
        "選配純諮詢",
        "教師／個人知識庫三層分類結構整理",
        "協助建立教師與個人知識管理的簡潔三層第二大腦結構（專案駕駛艙、可重用資產庫、歸檔日誌）並整理筆記分類。使用時機：說「建立第二大腦」「整理知識」「知識管理」。",
    ),
    CloudSkillSpec(
        "10-gemini",
        "gemini-api-guide",
        "選配純諮詢",
        "Gemini Interactions API（google-genai >= 3.8.0）遷移顧問",
        "提供 Google Gemini API（google-genai >= 3.8.0 官方 Interactions API）串接規範、最新模型選用與舊版 generate_content 遷移指引，嚴守金鑰安全。使用時機：詢問 Gemini API 寫法、SDK 遷移或環境設定。",
    ),
)

EXCLUDED_SKILLS_REASON: dict[str, str] = {
    "00-env-setup": "需偵測本機系統工具版本與終端機環境",
    "00-install-all": "需執行本機套件盤點與安裝",
    "01-notebooklm": "需本機 nlm CLI / notebooklm-mcp 認證",
    "02-essentials": "需安裝本機新手工具與檢查路徑",
    "03-github": "需本機 gh CLI 與 Git 倉庫操作",
    "04-github-obsidian": "需連動本機 Git 倉庫與本機 Vault 同步",
    "05-obsidian": "需直接讀寫本機／Google Drive Vault 檔案",
    "07-supabase": "需連接本機 Supabase CLI／MCP",
    "08-firebase": "需本機 Firebase CLI 與寫入規則子代理",
    "09-ollama": "需本機 Ollama daemon 與本地模型",
    "11-workspace": "需搭配本機一桌三櫃檔案與腳本生命週期",
    "13-chezmoi": "需執行本機 chezmoi dotfiles 同步",
    "17-media-transcribe": "需本機 faster-whisper GPU/CPU 與 ffmpeg 轉錄",
    "18-gemini-router": "需本機 Python 寫入帳本與 API 金鑰呼叫",
    "bootstrap-pc": "需新電腦本機環境總體檢與安裝",
    "end-work": "需本機 Git commit/push 與跑驗證腳本收工",
    "gemini-collab-hub": "改由各專案 `gch pack --mode snapshot` 動態產出 `<專案>-advisor` 專屬包",
    "init-project": "需於本機硬碟建立 Git 倉庫與 Harness 門禁檔",
    "start-work": "需本機跑 workspace_doctor 與 git pull --ff-only",
    "weekly-harness-review": "需掃描本機 5 處技能目錄與 Hook 設定",
}


def detect_google_drive_web_skills_dir(home: Path | None = None) -> Path | None:
    """Auto-detect Google Drive `Ai agent/gemini-web-skills` without hardcoding emails."""
    resolved_home = home or Path.home()
    if sys.platform == "win32":
        for cand in (
            Path("g:/我的雲端硬碟/Ai agent/gemini-web-skills"),
            Path("g:/My Drive/Ai agent/gemini-web-skills"),
        ):
            if cand.parent.exists():
                return cand
        return None

    cloud_root = resolved_home / "Library" / "CloudStorage"
    if cloud_root.is_dir():
        for gd_dir in sorted(cloud_root.glob("GoogleDrive-*")):
            for drive_name in ("My Drive", "我的雲端硬碟"):
                cand = gd_dir / drive_name / "Ai agent" / "gemini-web-skills"
                if cand.parent.exists():
                    return cand
    return None


def _rewrite_skill_md(raw_text: str, cloud_name: str, cloud_description: str) -> str:
    """Rewrite frontmatter `name` & concise `description` within Gemini 1024-char limit."""
    clean_desc = " ".join(cloud_description.split()).strip()
    if not clean_desc:
        raise ValueError(f"雲端技能說明不可為空：{cloud_name}")
    if len(clean_desc) > MAX_GEMINI_DESC_CHARS:
        raise ValueError(
            f"雲端技能 {cloud_name} 說明超過 {MAX_GEMINI_DESC_CHARS} 字元上限（目前 {len(clean_desc)}）"
        )
    utf8_len = len(clean_desc.encode("utf-8"))
    if utf8_len > MAX_GEMINI_DESC_UTF8_BYTES:
        raise ValueError(
            f"雲端技能 {cloud_name} 說明超過 {MAX_GEMINI_DESC_UTF8_BYTES} UTF-8 bytes 上限（目前 {utf8_len}）"
        )

    normalized = raw_text.replace("\r\n", "\n")
    lines = normalized.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError(f"SKILL.md 缺少 YAML frontmatter：{cloud_name}")

    end_idx = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end_idx = i
            break
    if end_idx is None:
        raise ValueError(f"SKILL.md 缺少 YAML frontmatter 結尾 '---'：{cloud_name}")

    fm_lines = [
        f"name: {cloud_name}",
        f"description: {json.dumps(clean_desc, ensure_ascii=False)}",
    ]

    body_lines = lines[end_idx + 1 :]
    while body_lines and not body_lines[0].strip():
        body_lines.pop(0)

    out_lines = ["---", *fm_lines, "---", "", CLOUD_ADAPTATION_NOTE.rstrip(), "", *body_lines]
    return "\n".join(out_lines).rstrip() + "\n"


def _scan_for_secrets(text: str, label: str) -> None:
    for rule_name, pat in SECRET_PATTERNS:
        if pat.search(text):
            raise ValueError(f"安全掃描攔截：在 {label} 偵測到疑似 {rule_name}，已中止匯出。")


def _collect_cloud_files(src_skill_dir: Path, spec: CloudSkillSpec) -> dict[str, str]:
    """Collect sanitized text files for one cloud skill bundle."""
    if not CLOUD_NAME_RE.match(spec.cloud_name):
        raise ValueError(f"不合法的雲端技能名稱：{spec.cloud_name}")

    skill_md_path = src_skill_dir / "SKILL.md"
    if not skill_md_path.is_file():
        raise FileNotFoundError(f"找不到來源 SKILL.md：{skill_md_path}")

    files: dict[str, str] = {}
    rewritten_skill = _rewrite_skill_md(
        skill_md_path.read_text(encoding="utf-8"),
        spec.cloud_name,
        spec.cloud_description,
    )
    _scan_for_secrets(rewritten_skill, f"{spec.cloud_name}/SKILL.md")
    files["SKILL.md"] = rewritten_skill

    for fpath in sorted(src_skill_dir.rglob("*")):
        if not fpath.is_file():
            continue
        rel = fpath.relative_to(src_skill_dir)
        parts = rel.parts
        if any(part.startswith(".") for part in parts):
            continue
        if parts[0] in EXCLUDED_ROOT_DIRS:
            continue
        if rel.as_posix() == "SKILL.md":
            continue
        # Only root plain-text metadata (e.g. NOTICE.md) or references/ files are allowed.
        if len(parts) > 1 and parts[0] != "references":
            continue
        if fpath.suffix.lower() not in ALLOWED_TEXT_EXTS:
            continue
        content = fpath.read_text(encoding="utf-8").replace("\r\n", "\n")
        _scan_for_secrets(content, f"{spec.cloud_name}/{rel.as_posix()}")
        files[rel.as_posix()] = content

    return files


def _build_index_readme(selected: tuple[CloudSkillSpec, ...], all_source_names: list[str]) -> str:
    lines = [
        "# Gemini 網頁版／App 雲端可用技能包",
        "",
        "> 本目錄由 `antigravity-agent-setup/scripts/export_gemini_web_skills.py` 自動清洗打包。",
        "> 已移除本機 `scripts/`、隱藏檔與壓縮檔；在 Gemini 網頁版「技能 → 建立 ▾ → 上傳」選擇任一子資料夾即可匯入。",
        "",
        f"## 可上傳技能清單（共 {len(selected)} 顆）",
        "",
        "| 雲端呼叫名（`/` 或 `@`） | 分級 | 來源技能 | 用途 |",
        "| :--- | :---: | :--- | :--- |",
    ]
    for spec in selected:
        lines.append(
            f"| `{spec.cloud_name}` | {spec.tier} | `{spec.source_folder}` | {spec.purpose} |"
        )

    lines.extend(
        [
            "",
            "## 未納入雲端打包之本機技能",
            "",
            "| 來源技能 | 未納入原因 |",
            "| :--- | :--- |",
        ]
    )
    selected_src = {s.source_folder for s in selected}
    for name in sorted(all_source_names):
        if name in selected_src:
            continue
        reason = EXCLUDED_SKILLS_REASON.get(name, "依賴本機終端機、檔案系統或本機 MCP")
        lines.append(f"| `{name}` | {reason} |")

    lines.append("")
    return "\n".join(lines)


def _content_hash(text: str) -> str:
    return hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()


def export_cloud_skills(
    source_skills_dir: Path,
    output_dir: Path,
    *,
    apply: bool = False,
) -> dict[str, int]:
    """Export all cloud-compatible skills to output_dir and prune stale entries."""
    if not source_skills_dir.is_dir():
        raise FileNotFoundError(f"來源技能目錄不存在：{source_skills_dir}")

    all_source_names = [
        p.name
        for p in sorted(source_skills_dir.iterdir())
        if p.is_dir() and not p.name.startswith(".") and p.name != "__pycache__"
    ]

    desired_tree: dict[str, dict[str, str]] = {}
    for spec in SELECTED_CLOUD_SKILLS:
        src_dir = source_skills_dir / spec.source_folder
        desired_tree[spec.cloud_name] = _collect_cloud_files(src_dir, spec)

    readme_content = _build_index_readme(SELECTED_CLOUD_SKILLS, all_source_names)
    stats = {"skills": len(desired_tree), "added": 0, "updated": 0, "removed": 0, "unchanged": 0}

    if apply:
        output_dir.mkdir(parents=True, exist_ok=True)

    # Prune stale subdirectories or stale root files (keeping only expected skill folders + README.md)
    if output_dir.is_dir():
        for existing in list(output_dir.iterdir()):
            if existing.is_dir():
                if existing.name not in desired_tree:
                    stats["removed"] += 1
                    if apply:
                        shutil.rmtree(existing)
            elif existing.is_file() and existing.name != "README.md":
                stats["removed"] += 1
                if apply:
                    existing.unlink()

    # Sync README.md
    readme_path = output_dir / "README.md"
    if not readme_path.is_file():
        stats["added"] += 1
        if apply:
            readme_path.write_text(readme_content, encoding="utf-8")
    elif _content_hash(readme_path.read_text(encoding="utf-8")) != _content_hash(readme_content):
        stats["updated"] += 1
        if apply:
            readme_path.write_text(readme_content, encoding="utf-8")
    else:
        stats["unchanged"] += 1

    # Sync each cloud skill directory
    for cloud_name, files in sorted(desired_tree.items()):
        dst_dir = output_dir / cloud_name
        if apply:
            dst_dir.mkdir(parents=True, exist_ok=True)

        if dst_dir.is_dir():
            for existing in list(dst_dir.rglob("*")):
                if existing.is_dir():
                    continue
                rel = existing.relative_to(dst_dir).as_posix()
                if rel not in files:
                    stats["removed"] += 1
                    if apply:
                        existing.unlink()
            if apply:
                # Remove empty stale subdirectories (e.g. old scripts/)
                for sub in sorted((p for p in dst_dir.rglob("*") if p.is_dir()), reverse=True):
                    if not any(sub.iterdir()):
                        sub.rmdir()

        for rel, content in sorted(files.items()):
            dst_file = dst_dir / rel
            if not dst_file.is_file():
                stats["added"] += 1
                if apply:
                    dst_file.parent.mkdir(parents=True, exist_ok=True)
                    dst_file.write_text(content, encoding="utf-8")
            else:
                existing_txt = dst_file.read_text(encoding="utf-8")
                if _content_hash(existing_txt) != _content_hash(content):
                    stats["updated"] += 1
                    if apply:
                        dst_file.parent.mkdir(parents=True, exist_ok=True)
                        dst_file.write_text(content, encoding="utf-8")
                else:
                    stats["unchanged"] += 1

    return stats


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        description="Export sanitized cloud-ready skill bundles for Gemini Web / Mobile App."
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=Path(__file__).resolve().parents[1] / ".agents" / "skills",
        help="Source .agents/skills directory",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Target output directory (defaults to Google Drive Ai agent/gemini-web-skills)",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write changes to output directory (default is read-only --dry-run)",
    )
    args = parser.parse_args()

    out_dir = args.output
    if out_dir is None:
        out_dir = detect_google_drive_web_skills_dir()
    if out_dir is None:
        print(
            "[ERROR] 無法自動偵測 Google Drive（Ai agent），請以 --output 指定輸出資料夾。",
            file=sys.stderr,
        )
        return 1

    mode = "APPLY" if args.apply else "DRY-RUN"
    try:
        stats = export_cloud_skills(args.source.resolve(), out_dir, apply=args.apply)
    except Exception as exc:
        print(f"[ERROR] 打包失敗：{exc}", file=sys.stderr)
        return 1

    print(f"=== Gemini Web/App Skill Export ({mode}) ===")
    print(f"來源：{args.source.resolve()}")
    print(f"輸出：{out_dir}")
    print(
        f"共={stats['skills']} 顆｜新增={stats['added']} 更新={stats['updated']} "
        f"移除={stats['removed']} 未變={stats['unchanged']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
