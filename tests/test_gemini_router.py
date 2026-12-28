"""Gemini 路由：選模型、算花費、守預算。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness_case import REPO_ROOT, FakeApiError, load_module  # noqa: E402 - 要先加路徑

check_rdq = load_module("check_rdq", ".agents", "skills", "rdq", "scripts", "check_rdq.py")
gemini_router = load_module(
    "gemini_router", ".agents", "skills", "18-gemini-router", "scripts", "gemini_router.py"
)


class _FakeUsage:
    def __init__(self, inp: int, out: int, thought: int = 0, cached: int = 0) -> None:
        self.total_input_tokens = inp
        self.total_output_tokens = out
        self.total_thought_tokens = thought
        self.total_cached_tokens = cached
        self.total_tokens = inp + out + thought


class _FakeInteraction:
    def __init__(self, text: str, usage: _FakeUsage, iid: str = "int_123") -> None:
        self.output_text = text
        self.usage = usage
        self.id = iid


class TestGeminiRouter(unittest.TestCase):
    def setUp(self) -> None:
        self.pricing = gemini_router.load_pricing_table()

    def test_rule_routing_and_urgency(self) -> None:
        r_lite = gemini_router.route_task("翻譯這段 JSON 並做分類", pricing=self.pricing)
        self.assertEqual(r_lite["selected_model"], "gemini-3.5-flash-lite")
        self.assertEqual(r_lite["billing_mode"], "standard")

        r_daily = gemini_router.route_task("寫一個整理檔案的 Python 腳本", pricing=self.pricing)
        self.assertEqual(r_daily["selected_model"], "gemini-4-hydrogen")

        r_reason = gemini_router.route_task("請協助重構與根因分析這段程式", pricing=self.pricing)
        self.assertEqual(r_reason["selected_model"], "gemini-4-neon")

        r_deep = gemini_router.route_task(
            "請做分散式系統架構設計", urgency="batch", pricing=self.pricing
        )
        self.assertEqual(r_deep["selected_model"], "gemini-4-carbon")
        self.assertEqual(r_deep["billing_mode"], "batch")
        self.assertEqual(
            r_deep["fallback_ladder"],
            ["gemini-4-carbon", "gemini-4-neon", "gemini-4-hydrogen", "gemini-3.5-flash-lite"],
        )

        r_explicit = gemini_router.route_task(
            "hello", task_type="reasoning", urgency="flex", pricing=self.pricing
        )
        self.assertEqual(r_explicit["selected_model"], "gemini-4-neon")
        self.assertEqual(r_explicit["billing_mode"], "flex")

    def test_private_and_dual_key_resolution(self) -> None:
        hydrogen_info = self.pricing["models"]["gemini-4-hydrogen"]
        carbon_info = self.pricing["models"]["gemini-4-carbon"]
        dual_env = {
            "GEMINI_FREE_API_KEY": "free-key-value",
            "GEMINI_PAID_API_KEY": "paid-key-value",
        }
        k_free = gemini_router.resolve_api_key(
            private=False, model_info=hydrogen_info, env=dual_env
        )
        self.assertEqual(k_free["key_tier"], "free")
        self.assertEqual(k_free["key_source"], "GEMINI_FREE_API_KEY")

        k_priv = gemini_router.resolve_api_key(private=True, model_info=hydrogen_info, env=dual_env)
        self.assertEqual(k_priv["key_tier"], "paid")
        self.assertEqual(k_priv["key_source"], "GEMINI_PAID_API_KEY")

        only_free_env = {"GEMINI_FREE_API_KEY": "free-only"}
        k_priv_blocked = gemini_router.resolve_api_key(
            private=True, model_info=hydrogen_info, env=only_free_env
        )
        self.assertIsNone(k_priv_blocked["api_key"])
        self.assertEqual(k_priv_blocked["key_tier"], "paid")

        single_paid_env = {"GEMINI_API_KEY": "single-key"}
        k_carbon = gemini_router.resolve_api_key(
            private=False, model_info=carbon_info, env=single_paid_env
        )
        self.assertEqual(k_carbon["key_tier"], "paid")
        self.assertEqual(k_carbon["key_source"], "GEMINI_API_KEY")

    def test_budget_stop_exit_3_and_confirm_override(self) -> None:
        calls: list[str] = []

        class _FakeModels:
            def count_tokens(self, *, model: str, contents: str):
                return type("CT", (), {"total_tokens": 5000})()

        class _FakeInteractions:
            def create(self, **kwargs):
                calls.append(kwargs["model"])
                return _FakeInteraction("ok", _FakeUsage(5000, 1000))

        class _FakeClient:
            models = _FakeModels()
            interactions = _FakeInteractions()

        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp) / "ledger.jsonl"
            # Carbon ($4/$20 per 1M) with 5000 in + 10000 expected out = $0.22 > $0.05
            res_stop = gemini_router.call_with_fallback(
                prompt="請進行系統架構設計",
                expected_output_tokens=10000,
                pricing=self.pricing,
                ledger_path=ledger,
                client_factory=lambda _t: _FakeClient(),
                env={"GEMINI_API_KEY": "dummy"},
                today=date(2026, 12, 16),
            )
            self.assertEqual(res_stop["status"], "budget_confirmation_required")
            self.assertEqual(res_stop["exit_code"], 3)
            self.assertEqual(calls, [])
            self.assertFalse(ledger.exists())

            res_go = gemini_router.call_with_fallback(
                prompt="請進行系統架構設計",
                expected_output_tokens=10000,
                confirm_budget=True,
                pricing=self.pricing,
                ledger_path=ledger,
                client_factory=lambda _t: _FakeClient(),
                env={"GEMINI_API_KEY": "dummy"},
                today=date(2026, 12, 16),
            )
            self.assertEqual(res_go["status"], "ok")
            self.assertEqual(res_go["exit_code"], 0)
            self.assertEqual(calls, ["gemini-4-carbon"])

            # Daily cap check: already spent $0.49 today, next call pushes over $0.50
            gemini_router.append_ledger_entry(
                ledger, {"date": "2026-12-16", "model": "gemini-4-hydrogen", "cost_usd": 0.49}
            )
            res_daily = gemini_router.call_with_fallback(
                prompt="一般程式撰寫",
                expected_output_tokens=2000,
                max_request_usd=1.0,
                max_daily_usd=0.50,
                pricing=self.pricing,
                ledger_path=ledger,
                client_factory=lambda _t: _FakeClient(),
                env={"GEMINI_API_KEY": "dummy"},
                today=date(2026, 12, 16),
            )
            self.assertEqual(res_daily["exit_code"], 3)
            self.assertTrue(res_daily["budget"]["exceeds_daily"])

    def test_fallback_on_503_429_and_stop_on_401(self) -> None:
        self.assertEqual(gemini_router.build_http_options()["retry_options"], {"attempts": 1})

        class _FallbackInteractions:
            def create(self, **kwargs):
                m = kwargs["model"]
                if m == "gemini-4-carbon":
                    raise FakeApiError(503, "service_unavailable")
                if m == "gemini-4-neon":
                    raise FakeApiError(429, "rate_limit_exceeded")
                return _FakeInteraction("fallback success", _FakeUsage(1000, 500, thought=100))

        class _FallbackClient:
            models = None
            interactions = _FallbackInteractions()

        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp) / "ledger.jsonl"
            res = gemini_router.call_with_fallback(
                prompt="系統架構審查：機密專案",
                private=True,
                pricing=self.pricing,
                ledger_path=ledger,
                client_factory=lambda _t: _FallbackClient(),
                env={"GEMINI_PAID_API_KEY": "paid-dummy"},
                today=date(2026, 12, 16),
            )
            self.assertEqual(res["status"], "ok")
            self.assertEqual(res["selected_model"], "gemini-4-hydrogen")
            self.assertTrue(res["downgraded"])
            self.assertEqual(
                [a["model"] for a in res["attempts"]], ["gemini-4-carbon", "gemini-4-neon"]
            )
            entries = gemini_router.load_ledger_entries(ledger)
            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0]["prompt_preview"], "[REDACTED:PRIVATE]")
            self.assertTrue(entries[0]["private"])

        class _AuthFailInteractions:
            def create(self, **kwargs):
                raise FakeApiError(401, "API_KEY_INVALID")

        class _AuthFailClient:
            models = None
            interactions = _AuthFailInteractions()

        with tempfile.TemporaryDirectory() as tmp:
            res_auth = gemini_router.call_with_fallback(
                prompt="系統架構審查",
                pricing=self.pricing,
                ledger_path=Path(tmp) / "ledger.jsonl",
                client_factory=lambda _t: _AuthFailClient(),
                env={"GEMINI_API_KEY": "bad-key"},
                today=date(2026, 12, 16),
            )
            self.assertEqual(res_auth["status"], "error")
            self.assertTrue(res_auth["fatal"])
            self.assertEqual(len(res_auth["attempts"]), 1)

    def test_pricing_staleness_30_days_and_out_of_repo_ledger(self) -> None:
        fresh = gemini_router.check_pricing_staleness(self.pricing, today=date(2027, 1, 15))
        self.assertEqual(fresh["age_days"], 30)
        self.assertFalse(fresh["is_stale"])
        self.assertIsNone(fresh["warning"])

        stale = gemini_router.check_pricing_staleness(self.pricing, today=date(2027, 1, 16))
        self.assertEqual(stale["age_days"], 31)
        self.assertTrue(stale["is_stale"])
        self.assertIsNotNone(stale["warning"])

        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("GEMINI_ROUTER_DATA_DIR", None)
            default_dir = gemini_router.resolve_ledger_dir()
            self.assertNotIn(REPO_ROOT, default_dir.parents)
            self.assertNotEqual(default_dir, REPO_ROOT)

    def test_cli_dry_run_summary_and_rdq_confirmed(self) -> None:
        script = (
            REPO_ROOT / ".agents" / "skills" / "18-gemini-router" / "scripts" / "gemini_router.py"
        )
        with tempfile.TemporaryDirectory() as tmp:
            p_dry = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "--prompt",
                    "翻譯並分類這段資料",
                    "--ledger-dir",
                    tmp,
                    "--dry-run",
                    "--json",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            self.assertEqual(p_dry.returncode, 0, p_dry.stderr)
            dry_data = json.loads(p_dry.stdout)
            self.assertEqual(dry_data["status"], "dry_run")
            self.assertEqual(dry_data["http_options"]["retry_options"], {"attempts": 1})

            p_sum = subprocess.run(
                [sys.executable, str(script), "--ledger-dir", tmp, "--summary", "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            self.assertEqual(p_sum.returncode, 0, p_sum.stderr)
            sum_data = json.loads(p_sum.stdout)
            self.assertEqual(sum_data["status"], "summary")
            self.assertEqual(sum_data["total_calls"], 0)

        spec = REPO_ROOT / ".agents" / "skills" / "18-gemini-router" / "references" / "需求.md"
        rubric = REPO_ROOT / ".agents" / "skills" / "18-gemini-router" / "references" / "rubric.md"
        self.assertEqual(
            check_rdq.main(["--spec", str(spec), "--rubric", str(rubric), "--require-confirmed"]),
            0,
        )


if __name__ == "__main__":
    unittest.main()
