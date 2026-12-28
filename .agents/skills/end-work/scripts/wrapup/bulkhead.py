"""把每一段隔開：一段壞了只少那一段，並說出原因，其他照常。

不能用在決定「能不能動檔案」的檢查；那種檢查壞了要當作不通過。
"""

from __future__ import annotations

from typing import Callable, TypeVar

Value = TypeVar("Value")


def attempt(
    name: str, work: Callable[[], Value], problems: list[str], default: Value, what: str = "讀成"
) -> Value:
    """做一段工作，壞了就記下原因並給預設值。

    Args:
        name: 這一段叫什麼，給人看的。
        work: 要做的事。
        problems: 記錯誤的清單。
        default: 壞掉時用的值。
        what: 沒做到什麼，寫進原因裡。

    Returns:
        做出來的結果，或預設值。
    """
    try:
        return work()
    except Exception as error:  # noqa: BLE001 - 不管哪種錯都只能壞這一段；原因會印出來
        problems.append(f"「{name}」沒有{what}，其他照常：{type(error).__name__}：{error}")
        return default
