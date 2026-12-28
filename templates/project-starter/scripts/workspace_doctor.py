#!/usr/bin/env python3
"""Cross-platform workspace health doctor (Python stdlib only; Windows / macOS / WSL).

Checks:
  1. Project root must NOT sit inside a cloud-sync folder (Google Drive / OneDrive /
     Dropbox / iCloud) when tracked by Git.
  2. .git must have zero stale *.lock files and a resolvable HEAD.
  3. Sensitive files (.env, *.pem, *.key, credentials.json) must NOT be Git-tracked.
  4. Read-only remote inspection (git fetch) to report ahead/behind status WITHOUT
     ever running git pull / merge / rebase.

Exit codes:
  0 = All healthy
  1 = Warnings only (safe to proceed after reviewing)
  2 = Blocking issue(s) found (resolve before editing or committing)
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

# 整段資料夾名稱要符合才算；專案叫 dropbox-sync 不是放在 Dropbox 裡
CLOUD_SYNC = re.compile(
    r"/(cloudstorage|googledrive-[^/]*|google drive|我的雲端硬碟|my drive|共用雲端硬碟"
    r"|shared drives|其他電腦|other computers|onedrive( - [^/]*)?"
    r"|dropbox( \([^/]*\))?|icloud ?drive|mobile documents)/",
    re.IGNORECASE,
)

FORBIDDEN_TRACKED_PATTERNS = (
    re.compile(r"(^|/)\.env($|\.(?!example$).*)", re.IGNORECASE),
    re.compile(r"\.(?:pem|key|p12|pfx)$", re.IGNORECASE),
    re.compile(r"(^|/)[^/]*service[-_]?account[^/]*\.json$", re.IGNORECASE),
    re.compile(r"(^|/)[^/]*firebase-adminsdk[^/]*\.json$", re.IGNORECASE),
    re.compile(r"(^|/)credentials\.(json|ya?ml|ini|toml|txt|csv|xml|cfg)$", re.IGNORECASE),
)


def cloud_sync_marker(path: str | Path) -> str | None:
    """回傳路徑裡是雲端硬碟的那一段；不是就回傳 None。"""
    found = CLOUD_SYNC.search("/" + str(path).replace("\\", "/").strip("/") + "/")
    return found[1] if found else None


def find_stale_locks(
    git_dir: Path, min_age_sec: float = 30.0, now: float | None = None
) -> list[Path]:
    now = time.time() if now is None else now
    if not git_dir.is_dir():
        return []
    return sorted(
        p
        for p in git_dir.rglob("*.lock")
        if p.is_file() and (now - p.stat().st_mtime) >= min_age_sec
    )


@dataclass
class Report:
    ok: list[str] = field(default_factory=list)
    warn: list[str] = field(default_factory=list)
    block: list[str] = field(default_factory=list)

    @property
    def exit_code(self) -> int:
        if self.block:
            return 2
        if self.warn:
            return 1
        return 0


def _git(root: Path, *args: str, timeout: float = 60.0) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, str(exc)
    out = (proc.stdout + proc.stderr).decode("utf-8", errors="replace").replace("\x00", "")
    return proc.returncode, out.strip()


def _check_location(root: Path, rep: Report) -> None:
    marker = cloud_sync_marker(root)
    if not marker:
        rep.ok.append(f"專案位於本機硬碟：{root}")
    elif (root / ".git").exists():
        rep.block.append(
            f"專案含 .git 且位於雲端同步資料夾（偵測到「{marker}」）：{root}\n"
            "      → Git 倉庫必須放本機硬碟（Windows C:\\Users\\USER\\Projects\\<repo> "
            "或 macOS ~/Projects/<repo>），只用 GitHub 跨機同步。"
        )
    else:
        rep.warn.append(f"目錄位於雲端同步資料夾（{marker}），目前無 .git，請勿在此執行 git init。")


def _check_git(root: Path, rep: Report, min_lock_age: float) -> bool:
    """Git 資料夾、鎖定檔、HEAD；回傳能不能繼續檢查。"""
    code, git_dir_raw = _git(root, "rev-parse", "--absolute-git-dir")
    if code != 0:
        rep.block.append(f"此目錄不是可用的 Git 倉庫：{git_dir_raw}")
        return False
    git_dir = Path(git_dir_raw)
    locks = find_stale_locks(git_dir, min_age_sec=min_lock_age)
    if locks:
        names = ", ".join(str(p.relative_to(git_dir)) for p in locks[:5])
        rep.block.append(
            f".git 內殘留 {len(locks)} 個鎖定檔（{names}）。"
            "請確認無其他 git 執行中後再移除，並檢查 refs 是否完整。"
        )
    else:
        rep.ok.append(".git 無殘留 *.lock 鎖定檔")
    code, head_short = _git(root, "rev-parse", "--verify", "--short", "HEAD")
    if code != 0:
        rep.block.append("HEAD 無法解析（尚無任何提交，或分支 ref 遭同步損毀）。")
        return False
    rep.ok.append(f"HEAD 正常（{head_short}）")
    return True


def _check_tracked(root: Path, rep: Report) -> None:
    # quotepath 關掉，中文檔名才不會被加上引號而比對不到
    code, tracked_raw = _git(root, "-c", "core.quotepath=off", "ls-files")
    if code != 0:
        rep.block.append(f"列不出 Git 追蹤的檔，沒辦法確認有沒有機密檔：{tracked_raw}")
        return
    bad = [
        name
        for name in tracked_raw.splitlines()
        if any(pat.search(name) for pat in FORBIDDEN_TRACKED_PATTERNS)
    ]
    if bad:
        rep.block.append(f"偵測到敏感檔案被 Git 追蹤（{len(bad)} 檔）：{', '.join(bad[:5])}")
    else:
        rep.ok.append("Git 追蹤清單未含 .env / 私鑰 / 憑證檔")


def _check_worktree(root: Path, rep: Report) -> None:
    code, status_short = _git(root, "status", "-sb")
    if code != 0:
        rep.warn.append(f"git status 沒跑成：{status_short}")
        return
    dirty = [line for line in status_short.splitlines()[1:] if line.strip()]
    if dirty:
        rep.warn.append(f"工作區有 {len(dirty)} 項未提交變更（請於收工時檢查與提交）。")
    else:
        rep.ok.append("工作區乾淨（無未提交變更）")


def _check_remote(root: Path, rep: Report) -> None:
    """只看不改：抓遠端資訊，報告領先或落後。"""
    code, remotes = _git(root, "remote")
    if code != 0 or not remotes.strip():
        rep.warn.append("尚未設定 Git 遠端倉庫（origin）。")
        return
    code, text = _git(root, "fetch", "--quiet")
    if code != 0:
        rep.warn.append(f"唯讀 git fetch 失敗（可改用 --offline）：{text}")
        return
    behind_code, behind = _git(root, "rev-list", "--count", "HEAD..@{u}")
    ahead_code, ahead = _git(root, "rev-list", "--count", "@{u}..HEAD")
    if behind_code or ahead_code:
        rep.warn.append("目前分支尚未設定上游追蹤分支（upstream）。")
        return
    if int(behind):
        rep.warn.append(
            f"本機落後遠端 {behind} 個 commit（尚未自動 pull；確認後請執行 git pull --ff-only）。"
        )
    if int(ahead):
        rep.warn.append(f"本機領先遠端 {ahead} 個 commit（尚未 push）。")
    if not int(behind) and not int(ahead):
        rep.ok.append("本機與遠端分支完全同步")


def run_doctor(root: Path, offline: bool = False, min_lock_age: float = 30.0) -> Report:
    """跑全部檢查；Git 本身壞掉時，後面的就不用看了。"""
    rep, resolved = Report(), root.resolve()
    _check_location(resolved, rep)
    if not _check_git(resolved, rep, min_lock_age):
        return rep
    _check_tracked(resolved, rep)
    _check_worktree(resolved, rep)
    if not offline:
        _check_remote(resolved, rep)
    return rep


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Cross-platform Git workspace health doctor")
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="Target project root directory",
    )
    parser.add_argument("--offline", action="store_true", help="Skip git fetch remote check")
    parser.add_argument(
        "--block-only",
        action="store_true",
        help="Return non-zero (2) only on blocking issues; "
        "treat warnings as exit 0 (for Stop Hooks / CI gates)",
    )
    parser.add_argument(
        "--min-lock-age", type=float, default=30.0, help="Stale lock age threshold in seconds"
    )
    args = parser.parse_args()

    rep = run_doctor(args.root, offline=args.offline, min_lock_age=args.min_lock_age)
    for item in rep.ok:
        print(f"[OK]   {item}")
    for item in rep.warn:
        print(f"[提醒] {item}")
    for item in rep.block:
        print(f"[阻擋] {item}")

    if args.block_only:
        return 2 if rep.block else 0
    return rep.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
