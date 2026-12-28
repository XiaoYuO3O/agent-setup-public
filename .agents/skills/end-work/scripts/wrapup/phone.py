"""把 Obsidian 卡片從 Google 雲端單向複製到 iCloud，給 iPhone 看。

Google 雲端那邊只讀不寫。iCloud 只放複本，壞了就重新複製，原始檔不受影響。
手機上改過或 iCloud 弄壞的檔，先搬到 state 資料夾的「換下來的」再放新的，不直接刪。
"""

from __future__ import annotations

import hashlib
import json
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

from .errors import StopError
from .settings import NOTES

CARD_MARK = "產生，手改會被蓋掉"  # doc_map.py 寫的卡片第一行都有
PICTURE = "全貌圖.svg"
HOME_PAGE = "00 從這裡開始.md"
MIN_LOSS, LOSS_RATE = 20, 0.3  # 來源突然少這麼多，多半是雲端還沒同步完


@dataclass
class Plan:
    """這次複製要做的事。"""

    cards: dict[str, bytes]
    write: list[str] = field(default_factory=list)
    edited_on_phone: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    extra_on_phone: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _is_card(path: Path, data: bytes) -> bool:
    first_line = data.split(b"\n", 1)[0].decode("utf-8", "replace")
    return path.name == PICTURE or (path.suffix == ".md" and CARD_MARK in first_line)


def _home_page(names: list[str]) -> bytes:
    folders = sorted({name.rsplit("/", 1)[0] for name in names if name.endswith("/00 文件地圖.md")})
    lines = ["# 從這裡開始", "", "這裡是給手機看的複本，在手機上改會被換掉。要改請在電腦上改。", ""]
    for folder in folders:
        title = folder.rsplit("/", 1)[1].replace("-地圖", "")
        lines.append(f"- [[{folder}/00 文件地圖|{title}]]")
    return ("\n".join(lines) + "\n").encode("utf-8")


def read_cards(vault: Path) -> tuple[dict[str, bytes], list[str]]:
    """讀出全部卡片。只收程式產生的，手寫的筆記一律不收。

    Args:
        vault: Google 雲端裡的 Obsidian 庫。

    Returns:
        ({相對路徑: 內容}, 沒收的檔)。

    Raises:
        StopError: 一張卡片都找不到，可能是雲端硬碟沒開。
    """
    cards, skipped = {}, []
    for folder in sorted((vault / NOTES).glob("*-地圖")):
        for path in sorted(p for p in folder.rglob("*") if p.is_file()):
            data, name = path.read_bytes(), path.relative_to(vault).as_posix()
            if _is_card(path, data):
                cards[name] = data
            else:
                skipped.append(name)
    if not cards:
        raise StopError(f"在 {vault} 找不到卡片。Google 雲端硬碟可能沒開，這次什麼都不做。")
    cards[HOME_PAGE] = _home_page(list(cards))
    return cards, skipped


def _check_apart(source: Path, target: Path) -> None:
    a, b = source.resolve(), target.resolve()
    if a == b or a in b.parents or b in a.parents:
        raise StopError(f"來源和手機資料夾沒有隔開：{a} ／ {b}")


def _last_copy(state: Path) -> dict[str, str]:
    path = state / "上次複製.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _hash_on_phone(target: Path, name: str) -> str | None:
    path = target / name
    return _sha(path.read_bytes()) if path.is_file() else None


def make_plan(vault: Path, target: Path, state: Path) -> Plan:
    """比對兩邊，決定要做什麼。不寫任何檔。

    Args:
        vault: Google 雲端裡的 Obsidian 庫。
        target: iCloud 裡給手機看的庫。
        state: 放上次複製紀錄的資料夾。

    Returns:
        這次要寫、要移走和要提醒的檔。

    Raises:
        StopError: 手機的庫還沒建、兩邊沒有隔開，或來源突然少很多檔。
    """
    if not target.is_dir():
        raise StopError(
            f"還沒有手機的庫：{target}\n"
            f"請先在 iPhone 的 Obsidian 建一個叫「{target.name}」的庫，打開 Store in iCloud。"
        )
    _check_apart(vault, target)
    cards, skipped = read_cards(vault)
    last = _last_copy(state)
    removed = sorted(set(last) - set(cards))
    if len(removed) > max(MIN_LOSS, len(last) * LOSS_RATE):
        raise StopError(
            f"來源突然少了 {len(removed)} 個檔（上次 {len(last)} 個），"
            "可能是雲端還沒同步完，這次什麼都不做。"
        )
    now = {name: _hash_on_phone(target, name) for name in {*cards, *removed}}
    write = [name for name in sorted(cards) if now[name] != _sha(cards[name])]
    # 內容不是上次放的那份，就是手機上改過或 iCloud 弄壞了
    edited = [
        name for name in sorted({*write, *removed}) if now[name] and now[name] != last.get(name)
    ]
    on_phone = (p.relative_to(target) for p in target.rglob("*") if p.is_file())
    extra = sorted(
        p.as_posix() for p in on_phone if not p.parts[0].startswith(".") and p.as_posix() not in now
    )
    return Plan(cards, write, edited, removed, extra, skipped)


def _set_aside(target: Path, names: list[str], box: Path) -> None:
    for name in names:
        if not (target / name).is_file():
            continue
        (box / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(target / name, box / name)
        if (box / name).read_bytes() != (target / name).read_bytes():
            raise StopError(f"備份 {name} 沒有成功，停下")


def copy(vault: Path, target: Path, state: Path) -> Plan:
    """照計畫複製，再逐檔核對。

    Args:
        vault: Google 雲端裡的 Obsidian 庫，只讀。
        target: iCloud 裡給手機看的庫。
        state: 放複製紀錄和換下來的檔。

    Returns:
        已經做完的計畫。

    Raises:
        StopError: 備份沒成功，或複製後內容不一樣。
    """
    plan = make_plan(vault, target, state)
    _set_aside(
        target,
        sorted({*plan.edited_on_phone, *plan.removed}),
        state / "換下來的" / time.strftime("%Y%m%d-%H%M%S"),
    )
    for name in plan.write:
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        (target / name).write_bytes(plan.cards[name])
    for name in plan.removed:
        if (target / name).is_file():
            (target / name).unlink()
    hashes = {name: _sha(data) for name, data in plan.cards.items()}
    wrong = [name for name, value in hashes.items() if _hash_on_phone(target, name) != value]
    state.mkdir(parents=True, exist_ok=True)
    good = {name: value for name, value in hashes.items() if name not in wrong}
    (state / "上次複製.json").write_text(
        json.dumps(good, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    if wrong:
        raise StopError(f"{len(wrong)} 個檔複製後內容不一樣：{wrong[:5]}")
    return plan
