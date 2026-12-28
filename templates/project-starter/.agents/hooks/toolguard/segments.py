"""把指令切成段落，拿掉只是資料的參數（例如提交訊息），免得誤判。"""

from __future__ import annotations

import re
from typing import List, Optional, Tuple

DATA_ONLY_COMMANDS = frozenset(
    {
        "grep",
        "egrep",
        "fgrep",
        "rg",
        "ag",
        "ack",
        "findstr",
        "select-string",
        "sls",
        "cat",
        "head",
        "tail",
        "less",
        "more",
        "wc",
        "ls",
        "dir",
        "type",
        "stat",
        "file",
        "get-content",
        "gc",
        "get-childitem",
        "gci",
        "get-item",
        "test-path",
        "resolve-path",
        "sha256sum",
        "md5sum",
        "get-filehash",
    }
)


GIT_DATA_SUBCOMMANDS = frozenset(
    {
        "commit",
        "log",
        "show",
        "diff",
        "grep",
        "blame",
        "shortlog",
        "add",
        "status",
        "rm",
        "mv",
        "restore",
    }
)


GH_DATA_SUBCOMMANDS = frozenset({"pr", "issue", "release"})


COMMAND_PREFIX_WORDS = frozenset({"sudo", "command", "env", "time", "nohup", "exec", "&", "."})


ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_]\w*=")


UNSAFE_SCRUB_MARKERS = ("$(", "`", "<(", ">(", ">", "<<")


PIPE_TO_INTERPRETER_RE = re.compile(
    r"\|\s*(?:sudo\s+)?(?:sh|bash|zsh|dash|ksh|fish|pwsh|powershell|cmd|iex|Invoke-Expression|xargs"
    r"|python3?|py|node|perl|ruby)(?:\.exe)?\b",
    re.IGNORECASE,
)


# Claude Code's commit idiom: git commit -m "$(cat <<'EOF' ... EOF\n)"
COMMIT_SUBST_HEREDOC_RE = re.compile(
    r"(\bgit\b[^\n;&|]*?\bcommit\b[^\n]*?)\$\(\s*cat\s+<<-?\s*(['\"]?)([A-Za-z_]\w*)\2[^\n]*\n.*?\n[ \t]*\3[ \t]*\n?\s*\)",
    re.DOTALL,
)


# git commit -F - <<'EOF' ... EOF
COMMIT_STDIN_HEREDOC_RE = re.compile(
    r"(\bgit\b[^\n;&|]*?\bcommit\b[^\n]*?<<-?\s*(['\"]?)([A-Za-z_]\w*)\2[^\n]*)\n.*?\n[ \t]*\3[ \t]*(?=\n|$)",
    re.DOTALL,
)


def _split_segment_spans(cmd: str) -> Tuple[List[Tuple[int, int]], bool]:
    """Split a command line on ; && || | & and newlines outside quotes and $( ).

    Returns the segment spans and whether quotes and substitutions were balanced.
    """
    spans: List[Tuple[int, int]] = []
    start = 0
    i = 0
    n = len(cmd)
    quote = ""
    depth = 0
    while i < n:
        ch = cmd[i]
        if quote:
            if ch == "\\" and quote == '"' and i + 1 < n:
                i += 2
                continue
            if ch == quote:
                quote = ""
            i += 1
            continue
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch in ("'", '"'):
            quote = ch
            i += 1
            continue
        if ch == "$" and i + 1 < n and cmd[i + 1] == "(":
            depth += 1
            i += 2
            continue
        if depth > 0:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            i += 1
            continue
        if cmd.startswith("&&", i) or cmd.startswith("||", i):
            spans.append((start, i))
            i += 2
            start = i
            continue
        if ch in ";|&\n\r":
            spans.append((start, i))
            i += 1
            start = i
            continue
        i += 1
    spans.append((start, n))
    return spans, quote == "" and depth == 0


def _segments(cmd: str) -> List[str]:
    spans, _ = _split_segment_spans(cmd)
    return [cmd[s:e] for s, e in spans if cmd[s:e].strip()]


def _data_command_head(seg: str) -> Optional[str]:
    """Return the command head if every argument of the segment is inert data, else None."""
    tokens = [t.strip("\"'") for t in seg.split()]
    i = 0
    while i < len(tokens) and (
        tokens[i].lower() in COMMAND_PREFIX_WORDS or ENV_ASSIGN_RE.match(tokens[i])
    ):
        i += 1
    if i >= len(tokens):
        return None
    head = re.split(r"[\\/]", tokens[i])[-1].lower()
    if head.endswith(".exe"):
        head = head[:-4]
    if head in DATA_ONLY_COMMANDS:
        if head == "rg" and "--pre" in seg:
            return None
        return head
    if head == "git":
        j = i + 1
        while j < len(tokens) and tokens[j].startswith("-"):
            if tokens[j] == "-c":
                return None  # config overrides can run arbitrary programs
            j += 2 if tokens[j] == "-C" else 1
        if j < len(tokens) and tokens[j].lower() in GIT_DATA_SUBCOMMANDS:
            return "git " + tokens[j].lower()
        return None
    if head == "gh" and i + 1 < len(tokens) and tokens[i + 1].lower() in GH_DATA_SUBCOMMANDS:
        return "gh " + tokens[i + 1].lower()
    return None


def _scrub_data_args(cmd: str) -> str:
    """Drop inert data arguments (commit messages, grep patterns, file names) before matching."""
    text = COMMIT_SUBST_HEREDOC_RE.sub(lambda m: m.group(1) + "MSG", cmd)
    text = COMMIT_STDIN_HEREDOC_RE.sub(lambda m: m.group(1), text)
    if PIPE_TO_INTERPRETER_RE.search(text):
        return text
    spans, balanced = _split_segment_spans(text)
    if not balanced:
        return text
    out: List[str] = []
    last = 0
    for start, end in spans:
        seg = text[start:end]
        out.append(text[last:start])
        replacement = seg
        if not any(marker in seg for marker in UNSAFE_SCRUB_MARKERS):
            head = _data_command_head(seg)
            if head:
                lead = seg[: len(seg) - len(seg.lstrip())]
                replacement = lead + head + " "
        out.append(replacement)
        last = end
    out.append(text[last:])
    return "".join(out)
