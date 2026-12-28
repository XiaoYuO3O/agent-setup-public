#!/usr/bin/env python3
"""Rule-first Gemini API model, privacy, budget, and cost-ledger router (Interactions API).

Pure Python 3.9+ stdlib for offline routing, token estimation, pricing staleness checks,
--dry-run previews, and --summary reporting. Lazy-imports `google.genai` only for live API calls.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from gemrouter.api import build_http_options  # noqa: E402, F401 - 別的程式和測試從這裡拿
from gemrouter.call import call_with_fallback  # noqa: E402, F401 - 別的程式和測試從這裡拿
from gemrouter.cli import main  # noqa: E402 - 要先加路徑才找得到
from gemrouter.keys import resolve_api_key  # noqa: E402, F401 - 別的程式和測試從這裡拿
from gemrouter.ledger import append_ledger_entry, load_ledger_entries, resolve_ledger_dir  # noqa: E402, F401 - 別的程式和測試從這裡拿
from gemrouter.pricing import check_pricing_staleness, load_pricing_table  # noqa: E402, F401 - 別的程式和測試從這裡拿
from gemrouter.routing import route_task  # noqa: E402, F401 - 別的程式和測試從這裡拿

if __name__ == "__main__":
    raise SystemExit(main())
