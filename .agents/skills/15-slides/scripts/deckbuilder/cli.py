"""讀指令列。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .deck import build_presentation
from .sprites import slice_sprite_grid


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="15-slides PPTX builder and sprite-sheet slicer")
    subparsers = parser.add_subparsers(dest="command", required=True)

    build_p = subparsers.add_parser("build", help="Build .pptx from JSON spec")
    build_p.add_argument("--spec", required=True, type=Path, help="Path to deck.json")
    build_p.add_argument("--output", required=True, type=Path, help="Output .pptx path")

    slice_p = subparsers.add_parser(
        "slice-grid", help="Slice a grid icon sheet and remove background"
    )
    slice_p.add_argument("--input", required=True, type=Path, help="Input sprite sheet image")
    slice_p.add_argument("--rows", required=True, type=int, help="Number of grid rows")
    slice_p.add_argument("--cols", required=True, type=int, help="Number of grid columns")
    slice_p.add_argument("--out-dir", required=True, type=Path, help="Output directory for icons")
    slice_p.add_argument("--prefix", default="icon", help="Output filename prefix")
    slice_p.add_argument(
        "--inset", default=0.03, type=float, help="Border inset fraction per cell (default 0.03)"
    )
    slice_p.add_argument(
        "--tolerance", default=38, type=int, help="Background color distance tolerance"
    )
    slice_p.add_argument("--no-rembg", action="store_true", help="Skip background removal")

    args = parser.parse_args()
    if args.command == "build":
        build_presentation(args.spec, args.output)
    elif args.command == "slice-grid":
        slice_sprite_grid(
            input_path=args.input,
            rows=args.rows,
            cols=args.cols,
            out_dir=args.out_dir,
            prefix=args.prefix,
            inset_pct=args.inset,
            tolerance=args.tolerance,
            skip_rembg=args.no_rembg,
        )
    return 0
