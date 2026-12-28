"""開工套件。每個檔案只管一件事，共用零件（git、隔開各段、判斷位置）在 end-work 技能的 wrapup 裡。

cli.py        讀指令、印結果
flow.py       先後順序；一段壞了，其他段照做
locate.py     找專案資料夾、Obsidian 庫、駕駛艙
health.py     健檢：位置、.git、鎖定檔、專案自己的健檢
sync.py       抓遠端；只有乾淨而且純粹落後時才快轉
dotfiles.py   看跨電腦設定庫，只看不套用
tasks.py      列出跨 Agent 任務單
markdown.py   把 Markdown 切成段落和條目
outline.py    認出每個段落是哪一種
progress.py   摘出交接單和駕駛艙的重點
blueprint.py  盤點規則檔和門禁檔
report.py     把同步、進度排成要印的文字
"""
