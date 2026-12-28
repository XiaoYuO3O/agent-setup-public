"""把開工結果排成要印的文字。每一段各自排，一段排壞了其他照印。"""

from __future__ import annotations

from typing import Callable

from wrapup.bulkhead import attempt
from wrapup.cockpit import MAX_ITEMS

from . import blueprint, outline, progress, sync
from .flow import Result
from .markdown import BULLET, Section, shorten

WIDTH = 120
FAILED, BLOCKED = "❌ 失敗／待修", "⏸ 受阻／等外部條件"
LIMITS = {FAILED: 20, "🧪 未驗證": 5}  # 失敗的要優先處理，盡量全列
DEFAULT_LIMIT = 8
MAX_COMMITS = 8
MAX_CHILDREN = 5
MAX_INTRO = 4
MAX_HANDOFF = 10_000


def _item(entry: str, deep: bool) -> list[str]:
    first, *children = [line for line in entry.strip().split("\n") if line.strip()]
    if not children:
        return [f"  - {shorten(first, WIDTH)}"]
    if not deep:
        return [f"  - {shorten(first, WIDTH)}（下面還有 {len(children)} 行）"]
    lines = [f"  - {shorten(first, WIDTH)}"]
    shown = children[:MAX_CHILDREN]
    lines += [f"    - {shorten(BULLET.sub('', x.strip(), count=1), WIDTH)}" for x in shown]
    if left := len(children) - len(shown):
        lines.append(f"    …下面還有 {left} 行")
    return lines


def _listed(items: list[str], limit: int, where: str, deep: bool = False) -> list[str]:
    lines = [line for item in items[:limit] for line in _item(item, deep)]
    if len(items) > limit:
        lines.append(f"  …還有 {len(items) - limit} 條，見 {where}")
    return lines


def _sync(name: str, state: sync.State) -> list[str]:
    same = "和遠端一致" if not state.notes else "狀態見下面"
    gap = f"落後 {state.behind}、領先 {state.ahead}" if state.behind or state.ahead else same
    lines = [f"{name}：{gap}"]
    if state.branch:
        lines = [f"{name}：{state.branch}｜{gap}｜沒提交 {len(state.dirty)} 個"]
    lines += [f"  [注意] {note}" for note in state.notes]
    lines += _listed(state.dirty, DEFAULT_LIMIT, "git status")
    if state.pulled:
        lines.append(f"  剛更新了 {len(state.pulled)} 個提交：")
        lines += _listed(state.pulled, MAX_COMMITS, "git log")
    if state.waiting:
        lines.append(f"  遠端有 {len(state.waiting)} 個還沒更新的提交：")
        lines += _listed(state.waiting, MAX_COMMITS, "git log HEAD..@{u}")
    return lines


def _dotfiles(result: Result) -> list[str]:
    found = result.dotfiles
    if found is None:
        return ["dotfiles：這台沒有 chezmoi，或沒有查成，略過"]
    lines = _sync("dotfiles", found.state)
    if found.edited_here:
        lines.append(
            f"  [注意] 有 {found.edited_here} 項是本機改過、還沒收進設定庫；"
            "這時套用（chezmoi apply）會用舊的蓋掉新的，要先看 chezmoi diff"
        )
    if found.newer_there:
        lines.append(f"  有 {found.newer_there} 項是設定庫比較新，本機還沒套用（套用要先問使用者）")
    return lines


def _sync_all(result: Result) -> list[str]:
    lines = _sync("專案", result.project) if result.project else []
    lines += _dotfiles(result)
    if result.vault_state:
        lines += _sync("Obsidian 庫", result.vault_state)
    return lines


def _where(sections: list[Section], file: str) -> str:
    return f"{file} 第 {'、'.join(f'{s.start}–{s.end}' for s in sections)} 行"


def _contents(places: list[progress.Place]) -> str:
    return "｜".join(f"{shorten(title, 24)} {a}–{b}" for title, a, b in places) or "沒有"


def _section(name: str, section: Section) -> list[str]:
    where = _where([section], "handoff.md")
    if section.empty:
        return [f"{name}：無"]
    deep = name in (FAILED, BLOCKED)  # 要處理或要等人的，細節不能省
    lines = [f"{name}（{where}）"]
    lines += _listed(section.active, LIMITS.get(name, DEFAULT_LIMIT), where, deep)
    if finished := len(section.entries) - len(section.active):
        lines.append(f"  （另有 {finished} 條已經劃掉或打勾，沒有列）")
    return lines


def _open_items(result: Result) -> list[str]:
    if not result.handoff:
        return []
    opened, lines = result.handoff.opened, []
    if not any(opened.values()):
        return ["[注意] 交接單的段落都認不出來，不代表沒有未結事項，請直接讀 handoff.md"]
    for name, sections in opened.items():
        for section in sections:
            lines += _section(name, section)
        if not sections and not name.startswith("📬"):  # 不是每個專案都有派任務
            lines.append(f"{name}：沒認出這一段，也看一下【動手前要讀】的其他段落")
    return lines


def _handoff_history(handoff: progress.Handoff) -> list[str]:
    updated = shorten(handoff.updated, WIDTH) if handoff.updated else "沒認出來"
    lines = [f"交接單最後更新：{updated}"]
    if handoff.intro and handoff.intro_place:
        _, start, end = handoff.intro_place
        lines += _listed(handoff.intro, MAX_INTRO, f"handoff.md 第 {start}–{end} 行")
    if handoff.done:
        order = "" if handoff.is_dated else "，沒有日期，照檔案順序"
        lines.append(f"做完的（{_where(handoff.done, 'handoff.md')}{order}）：")
        lines += _listed(handoff.recent, progress.RECENT, "")
        total = sum(len(section.entries) for section in handoff.done)
        if total > len(handoff.recent):
            lines.append(f"  …另外還有 {total - len(handoff.recent)} 條")
    return lines


def _cockpit_history(result: Result) -> list[str]:
    found = result.cockpit
    if not result.vault:
        return ["駕駛艙：這台沒有掛 Obsidian 庫，略過"]
    if any(text.startswith("「駕駛艙」") for text in result.problems):
        return ["駕駛艙：有找到但沒讀成，原因在【提醒】"]
    if not found:
        return [
            "駕駛艙：用資料夾名稱和規則檔寫的名字都找不到；要是使用者說有，請問檔名，不要搜尋整個庫"
        ]
    if not found.place:
        return [f"駕駛艙：沒認出進度段，請直接讀 {found.path}"]
    source = "" if result.vault_is_cloud else "，這是本機備份，可能不是最新"
    todo = f"，{found.unchecked} 條還沒打勾" if found.unchecked else ""
    order = "" if found.is_dated else "，沒有日期，照檔案順序"
    where = f"第 {found.place[1]}–{found.place[2]} 行"
    head = f"駕駛艙最近（{where}，共 {found.count} 條{todo}{order}{source}）："
    return [head, *_listed([x[2:] for x in found.recent], progress.RECENT, where)]


def _history(result: Result) -> list[str]:
    lines = _handoff_history(result.handoff) if result.handoff else []
    return lines + _cockpit_history(result)


def _to_read(result: Result) -> list[str]:
    rules = [f"{name}（{count} 行）" for name, count in result.blueprint.rules]
    lines = [f"規則：{'、'.join(rules) or '沒有規則檔，建議先跑 rdq 或 init-project'}"]
    for name, found in (("handoff.md", result.handoff), ("駕駛艙", result.cockpit)):
        for section in found.rules if found else []:
            if not section.empty:
                title = shorten(section.title, 40)
                lines.append(f"{outline.RULES}，一定要讀：{_where([section], name)}（{title}）")
    if result.handoff:
        lines.append(f"handoff.md 其他段落（行號）：{_contents(result.handoff.others)}")
    if result.cockpit:
        lines.append(f"駕駛艙：{result.cockpit.path}")
        lines.append(f"  其他段落（行號）：{_contents(result.cockpit.others)}")
    lines.append(f"門禁檔：有 {'、'.join(result.blueprint.present) or '無'}")
    if result.blueprint.absent:
        lines.append(f"  沒有 {'、'.join(result.blueprint.absent)}")
    return lines


def _reminders(result: Result) -> list[str]:
    lines = [f"[注意] {text}" for text in [*result.problems, *result.health.warnings]]
    if not result.handoff:
        lines.append("[注意] 沒有讀到 handoff.md，不知道上次做到哪")
    elif result.handoff.size > MAX_HANDOFF:
        lines.append(f"[注意] 交接單 {result.handoff.size} 字，超過 1 萬字，收工時該瘦身")
    if result.cockpit and result.cockpit.count > MAX_ITEMS:
        lines.append(f"[注意] 駕駛艙進度 {result.cockpit.count} 條，超過 30 條，收工時該歸檔")
    if result.blueprint.is_fallback and result.blueprint.rules:
        lines.append("[注意] 沒有規則檔，只有上面列的說明檔")
    for name, count in result.blueprint.rules:
        if count > blueprint.MAX_LINES and not result.blueprint.is_fallback:
            lines.append(
                f"[注意] {name} 有 {count} 行，超過 200 行，可用 weekly-harness-review 瘦身"
            )
    return lines


PARTS: dict[str, Callable[[Result], list[str]]] = {
    "同步": _sync_all,
    "任務單": lambda result: result.tasks,
    "還沒結束的事": _open_items,
    "上次做了什麼": _history,
    "動手前要讀": _to_read,
    "提醒": _reminders,  # 放最後，前面排壞的也會記在這裡
}


def render(result: Result) -> list[str]:
    """排出整份開工報告。

    Args:
        result: 開工看到的全部東西。

    Returns:
        要印的每一行。
    """
    lines = [f"=== 開工：{result.root.name}（{result.root}）==="]
    if result.health.blocks:
        lines += [f"[阻擋] {text}" for text in result.health.blocks]
        moved = result.project and (result.project.pulled or result.project.broken)
        lines.append("先解決阻擋再開始寫程式" + ("。" if moved else "，這次沒有自動更新。"))
    if result.health.unusable:
        return lines
    for title, part in PARTS.items():
        body = attempt(title, lambda part=part: part(result), result.problems, [])
        if body:
            lines += ["", f"【{title}】", *body]
    return lines
