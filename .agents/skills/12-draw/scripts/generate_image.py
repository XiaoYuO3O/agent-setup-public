#!/usr/bin/env python3
"""Generate or edit images via Google Gemini Interactions API with automatic Nano Banana model fallback.

Default downgrade ladder:
  gemini-nano-banana-3 -> gemini-nano-banana-2.1 -> gemini-3-pro-image
  -> gemini-3.1-flash-image -> gemini-3.1-flash-lite-image

Requires `google-genai >= 3.8.0` for live calls (e.g. `uv run --with "google-genai>=3.8.0" python ...`),
while `--dry-run` works offline with Python stdlib only.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from imagegen.api import classify_api_error  # noqa: E402, F401 - 別的程式和測試從這裡拿
from imagegen.cli import main  # noqa: E402 - 要先加路徑才找得到
from imagegen.generate import generate_with_fallback  # noqa: E402, F401 - 別的程式和測試從這裡拿
from imagegen.models import resolve_model_ladder  # noqa: E402, F401 - 別的程式和測試從這裡拿
from imagegen.request import build_request_spec  # noqa: E402, F401 - 別的程式和測試從這裡拿

if __name__ == "__main__":
    raise SystemExit(main())
