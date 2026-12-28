"""生圖：額度用完時依序換模型。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness_case import REPO_ROOT, FakeApiError, load_module  # noqa: E402 - 要先加路徑

generate_image = load_module(
    "generate_image", ".agents", "skills", "12-draw", "scripts", "generate_image.py"
)


class TestGenerateImageFallback(unittest.TestCase):
    def test_default_ladder_and_start_model(self) -> None:
        self.assertEqual(
            generate_image.resolve_model_ladder(),
            [
                "gemini-nano-banana-3",
                "gemini-nano-banana-2.1",
                "gemini-3-pro-image",
                "gemini-3.1-flash-image",
                "gemini-3.1-flash-lite-image",
            ],
        )
        self.assertEqual(
            generate_image.resolve_model_ladder(start_model="gemini-nano-banana-2.1"),
            [
                "gemini-nano-banana-2.1",
                "gemini-3-pro-image",
                "gemini-3.1-flash-image",
                "gemini-3.1-flash-lite-image",
            ],
        )
        with self.assertRaises(ValueError):
            generate_image.resolve_model_ladder(start_model="gemini-2.5-flash-image")

    def test_parameter_sanitization_on_downgrade(self) -> None:
        nb3_spec = generate_image.build_request_spec(
            model="gemini-nano-banana-3",
            prompt="A clean diagram",
            aspect_ratio="16:9",
            image_size="8K",
            background="transparent",
            mime_type="image/png",
            thinking_level="medium",
        )
        self.assertEqual(nb3_spec["api_version"], "v1beta")
        self.assertEqual(nb3_spec["params"]["response_format"]["image_size"], "8K")
        self.assertEqual(nb3_spec["params"]["response_format"]["background"], "transparent")
        self.assertEqual(nb3_spec["params"]["response_format"]["mime_type"], "image/png")
        self.assertNotIn("response_modalities", nb3_spec["params"])
        self.assertNotIn("max_output_tokens", nb3_spec["params"])

        nb21_spec = generate_image.build_request_spec(
            model="gemini-nano-banana-2.1",
            prompt="A clean diagram",
            aspect_ratio="16:9",
            image_size="8K",
            background="transparent",
            mime_type="image/png",
            thinking_level="medium",
        )
        self.assertEqual(nb21_spec["api_version"], "v1")
        self.assertEqual(nb21_spec["params"]["response_format"]["image_size"], "4K")
        self.assertNotIn("background", nb21_spec["params"]["response_format"])
        self.assertNotIn("mime_type", nb21_spec["params"]["response_format"])
        self.assertNotIn("response_modalities", nb21_spec["params"])
        self.assertNotIn("max_output_tokens", nb21_spec["params"])
        self.assertTrue(nb21_spec["sanitizations"])

        with self.assertRaises(ValueError):
            generate_image.build_request_spec(
                model="gemini-nano-banana-3",
                prompt="Invalid transparent jpeg",
                background="transparent",
                mime_type="image/jpeg",
            )

    def test_fallback_on_quota_and_permission_errors(self) -> None:
        import base64
        from types import SimpleNamespace

        png_bytes = b"\x89PNG\r\n\x1a\nfake-png-payload"
        png_b64 = base64.b64encode(png_bytes).decode("utf-8")
        called_models: list[str] = []

        class _FakeInteractions:
            def create(self, **kwargs):
                model = kwargs["model"]
                called_models.append(model)
                if model == "gemini-nano-banana-3":
                    raise FakeApiError(429, "quota_exceeded: daily limit reached")
                if model == "gemini-nano-banana-2.1":
                    raise FakeApiError(503, "service_unavailable: temporarily overloaded")
                return SimpleNamespace(
                    output_image=SimpleNamespace(data=png_b64, mime_type="image/png")
                )

        def _fake_factory(api_version: str, timeout_ms: int):
            return SimpleNamespace(interactions=_FakeInteractions())

        with tempfile.TemporaryDirectory() as tmp:
            out_file = Path(tmp) / "out" / "diagram.png"
            res = generate_image.generate_with_fallback(
                prompt="System architecture",
                output_path=out_file,
                image_size="8K",
                background="transparent",
                mime_type="image/png",
                client_factory=_fake_factory,
            )
            self.assertEqual(res["status"], "ok")
            self.assertEqual(res["selected_model"], "gemini-3-pro-image")
            self.assertEqual(res["selected_model_name"], "Nano Banana Pro")
            self.assertTrue(res["downgraded"])
            self.assertEqual(len(res["attempts"]), 2)
            self.assertEqual(res["attempts"][0]["reason"], "quota_or_rate_limit")
            self.assertEqual(res["attempts"][1]["reason"], "service_unavailable")
            self.assertEqual(
                called_models,
                ["gemini-nano-banana-3", "gemini-nano-banana-2.1", "gemini-3-pro-image"],
            )
            self.assertTrue(out_file.is_file())
            self.assertEqual(out_file.read_bytes(), png_bytes)

        # Also verify 403 permission_denied triggers fallback (e.g. free-tier key on NB3)
        should_fb, reason = generate_image.classify_api_error(
            FakeApiError(403, "permission_denied: paid tier required")
        )
        self.assertTrue(should_fb)
        self.assertEqual(reason, "permission_or_tier_denied")

    def test_no_fallback_on_auth_error(self) -> None:
        from types import SimpleNamespace

        called_models: list[str] = []

        class _AuthFailInteractions:
            def create(self, **kwargs):
                called_models.append(kwargs["model"])
                raise FakeApiError(401, "authentication: invalid API key")

        with tempfile.TemporaryDirectory() as tmp:
            res = generate_image.generate_with_fallback(
                prompt="Test prompt",
                output_path=Path(tmp) / "auth.png",
                client_factory=lambda _v, _t: SimpleNamespace(interactions=_AuthFailInteractions()),
            )
            self.assertEqual(res["status"], "error")
            self.assertTrue(res["fatal"])
            self.assertEqual(len(res["attempts"]), 1)
            self.assertEqual(res["attempts"][0]["reason"], "authentication_error")
            self.assertEqual(called_models, ["gemini-nano-banana-3"])

    def test_all_models_exhausted(self) -> None:
        from types import SimpleNamespace

        class _AlwaysQuotaInteractions:
            def create(self, **kwargs):
                raise FakeApiError(429, "RESOURCE_EXHAUSTED: rate_limit_exceeded")

        with tempfile.TemporaryDirectory() as tmp:
            res = generate_image.generate_with_fallback(
                prompt="Test prompt",
                output_path=Path(tmp) / "exhausted.png",
                client_factory=lambda _v, _t: SimpleNamespace(
                    interactions=_AlwaysQuotaInteractions()
                ),
            )
            self.assertEqual(res["status"], "exhausted")
            self.assertFalse(res["fatal"])
            self.assertEqual(len(res["attempts"]), 5)

    def test_cli_dry_run_and_missing_key(self) -> None:
        script = REPO_ROOT / ".agents" / "skills" / "12-draw" / "scripts" / "generate_image.py"
        p_dry = subprocess.run(
            [
                sys.executable,
                str(script),
                "--prompt",
                "Architecture overview",
                "--start-model",
                "gemini-nano-banana-2.1",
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
        self.assertEqual(dry_data["api"], "interactions")
        self.assertEqual(
            [m["model"] for m in dry_data["ladder"]],
            [
                "gemini-nano-banana-2.1",
                "gemini-3-pro-image",
                "gemini-3.1-flash-image",
                "gemini-3.1-flash-lite-image",
            ],
        )

        clean_env = dict(os.environ)
        clean_env.pop("GEMINI_API_KEY", None)
        clean_env.pop("GOOGLE_API_KEY", None)
        with tempfile.TemporaryDirectory() as tmp:
            p_nokey = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "--prompt",
                    "Architecture overview",
                    "--output",
                    str(Path(tmp) / "out.png"),
                ],
                env=clean_env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            self.assertEqual(p_nokey.returncode, 2)
            self.assertIn("GEMINI_API_KEY", p_nokey.stderr)


if __name__ == "__main__":
    unittest.main()
