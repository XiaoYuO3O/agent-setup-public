"""找出沒指定 UTF-8 的程式。"""

from __future__ import annotations

import ast
from pathlib import Path

from .report_rules import IGNORE_DIR_NAMES

SUBPROCESS_FUNCS = {"run", "check_output", "check_call", "call", "Popen"}


def _kw(call: ast.Call, name: str) -> ast.expr | None:
    for kw in call.keywords:
        if kw.arg == name:
            return kw.value
    return None


def _is_true(node: ast.expr | None) -> bool:
    return isinstance(node, ast.Constant) and node.value is True


def find_encoding_risks(source: str) -> list[tuple[int, str]]:
    """H6c 核心：回傳 (行號, 說明)。Windows 中文語系（cp936/cp950）下未指定 encoding 的文字 I/O 會亂碼或讓 stdout 變 None。"""
    risks: list[tuple[int, str]] = []
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = (
            func.attr
            if isinstance(func, ast.Attribute)
            else (func.id if isinstance(func, ast.Name) else "")
        )
        has_enc = _kw(node, "encoding") is not None
        # 1) subprocess.*(text=True / universal_newlines=True) 未指定 encoding
        if (
            isinstance(func, ast.Attribute)
            and isinstance(func.value, ast.Name)
            and func.value.id == "subprocess"
            and name in SUBPROCESS_FUNCS
            and (_is_true(_kw(node, "text")) or _is_true(_kw(node, "universal_newlines")))
            and not has_enc
        ):
            risks.append((node.lineno, f"subprocess.{name}(text=True) 未指定 encoding"))
        # 2) Path.read_text() / write_text() 未指定 encoding
        elif (
            isinstance(func, ast.Attribute) and name in {"read_text", "write_text"} and not has_enc
        ):
            positional_ok = name == "read_text" and len(node.args) >= 1
            positional_ok = positional_ok or (name == "write_text" and len(node.args) >= 2)
            if not positional_ok:
                risks.append((node.lineno, f".{name}() 未指定 encoding"))
        # 3) 內建 open() 文字模式未指定 encoding
        elif isinstance(func, ast.Name) and name == "open" and not has_enc:
            mode_node = node.args[1] if len(node.args) >= 2 else _kw(node, "mode")
            mode = (
                mode_node.value
                if isinstance(mode_node, ast.Constant) and isinstance(mode_node.value, str)
                else "r"
            )
            if "b" not in mode and len(node.args) < 4:
                risks.append((node.lineno, f"open(mode={mode!r}) 未指定 encoding"))
    return risks


def check_encoding(root: Path) -> list[str]:
    """H6c: 跨平台編碼防呆（Windows cp936/cp950 語系），掃描 scripts/、templates/、.agents/skills/、tests/。"""
    defects: list[str] = []
    for d in [root / "scripts", root / "templates", root / ".agents" / "skills", root / "tests"]:
        if not d.is_dir():
            continue
        for fpath in sorted(d.rglob("*.py")):
            if any(part in IGNORE_DIR_NAMES for part in fpath.parts):
                continue
            try:
                risks = find_encoding_risks(fpath.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, SyntaxError):
                continue  # 語法錯誤由 H6a 回報
            for lineno, msg in risks:
                defects.append(f"H6: 編碼風險 {fpath.relative_to(root).as_posix()}:{lineno}：{msg}")
    return defects
