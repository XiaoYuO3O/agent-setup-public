"""把卡片和全貌圖寫進 Obsidian，並核對。只動這支程式自己產生的檔。"""

from __future__ import annotations

import re
from pathlib import Path

from .cards import MARK, PICTURE_NAME, cards
from .config import NOTES, Config
from .topics import TOP

VAULT_WIN = Path("G:/我的雲端硬碟/Ai agent/Obsidian Vault")
VAULT_MAC = "Library/CloudStorage/GoogleDrive-*/My Drive/Ai agent/Obsidian Vault"
ALLOWED = re.compile(
    r"^(<!-- .* -->|#{1,2} .+|主題：.+|路徑：`.+`|回到：.+"
    r"|\[開原檔（.+\)|- \[\[.+\]\]|!\[\[.+\]\]|)$"
)


def find_vault(given: Path | None) -> Path | None:
    """找 Obsidian 庫。

    Args:
        given: 使用者指定的位置；None 就找這台電腦的 Google Drive。

    Returns:
        庫的位置，找不到是 None。
    """
    spots = [given] if given else [VAULT_WIN, *Path.home().glob(VAULT_MAC)]
    return next((spot for spot in spots if spot.is_dir()), None)


def written(folder: Path) -> dict[str, str]:
    """讀出資料夾裡由這支程式產生的卡片。

    Args:
        folder: 卡片資料夾。

    Returns:
        {檔名（不含 .md）: 內容}，手寫的筆記不算。
    """
    if not folder.is_dir():
        return {}
    found = {p.stem: p.read_text(encoding="utf-8") for p in folder.glob("*.md")}
    return {name: text for name, text in found.items() if text.startswith(MARK)}


def _contents(vault: Path, cfg: Config, name: str, text: str) -> list[str]:
    bad = []
    if not all(ALLOWED.match(line) for line in text.split("\n")):
        bad.append(f"卡片有標題、主題、路徑、連結以外的內容：{name}")
    for target in re.findall(r"\[\[([^|\]]+)", text):
        if not any((vault / (target + end)).is_file() for end in ("", ".md")):
            bad.append(f"卡片連結找不到：{name} → {target}")
    path = re.search(r"路徑：`(.+)`", text)
    if path and cfg.excluded(path[1]):
        bad.append(f"卡片指到不該列的資料夾：{name}")
    return bad


def check_cards(vault: Path, root: Path, cfg: Config) -> list[str]:
    """核對卡片是不是最新、內容有沒有超出範圍、連結找不找得到。

    Args:
        vault: Obsidian 庫。
        root: 專案資料夾。
        cfg: 專案設定。

    Returns:
        每一項問題，沒問題就是空的。
    """
    want, have = cards(root, cfg), written(vault / cfg.folder)
    bad = [
        *(f"少一張：{name}" for name in want if name not in have),
        *(f"多一張：{name}" for name in have if name not in want),
        *(f"不是最新：{n}" for n in want if n in have and have[n] != want[n]),
    ]
    for name, text in have.items():
        bad += _contents(vault, cfg, name, text)
    cockpit, home = vault / NOTES / f"{cfg.cockpit}.md", f"{cfg.folder}/{TOP}"
    if not cockpit.is_file() or home not in cockpit.read_text(encoding="utf-8"):
        bad.append(f"駕駛艙沒有連到地圖，加一行：- [[{home}|文件地圖]]")
    return bad


def write_cards(vault: Path, root: Path, cfg: Config) -> tuple[int, int]:
    """寫入卡片。沒變的不重寫，雲端就不用重傳。

    Args:
        vault: Obsidian 庫。
        root: 專案資料夾。
        cfg: 專案設定。

    Returns:
        (全部張數, 更新張數)。

    Raises:
        SystemExit: 有同名的手寫筆記，不能蓋掉。
    """
    folder, want = vault / cfg.folder, cards(root, cfg)
    folder.mkdir(exist_ok=True)
    have, changed = written(folder), 0
    ours = {name.casefold() for name in have}  # Windows 和 macOS 的檔名不分大小寫
    clash = [
        name for name in want if name.casefold() not in ours and (folder / f"{name}.md").exists()
    ]
    if clash:
        raise SystemExit(f"[停下] 這些不是這支程式產生的，不蓋掉：{clash}")
    for name in set(have) - set(want):  # 只刪這支程式以前產生、地圖上已經沒有的
        (folder / f"{name}.md").unlink()
    for name, text in want.items():
        if have.get(name) != text:
            (folder / f"{name}.md").write_bytes(text.encode("utf-8"))
            changed += 1
    return len(want), changed


def write_picture(vault: Path, cfg: Config, svg: bytes) -> None:
    """寫入全貌圖，沒變就不重寫。

    Args:
        vault: Obsidian 庫。
        cfg: 專案設定。
        svg: 圖的內容。
    """
    path = vault / cfg.folder / PICTURE_NAME
    path.parent.mkdir(exist_ok=True)
    if not path.is_file() or path.read_bytes() != svg:
        path.write_bytes(svg)
