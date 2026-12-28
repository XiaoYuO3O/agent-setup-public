#!/usr/bin/env python3
"""Five-Layer Engineering Loop Engine template (Ch.4: Verify -> Decide -> Repair).

Implements all 4 deterministic stopping conditions:
  1. PASS                : defects list is empty (checked FIRST before any repair!)
  2. HANDOFF_MAX_ITERS   : reached max_iters without passing
  3. HANDOFF_TIME_BUDGET : elapsed seconds exceeded time_budget_sec
  4. HANDOFF_NO_PROGRESS : identical defect signature repeated for no_progress_limit rounds

Writes all 3 mandatory audit files into state_dir:
  1. runs.jsonl      : one JSON line per round (defects, count, elapsed, status)
  2. checkpoint.json : resumable latest state
  3. loop_handoff.md : human-readable handoff separating Failed, Blocked, and Unverified items

Usage:
    # Run built-in 4-ending fake worker self-tests (zero API cost):
    python run_loop.py --selftest

    # Use as a Python library with any verifier + worker callable:
    from run_loop import LoopConfig, run_repair_loop
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import sys
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

VerifierFn = Callable[[], list[str]]
WorkerFn = Callable[[list[str], int], Optional[dict[str, str]]]


@dataclass
class LoopConfig:
    max_iters: int = 5
    time_budget_sec: float = 600.0
    no_progress_limit: int = 2
    state_dir: Path = field(default_factory=lambda: Path(".loop_state"))
    task_name: str = "generic-task"


@dataclass
class LoopResult:
    status: str  # PASS | HANDOFF_MAX_ITERS | HANDOFF_TIME_BUDGET | HANDOFF_NO_PROGRESS | HANDOFF_BLOCKED
    rounds: int
    worker_calls: int
    final_defects: list[str]
    elapsed_sec: float
    blocked_reason: str | None = None
    runs_file: Path | None = None
    checkpoint_file: Path | None = None
    handoff_file: Path | None = None


def _defect_signature(defects: list[str]) -> str:
    canonical = "\n".join(sorted(d.strip() for d in defects))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def _write_handoff_md(
    path: Path,
    task_name: str,
    status: str,
    rounds: int,
    elapsed_sec: float,
    defects: list[str],
    blocked_reason: str | None,
) -> None:
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    lines = [
        f"# Loop 交接單：{task_name}",
        "",
        f"- **停止狀態**：`{status}`",
        f"- **執行輪數**：`{rounds}`",
        f"- **累計耗時**：`{elapsed_sec:.2f}s`",
        f"- **更新時間**：`{ts}`",
        "",
        "## ❌ 失敗／待修項目（Failed — 程式或 Agent 可修）",
    ]
    if defects and not blocked_reason:
        for i, d in enumerate(defects, start=1):
            lines.append(f"{i}. {d}")
    else:
        lines.append("- 無")

    lines.extend(
        [
            "",
            "## ⏸️ 受阻／等外部條件（Blocked — 需人類或外部資源解鎖）",
        ]
    )
    if blocked_reason:
        lines.append(f"- **受阻原因**：{blocked_reason}")
        if defects:
            lines.append("- **受阻時殘留缺陷**：")
            for d in defects:
                lines.append(f"  - {d}")
    else:
        lines.append("- 無")

    lines.extend(
        [
            "",
            "## 🧪 未驗證項目（Unverified — 尚未經獨立軟檢核／實測）",
        ]
    )
    if status == "PASS":
        lines.append(
            "- 硬檢核已全部通過；若 `rubric.md` 含軟檢核條目，請另交獨立唯讀審查子代理（`rubric-grader`）驗證。"
        )
    else:
        lines.append("- 硬檢核尚未完全通過，軟檢核與最終發布驗證待缺陷排除後再執行。")

    lines.extend(
        [
            "",
            "## 🎯 建議接續動作",
            "- 若為 `PASS`：可直接進入獨立唯讀審查（`rubric-grader`）或收工。",
            "- 若為 `HANDOFF_NO_PROGRESS` / `HANDOFF_MAX_ITERS`：請人類檢視 `runs.jsonl` 缺陷軌跡，判斷是規格不清、工具缺少或需調整提示詞層級。",
            "- 若為 `HANDOFF_BLOCKED`：排除外部等待條件後，依 `checkpoint.json` 續跑。",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


class _Trail:
    """把每一輪寫進 runs.jsonl，把最新狀態寫進 checkpoint.json。"""

    def __init__(self, config: LoopConfig) -> None:
        config.state_dir.mkdir(parents=True, exist_ok=True)
        self._task_name = config.task_name
        self.runs = config.state_dir / "runs.jsonl"
        self.checkpoint = config.state_dir / "checkpoint.json"
        self.handoff = config.state_dir / "loop_handoff.md"
        self.runs.write_text("", encoding="utf-8")  # Start fresh audit stream for this run

    def write(self, result: LoopResult, signature: str) -> None:
        """記下這一刻的狀態。"""
        state = {
            "round": result.rounds,
            "worker_calls": result.worker_calls,
            "defect_count": len(result.final_defects),
        }
        elapsed = {"elapsed_sec": round(result.elapsed_sec, 4)}
        why = {"blocked_reason": result.blocked_reason} if result.blocked_reason else {}
        seen = {"signature": signature, "defects": result.final_defects}
        record = {**state, **seen, **elapsed, "decision": result.status, **why}
        with self.runs.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        point = {"task_name": self._task_name, **state, "status": result.status}
        point = {**point, "last_signature": signature, **why, **elapsed}
        text = json.dumps(point, ensure_ascii=False, indent=2)
        self.checkpoint.write_text(text, encoding="utf-8")


def _decide(config: LoopConfig, result: LoopResult, signatures: list[str]) -> str:
    """4 hard stopping rules."""
    recent = signatures[-config.no_progress_limit :]
    if not result.final_defects:
        return "PASS"
    if result.elapsed_sec > config.time_budget_sec:
        return "HANDOFF_TIME_BUDGET"
    if 2 <= config.no_progress_limit <= len(signatures) and len(set(recent)) == 1:
        return "HANDOFF_NO_PROGRESS"
    if result.worker_calls >= config.max_iters:
        return "HANDOFF_MAX_ITERS"
    return "CONTINUE"


def run_repair_loop(
    verifier: VerifierFn,
    worker: WorkerFn,
    config: LoopConfig,
    clock: Callable[[], float] = time.monotonic,
) -> LoopResult:
    """Execute Verify -> Decide -> Repair loop with 4 stopping conditions and 3 audit files."""
    trail = _Trail(config)
    start_time = clock()
    signatures: list[str] = []
    now = LoopResult("CONTINUE", 0, 0, [], 0.0, None, trail.runs, trail.checkpoint, trail.handoff)
    while now.status == "CONTINUE":
        # 1. VERIFY FIRST (never spend worker tokens if already passing)
        now.final_defects = list(verifier())
        now.rounds += 1
        now.elapsed_sec = clock() - start_time
        signatures.append(_defect_signature(now.final_defects))
        # 2. DECIDE
        now.status = _decide(config, now, signatures)
        trail.write(now, signatures[-1])
        if now.status != "CONTINUE":
            break
        # 3. REPAIR (invoke worker for one round)
        now.worker_calls += 1
        answer = worker(now.final_defects, now.worker_calls)
        if isinstance(answer, dict) and answer.get("blocked"):
            now.blocked_reason = str(answer["blocked"])
            now.status = "HANDOFF_BLOCKED"
            now.elapsed_sec = clock() - start_time
            trail.write(now, signatures[-1])
    now.elapsed_sec = clock() - start_time
    _write_handoff_md(
        path=trail.handoff,
        task_name=config.task_name,
        status=now.status,
        rounds=now.rounds,
        elapsed_sec=now.elapsed_sec,
        defects=now.final_defects,
        blocked_reason=now.blocked_reason,
    )
    return now


def _fake_verifiers() -> dict[str, VerifierFn]:
    """假的檢查：收斂（5 → 3 → 2 → 0）、振盪（3 ↔ 4）、每次都不一樣。"""
    converging = iter([["d1", "d2", "d3", "d4", "d5"], ["d1", "d2", "d3"], ["d1", "d2"], []])
    swinging = itertools.cycle([["a", "b", "c"], ["a", "b", "c", "d"]])
    changing = itertools.count()
    return {
        "already-passing": lambda: [],
        "converging": lambda: next(converging),
        "stuck": lambda: ["same-a", "same-b"],
        "oscillating": lambda: next(swinging),
        "timeout": lambda: [f"err-{next(changing)}"],
    }


def run_selftest() -> int:
    """Verify all core endings using fake workers before connecting any real LLM."""
    expected = {  # 名稱 → (結果, 修了幾次；None 是不管)
        "already-passing": ("PASS", 0),
        "converging": ("PASS", 3),
        "stuck": ("HANDOFF_NO_PROGRESS", 1),
        "oscillating": ("HANDOFF_MAX_ITERS", 5),
        "timeout": ("HANDOFF_TIME_BUDGET", None),
    }
    with tempfile.TemporaryDirectory(prefix="loop_selftest_") as tmp:
        for name, verifier in _fake_verifiers().items():
            ticks = itertools.count(0, 100)  # 假時鐘：每看一次就過 100 秒
            result = run_repair_loop(
                verifier=verifier,
                worker=lambda defects, turn: None,
                config=LoopConfig(state_dir=Path(tmp) / name, task_name=name, time_budget_sec=150),
                clock=(lambda ticks=ticks: float(next(ticks))) if name == "timeout" else lambda: 0,
            )
            status, calls = expected[name]
            good = result.status == status and calls in (None, result.worker_calls)
            files = (result.runs_file, result.checkpoint_file, result.handoff_file)
            if not good or not all(path and path.is_file() for path in files):
                print(f"[FAIL] run_loop.py 自檢「{name}」不對：{result}", file=sys.stderr)
                return 1
    print(
        "[PASS] run_loop.py 假工人五種情境自檢全數通過"
        "（0-call PASS / 收斂 / 無進展 / 振盪上限 / 超時）。"
    )
    return 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Five-Layer Engineering repair loop engine")
    parser.add_argument(
        "--selftest", action="store_true", help="Run built-in fake worker self-tests"
    )
    args = parser.parse_args()

    if args.selftest:
        return run_selftest()

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
