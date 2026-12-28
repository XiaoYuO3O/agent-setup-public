"""執行別的程式並拿回輸出。文字一律用 UTF-8。"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import IO, TypeVar

from .settings import UTF8

IS_WINDOWS = os.name == "nt"
T = TypeVar("T")


@dataclass
class Done:
    """程式跑完的結果。打不開或太久沒結束，code 是 -1。"""

    code: int
    out: str = ""
    err: str = ""

    @property
    def text(self) -> str:
        """全部印出的文字，給人看或找錯誤用。"""
        return self.out + self.err


def crashed(text: str) -> bool:
    """Python 程式是不是當掉了。

    當掉的結束碼也是 1，和「有提醒」分不出來，所以要看輸出。

    Args:
        text: 程式印出的文字。
    """
    return "Traceback (most recent call last)" in text


def _stop(child: subprocess.Popen) -> None:
    # 只停自己開的這一個，連同它再開出來的；不然它們會一直占著
    if IS_WINDOWS:
        command = ["taskkill", "/T", "/F", "/PID", str(child.pid)]
        subprocess.run(command, capture_output=True, timeout=15, check=False)
    else:
        os.killpg(child.pid, signal.SIGKILL)
    child.wait(15)


def _read(log: IO[bytes]) -> str:
    log.seek(0)
    return log.read().decode("utf-8", "replace").replace("\r\n", "\n")


def _start_options(gently: bool) -> dict:
    if IS_WINDOWS:
        return {"creationflags": subprocess.BELOW_NORMAL_PRIORITY_CLASS if gently else 0}
    nicer = {"preexec_fn": lambda: os.nice(10)} if gently else {}
    return {"start_new_session": True, **nicer}


def run(
    words: list[str],
    cwd: Path,
    timeout: float | None = None,
    env: dict[str, str] | None = None,
    gently: bool = False,
) -> Done:
    """執行一個程式。

    Args:
        words: 程式和參數。
        cwd: 在哪個資料夾執行。
        timeout: 最多等幾秒；None 就一直等。
        env: 要多加的環境變數。
        gently: 調低優先順序，不和使用者正在跑的程式搶。

    Returns:
        結束碼，以及分開的一般輸出和錯誤輸出。
    """
    # 輸出寫到檔案而不是管線：逾時的時候，它叫出來的程式還握著管線會讓這裡一直等
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        try:
            child = subprocess.Popen(
                words,
                cwd=cwd,
                env={**os.environ, **UTF8, **(env or {})},
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                **_start_options(gently),
            )
        except OSError as error:
            return Done(-1, err=str(error))
        try:
            code = child.wait(timeout)
        except subprocess.TimeoutExpired:
            _stop(child)
            return Done(-1, _read(out), f"{_read(err)}\n等了 {timeout:g} 秒沒有結束，已經停掉")
        return Done(code, _read(out), _read(err))


def run_python(
    cwd: Path, script: str | Path, *args: str, timeout: float | None = None
) -> tuple[int, str]:
    """用目前的 Python 執行一支程式。

    Args:
        cwd: 在哪個資料夾執行。
        script: 程式的位置。
        *args: 程式的參數。
        timeout: 最多等幾秒；None 就一直等。

    Returns:
        (結束碼, 全部印出的文字)。
    """
    done = run([sys.executable, str(script), *args], cwd, timeout)
    return done.code, done.text


def batches(items: Sequence[T], size: int = 100) -> Iterator[Sequence[T]]:
    """分批；Windows 的一行指令有長度上限，檔案太多時一次放不下。

    Args:
        items: 要分批的東西。
        size: 一批最多幾個。

    Yields:
        一批一批的內容。
    """
    for start in range(0, len(items), size):
        yield items[start : start + size]
