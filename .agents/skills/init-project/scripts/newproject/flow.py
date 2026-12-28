"""建新專案的先後順序。

核心步驟（位置、骨架、檢查、提交、推送）出錯就停，不留半套提交。
附加步驟（駕駛艙、文件地圖卡片、登記）壞了只少那一樣，會說出原因，其他照做。
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from wrapup import gitrepo, places
from wrapup.bulkhead import attempt
from wrapup.errors import StopError

from . import cockpit, docmap, gates, place, publish, register, skeleton
from .fill import Facts
from .journal import Journal
from .spec import Spec

Say = Callable[[str], None]
STRUCTURE_CONFIG = "scripts/structure.config.json"


@dataclass(frozen=True)
class Options:
    """go 才會真的建立；github 才會建 GitHub repo。"""

    go: bool = False
    github: bool = False
    owner: str = ""
    signature: str = ""


def _preview(spec: Spec, names: list[str], vault: Path | None, options: Options, say: Say) -> None:
    new = [name for name in names if not (spec.root / name).exists()]
    tools = [x for x in new if x.startswith(("scripts/docmap/", "scripts/structure/"))]
    say(f"會新增 {len(new)} 個檔（其中 {len(tools)} 個是文件地圖和分工檢查的程式）：")
    say("  " + "、".join(x for x in new if x not in tools))
    if kept := [name for name in names if name not in new]:
        say(f"已經有的 {len(kept)} 個不會動：{'、'.join(kept)}")
    if vault:
        path = cockpit.place(vault, spec)
        say(f"駕駛艙：{'已經有，只補連結' if path.exists() else '會建立'} {path}")
    else:
        say("駕駛艙：這台沒有 Obsidian 庫，會在交接單註明等補建")
    plan = "會建立私有的" if options.github else "這次不建立，名稱會是"
    say(f"GitHub：{plan} {options.owner}/{spec.repo}")
    say("這是預覽，什麼都還沒動。確認後加 --go")


def _put_files(spec: Spec, names: list[str], built: Path) -> Journal:
    spec.root.mkdir(parents=True, exist_ok=True)
    if not (spec.root / ".git").exists():
        gitrepo.git(spec.root, "init", "-q", "-b", "main")
        place.check_targets(spec.root, names)  # 有了 .git 才查得到哪些檔會被忽略
    journal = Journal(spec.root)
    for name in (x for x in names if x != docmap.MAP):
        journal.put(name, (built / name).read_bytes())
    for folder in skeleton.KB_FOLDERS if "kb" in spec.traits else ():
        (spec.root / folder).mkdir(exist_ok=True)
    if not (spec.root / STRUCTURE_CONFIG).exists():
        gates.record_old_code(spec.root)
        journal.add(STRUCTURE_CONFIG)
    return journal


def _map(
    spec: Spec, owner: str, built: Path, journal: Journal, vault: Path | None, say: Say
) -> str:
    root = spec.root
    branch = gitrepo.git(root, "branch", "--show-current").strip() or "main"
    journal.put(docmap.CONFIG, docmap.config_text(spec, owner, branch).encode("utf-8"))
    template = (built / docmap.MAP).read_text(encoding="utf-8")
    journal.put(docmap.MAP, docmap.trim(template, root).encode("utf-8"))
    if note := docmap.link_from_handoff(root, journal):
        say(f"[注意] {note}")
    mine = docmap.MAP in journal.names or gitrepo.is_clean(root, docmap.MAP)
    if docmap.add_existing(root, template) and mine:
        journal.add(docmap.MAP)
    picture = root / docmap.PICTURE
    ours = not picture.exists() or gitrepo.is_clean(root, docmap.PICTURE)
    passed, said = docmap.update(root, vault)
    if ours and picture.exists():
        journal.add(docmap.PICTURE)
    if not passed:
        raise StopError(f"地圖還有要補的：\n{said}")
    return said.splitlines()[-1].strip()


def create(spec: Spec, options: Options, say: Say) -> list[str]:
    """建立專案，或只預覽。

    Args:
        spec: 專案基本資料。
        options: 要做到哪裡。
        say: 印給使用者看。

    Returns:
        附加步驟的問題；空的就是全部成功。

    Raises:
        StopError: 核心步驟出錯。
    """
    spec.check()
    setup = place.setup_repo()
    for note in place.check(spec.root):
        say(f"[注意] {note}")
    publish.author_ready(spec)
    if not options.owner:
        raise StopError("不知道 GitHub 帳號：請先登入 gh，或加 --owner")
    vault, is_cloud = places.obsidian()
    facts = Facts(options.owner, date.today().isoformat(), is_cloud)
    say(f"專案：{spec.name}（{spec.root}）")
    with tempfile.TemporaryDirectory() as folder:
        built = Path(folder)
        names = skeleton.build(spec, facts, setup, built)
        docmap.check(spec.root)
        place.check_targets(spec.root, [*names, docmap.CONFIG, docmap.PICTURE, STRUCTURE_CONFIG])
        if not options.go:
            _preview(spec, names, vault, options, say)
            return []
        journal = _put_files(spec, names, built)
        say(f"骨架：放了 {len(journal.names)} 個檔，已經有的都沒動")
        problems: list[str] = []

        def extra(name: str, work: Callable[[], str]) -> None:
            if done := attempt(name, work, problems, "", what="做成"):
                say(f"{name}：{done}")

        if vault:
            note = skeleton.cockpit(spec, facts, setup)
            extra("駕駛艙", lambda: cockpit.ensure(vault, spec, note))
        extra("文件地圖", lambda: _map(spec, options.owner, built, journal, vault, say))
    say(f"檢查通過：{'、'.join(gates.before_commit(spec, setup))}")
    say(publish.commit(spec, journal, options.signature))
    say(f"檢查通過：{gates.after_commit(spec.root)}")
    extra("登記", lambda: register.add(spec))
    if options.github:
        say(f"GitHub（私有）：{publish.create_private(spec, options.owner)}")
    return problems
