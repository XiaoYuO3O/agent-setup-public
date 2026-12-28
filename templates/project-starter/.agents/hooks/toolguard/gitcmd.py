"""認得 git 指令：git 和子指令中間可以夾全域選項，不能只看「git push」連在一起的寫法。"""

from __future__ import annotations

# 選項的值可以加引號（路徑有空白時）；遇到 ; & | 就是下一個指令了
_VALUE = r"(?:\"[^\"\n]*\"|'[^'\n]*'|[^\s;&|]+)"


# 例：-C <資料夾>、-c <設定>、--git-dir=<路徑>、--git-dir <路徑>、--no-pager、-p
_GLOBAL_OPTIONS = (
    rf"(?:\s+(?:-C\s+{_VALUE}|-c\s+{_VALUE}"
    rf"|--[\w-]+(?:={_VALUE}|\s+(?!-){_VALUE})?|-[A-Za-z]+))*"
)


# --force、--force-with-lease、-f、合在一起的 -uf，以及 +分支（+ 開頭等於強制）
FORCE_ARGUMENT = r"(?:\s[\"']?--force\b|\s-[A-Za-z]*f[A-Za-z]*\b|\s[\"']?\+[^\s+])"


def git_sub(name: str) -> str:
    """某個 git 子指令的樣式，前面夾了全域選項也認得。

    Args:
        name: 子指令，例如 push。

    Returns:
        正規表示式的文字，後面可以再接自己的條件。
    """
    return rf"\bgit(?:\.exe)?{_GLOBAL_OPTIONS}\s+{name}\b"
