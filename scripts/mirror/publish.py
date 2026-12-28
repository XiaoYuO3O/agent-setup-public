"""檢查快照，推到公開 repo。"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Tuple


def run_cmd(
    cmd: List[str],
    cwd: Path,
    check: bool = True,
    capture: bool = True,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=str(cwd),
        check=check,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=capture,
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )


def verify_staged_snapshot(dst_root: Path) -> Tuple[bool, List[str]]:
    """Run check_skills.py and unittest inside the staged public snapshot."""
    errors: List[str] = []

    check_script = dst_root / "scripts" / "check_skills.py"
    if check_script.is_file():
        res = run_cmd(
            [
                sys.executable,
                str(check_script),
                "--root",
                str(dst_root),
                "--check-readme",
                "--check-templates",
                "--check-security",
            ],
            cwd=dst_root,
            check=False,
        )
        if res.returncode != 0:
            errors.append(
                f"check_skills.py failed (exit {res.returncode}):\n{res.stdout}\n{res.stderr}"
            )

    tests_dir = dst_root / "tests"
    if tests_dir.is_dir():
        res = run_cmd(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
            cwd=dst_root,
            check=False,
        )
        if res.returncode != 0:
            errors.append(f"unittest failed (exit {res.returncode}):\n{res.stdout}\n{res.stderr}")

    return len(errors) == 0, errors


def get_source_short_sha(src_root: Path) -> str:
    res = run_cmd(["git", "rev-parse", "--short", "HEAD"], cwd=src_root, check=False)
    if res.returncode == 0 and res.stdout.strip():
        return res.stdout.strip()
    return "snapshot"


def publish_snapshot(
    staged_dir: Path,
    public_repo_url: str,
    branch: str,
    source_sha: str,
    author_name: str,
    author_email: str,
) -> Dict[str, str]:
    """Push the sanitized snapshot to public_repo_url without exposing private git history."""
    with tempfile.TemporaryDirectory(prefix="public-mirror-git-") as git_tmp:
        repo_dir = Path(git_tmp) / "repo"
        repo_dir.mkdir(parents=True, exist_ok=True)

        run_cmd(["git", "init", "-b", branch], cwd=repo_dir)
        run_cmd(["git", "config", "user.name", author_name], cwd=repo_dir)
        run_cmd(["git", "config", "user.email", author_email], cwd=repo_dir)
        run_cmd(["git", "remote", "add", "origin", public_repo_url], cwd=repo_dir)

        # Check if remote branch already exists; if so, fetch it as parent (no force-push needed)
        ls_remote = run_cmd(
            ["git", "ls-remote", "--heads", "origin", branch],
            cwd=repo_dir,
            check=False,
        )
        has_remote_branch = ls_remote.returncode == 0 and bool(ls_remote.stdout.strip())
        if has_remote_branch:
            run_cmd(["git", "fetch", "--depth=1", "origin", branch], cwd=repo_dir)
            run_cmd(["git", "checkout", "-B", branch, "FETCH_HEAD"], cwd=repo_dir)
            # Clear existing tracked files before copying the fresh snapshot
            for child in list(repo_dir.iterdir()):
                if child.name == ".git":
                    continue
                if child.is_dir():
                    shutil.rmtree(child)
                else:
                    child.unlink()

        # Copy sanitized snapshot into repo_dir
        for child in sorted(staged_dir.iterdir()):
            target = repo_dir / child.name
            if child.is_dir():
                shutil.copytree(child, target)
            else:
                shutil.copy2(child, target)

        run_cmd(["git", "add", "-A"], cwd=repo_dir)
        status = run_cmd(["git", "status", "--porcelain"], cwd=repo_dir)
        if not status.stdout.strip():
            return {"status": "unchanged", "commit": "none"}

        msg = f"chore: publish sanitized public snapshot ({source_sha})"
        run_cmd(["git", "commit", "-m", msg], cwd=repo_dir)
        commit_sha = run_cmd(["git", "rev-parse", "--short", "HEAD"], cwd=repo_dir).stdout.strip()
        run_cmd(["git", "push", "-u", "origin", branch], cwd=repo_dir)
        return {"status": "pushed", "commit": commit_sha}
