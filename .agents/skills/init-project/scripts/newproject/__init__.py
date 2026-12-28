"""建新專案套件。每個檔案只管一件事，共用零件在 end-work 技能的 wrapup 裡。

cli.py       讀指令、印結果
flow.py      先後順序；核心步驟出錯就停，附加的（Obsidian、登記）壞了其他照做
spec.py      這個專案叫什麼、要解決什麼、有哪些屬性
place.py     放在哪裡：不能在雲端硬碟，也不能在別的 repo 裡面
skeleton.py  用範本做出一份完整骨架（先放暫存資料夾）
fill.py      把範本裡的空格填好
traits.py    教育、大檔這些屬性要多寫或拿掉哪幾行
journal.py   把檔案放進專案，並記下哪些是自己放的
docmap.py    文件地圖：設定、登記原本就有的文件、更新卡片
cockpit.py   Obsidian 駕駛艙
gates.py     提交和推送前的檢查：門禁、程式分工、健檢
publish.py   第一次提交、建立私有 GitHub repo
register.py  登記到收工程式的專案清單
"""
