"""Build editable 16:9 PowerPoint (.pptx) decks and slice icon sprite sheets.

Usage:
    uv run --with python-pptx --with pillow python build_pptx.py slice-grid \
        --input sheet.png --rows 2 --cols 3 --out-dir icons/ --prefix icon

    uv run --with python-pptx --with pillow python build_pptx.py build \
        --spec deck.json --output presentation.pptx
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from deckbuilder.cli import main  # noqa: E402 - 要先加路徑才找得到

if __name__ == "__main__":
    raise SystemExit(main())
