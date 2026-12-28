"""哪些技能能放到 Gemini 網頁版、哪些不行和原因。"""

from __future__ import annotations

import re
from dataclasses import dataclass

CLOUD_NAME_RE = re.compile(r"^[a-z][a-z0-9-]*$")


MAX_GEMINI_DESC_CHARS = 1024


MAX_GEMINI_DESC_UTF8_BYTES = 1024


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
