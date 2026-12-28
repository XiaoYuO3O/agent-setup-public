"""讀指令列。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

from .api import DEFAULT_TIMEOUT_MS
from .call import DEFAULT_EXPECTED_OUTPUT_TOKENS, call_with_fallback
from .ledger import resolve_ledger_path, summarize_ledger
from .pricing import load_pricing_table
from .routing import VALID_TASK_TYPES, VALID_THINKING_LEVELS, VALID_URGENCIES


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Gemini API Rule-first 模型與費率路由器（Interactions API）。"
    )
    parser.add_argument("--prompt", help="輸入提示詞")
    parser.add_argument("--prompt-file", help="從 UTF-8 檔案讀取提示詞")
    parser.add_argument(
        "--task-type", default="auto", choices=VALID_TASK_TYPES, help="任務分類（預設 auto）"
    )
    parser.add_argument("--model", dest="model_override", help="手動指定模型 ID")
    parser.add_argument(
        "--private", action="store_true", help="私密資料標記（強制付費級無訓練路線）"
    )
    parser.add_argument("--prefer-paid", action="store_true", help="優先使用付費 API 金鑰")
    parser.add_argument(
        "--urgency", default="realtime", choices=VALID_URGENCIES, help="急迫度（預設 realtime）"
    )
    parser.add_argument(
        "--expected-output-tokens",
        type=int,
        default=DEFAULT_EXPECTED_OUTPUT_TOKENS,
        help=f"呼叫前預算預估輸出 token 數（預設 {DEFAULT_EXPECTED_OUTPUT_TOKENS}）",
    )
    parser.add_argument("--system-instruction", help="系統提示詞")
    parser.add_argument(
        "--thinking-level", choices=VALID_THINKING_LEVELS, help="思考等級（minimal/medium/high）"
    )
    parser.add_argument("--previous-interaction-id", help="延續前次 Interaction ID")
    parser.add_argument(
        "--max-request-usd", type=float, default=None, help="覆寫單次預算門檻（USD）"
    )
    parser.add_argument("--max-daily-usd", type=float, default=None, help="覆寫每日預算門檻（USD）")
    parser.add_argument(
        "--confirm-budget", action="store_true", help="已獲人類確認，允許超過預算門檻繼續執行"
    )
    parser.add_argument(
        "--timeout-ms",
        type=int,
        default=DEFAULT_TIMEOUT_MS,
        help=f"單一模型請求逾時毫秒數（預設 {DEFAULT_TIMEOUT_MS}）",
    )
    parser.add_argument("--pricing-file", help="自訂 pricing_table.json 路徑")
    parser.add_argument("--ledger-dir", help="覆寫專案外帳本與設定目錄")
    parser.add_argument(
        "--dry-run", action="store_true", help="離線預覽路由、費率、預算與 http_options"
    )
    parser.add_argument("--summary", action="store_true", help="檢視專案外本機帳本累計花費")
    parser.add_argument("--json", action="store_true", help="以 JSON 格式輸出結果")
    return parser


def _show_summary(summary: Dict[str, Any]) -> None:
    print(
        f"[SUMMARY] 今日({summary['today']}) ${summary['today_spent_usd']:.6f} USD | "
        f"累計({summary['total_calls']} 筆) ${summary['total_spent_usd']:.6f} USD | "
        f"帳本：{summary['ledger_path']}"
    )
    if summary["pricing_staleness"]["warning"]:
        print(f"[WARN] {summary['pricing_staleness']['warning']}", file=sys.stderr)


def _show_result(result: Dict[str, Any]) -> None:
    for warning in (
        result.get("pricing_staleness", {}).get("warning"),
        result.get("ledger_warning"),
    ):
        if warning:
            print(f"[WARN] {warning}", file=sys.stderr)
    status = result["status"]
    if status == "dry_run":
        r = result["route"]
        print(
            f"[DRY-RUN] model={r['selected_model']} mode={r['billing_mode']} "
            f"private={r['private']} est_in={result['estimated_input_tokens']} "
            f"est_cost=${result['estimated_cost_usd']:.6f} ladder={r['fallback_ladder']}"
        )
    elif status == "budget_confirmation_required":
        reasons = "；".join(result["budget"]["reasons"])
        print(
            f"[BUDGET_STOP] 超出預算門檻：{reasons}（確認後請補上 --confirm-budget）",
            file=sys.stderr,
        )
    elif status == "ok":
        print(
            f"[OK] model={result['selected_model']} downgraded={result['downgraded']} "
            f"cost=${result['cost_usd']:.6f} USD"
        )
        if result.get("output_text"):
            print(result["output_text"])
    else:
        detail = result.get("error") or result.get("attempts")
        print(f"[FAIL] status={status} detail={detail}", file=sys.stderr)


def _call(
    args: argparse.Namespace, prompt: str, pricing: Dict[str, Any], ledger: Path
) -> Dict[str, Any]:
    return call_with_fallback(
        prompt=prompt,
        task_type=args.task_type,
        model_override=args.model_override,
        private=args.private,
        prefer_paid=args.prefer_paid,
        urgency=args.urgency,
        expected_output_tokens=args.expected_output_tokens,
        system_instruction=args.system_instruction,
        thinking_level=args.thinking_level,
        previous_interaction_id=args.previous_interaction_id,
        max_request_usd=args.max_request_usd,
        max_daily_usd=args.max_daily_usd,
        confirm_budget=args.confirm_budget,
        timeout_ms=args.timeout_ms,
        pricing=pricing,
        ledger_path=ledger,
        dry_run=args.dry_run,
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    """程式進入點；回傳結束碼。"""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = _build_parser().parse_args(argv)
    try:
        pricing = load_pricing_table(Path(args.pricing_file) if args.pricing_file else None)
    except (FileNotFoundError, ValueError) as exc:
        print(f"費率表錯誤：{exc}", file=sys.stderr)
        return 2
    ledger_path = resolve_ledger_path(args.ledger_dir)

    if args.summary:
        result, show = summarize_ledger(ledger_path, pricing=pricing), _show_summary
    else:
        prompt, show = args.prompt, _show_result
        if args.prompt_file:
            prompt = Path(args.prompt_file).read_text(encoding="utf-8").strip()
        if not prompt or not prompt.strip():
            print("錯誤：請提供 --prompt 或 --prompt-file（或改用 --summary）。", file=sys.stderr)
            return 2
        try:
            result = _call(args, prompt, pricing, ledger_path)
        except ImportError:
            print(
                '錯誤：缺少 google-genai 套件，請改用：uv run --with "google-genai>=3.8.0" '
                "python <skill_dir>/scripts/gemini_router.py ...",
                file=sys.stderr,
            )
            return 2
        except (ValueError, FileNotFoundError) as exc:
            print(f"參數錯誤：{exc}", file=sys.stderr)
            return 2
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        show(result)
    return 0 if args.summary else int(result.get("exit_code", 1))
