"""找顯示卡需要的檔，決定用顯示卡還是 CPU。"""

from __future__ import annotations

import os
import site
import sys
from pathlib import Path
from typing import Any

_DLL_HANDLES: list[Any] = []


def register_nvidia_dll_dirs() -> list[Path]:
    """Register pip-installed NVIDIA cuBLAS/cuDNN DLL directories before importing ctranslate2."""
    registered: list[Path] = []
    seen: set[Path] = set()
    roots = [Path(sys.prefix)]
    for sp in site.getsitepackages():
        roots.append(Path(sp))

    sub_glob = "nvidia/*/bin" if sys.platform == "win32" else "nvidia/*/lib"
    for root in roots:
        for base in (root, root / "Lib" / "site-packages"):
            if not base.is_dir():
                continue
            for dll_dir in sorted(base.glob(sub_glob)):
                resolved = dll_dir.resolve()
                if resolved in seen or not resolved.is_dir():
                    continue
                seen.add(resolved)
                registered.append(resolved)
                if sys.platform == "win32" and hasattr(os, "add_dll_directory"):
                    _DLL_HANDLES.append(os.add_dll_directory(str(resolved)))
                os.environ["PATH"] = str(resolved) + os.pathsep + os.environ.get("PATH", "")
    return registered


def resolve_local_runtime(device_arg: str, compute_arg: str) -> tuple[str, str]:
    import ctranslate2

    cuda_count = 0
    try:
        cuda_count = ctranslate2.get_cuda_device_count()
    except Exception:
        cuda_count = 0

    if device_arg == "auto":
        device = "cuda" if cuda_count > 0 else "cpu"
    else:
        device = device_arg

    if compute_arg == "auto":
        compute_type = "float16" if device == "cuda" else "int8"
    else:
        compute_type = compute_arg
    return device, compute_type


def prepare() -> None:
    """載入 faster-whisper 之前要先做的設定。"""
    register_nvidia_dll_dirs()
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
