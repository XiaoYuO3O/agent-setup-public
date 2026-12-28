"""讀任務單開頭的設定；沒裝 PyYAML 也能讀。"""

from __future__ import annotations

import re
from pathlib import Path

from .report import EnvError

try:
    import yaml
except ImportError:  # 全域技能在沒裝 PyYAML 的專案也要能跑
    yaml = None

_MINI_KEY = re.compile(r"^([A-Za-z_][\w\-]*)[ \t]*:(?:[ \t]+(.*))?$")


def _strip_comment(line: str) -> str:
    """去掉引號外、前面是空白（或行首）的 # 註解。"""
    quote = ""
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = ""
        elif ch in "'\"" and (i == 0 or line[i - 1] in " \t[,:-"):
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            return line[:i].rstrip()
    return line.rstrip()


def _mini_scalar(v: str, n: int) -> object:
    v = v.strip()
    if v in ("", "~", "null", "Null", "NULL"):
        return None
    if v[0] in "'\"":
        if len(v) < 2 or v[-1] != v[0]:
            raise ValueError(f"第 {n} 行引號沒有成對")
        return v[1:-1]
    if v[0] in "|>":
        raise ValueError(f"第 {n} 行是多行區塊字串（{v[0]}），精簡解析器不支援")
    if v[0] in "{&*!":
        raise ValueError(f"第 {n} 行用了精簡解析器不支援的 YAML 語法（{v[0]}）")
    if v[0] == "[":
        if v[-1] != "]":
            raise ValueError(f"第 {n} 行的 [ ] 清單沒有結束")
        inner = v[1:-1].strip()
        return [_mini_scalar(x, n) for x in inner.split(",")] if inner else []
    return v


def mini_yaml(text: str) -> dict:
    """沒有 PyYAML 時的精簡解析器：「鍵: 值」、「- 清單項目」、一層巢狀「鍵: 值」；其餘寫法丟 ValueError（回 2）。"""
    data: dict[str, object] = {}
    block: str | None = None  # 目前可接清單或巢狀鍵值的頂層鍵
    for n, raw in enumerate(text.splitlines(), 1):
        if "\t" in raw[: len(raw) - len(raw.lstrip())]:
            raise ValueError(f"第 {n} 行用 Tab 縮排")
        line = _strip_comment(raw)
        if not line.strip():
            continue
        indented = line[0] == " "
        s = line.strip()
        if s == "-" or s.startswith("- "):
            if block is None:
                raise ValueError(f"第 {n} 行的清單項目前面沒有鍵")
            cur = data[block]
            if cur is None:
                cur = data[block] = []
            if not isinstance(cur, list):
                raise ValueError(f"第 {n} 行：{block} 已是鍵值對，不能再接清單項目")
            cur.append(_mini_scalar(s[1:], n))
            continue
        m = _MINI_KEY.match(s)
        if not m:
            raise ValueError(f"第 {n} 行不是「鍵: 值」或「- 項目」：{s[:30]}")
        k, v = m.group(1), m.group(2) or ""
        if indented:
            if block is None:
                raise ValueError(f"第 {n} 行縮排的鍵前面沒有上層鍵")
            cur = data[block]
            if cur is None:
                cur = data[block] = {}
            if not isinstance(cur, dict):
                raise ValueError(f"第 {n} 行：{block} 已是清單，不能再接鍵值對")
            if not v.strip():
                raise ValueError(f"第 {n} 行：精簡解析器只支援一層巢狀")
            cur[k] = _mini_scalar(v, n)
            continue
        data[k] = _mini_scalar(v, n)
        block = k if data[k] is None else None
    return data


def read_front_matter(path: Path) -> dict:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise EnvError(f"找不到任務單 {path}") from None
    except (OSError, UnicodeDecodeError) as exc:
        raise EnvError(f"讀不到任務單 {path}：{type(exc).__name__}") from None
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise EnvError(f"{path.name} 開頭不是 YAML 前言（第一行要是 ---）")
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        raise EnvError(f"{path.name} 的 YAML 前言沒有結束的 ---") from None
    body = "\n".join(lines[1:end])
    if yaml is not None:
        try:
            data = yaml.safe_load(body)
        except yaml.YAMLError as exc:
            raise EnvError(
                f"{path.name} 的 YAML 前言解析失敗：{str(exc).splitlines()[0]}"
            ) from None
    else:
        try:
            data = mini_yaml(body)
        except ValueError as exc:
            raise EnvError(
                f"{path.name} 的 YAML 前言解析失敗（未裝 PyYAML，精簡解析器）：{exc}"
            ) from None
    if not isinstance(data, dict):
        raise EnvError(f"{path.name} 的 YAML 前言不是鍵值對")
    return data
