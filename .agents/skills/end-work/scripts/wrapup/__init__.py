"""收工套件：AI 只寫一份摘要，其餘固定步驟由程式做。

每個檔案只管一件事：
    cli.py       讀指令、印結果
    flow.py      決定先後順序，以及停下時要還原什麼
    settings.py  路徑和專案清單（清單放在 ~/.wrapup，不進 repo）
    summary.py   讀懂摘要
    textfile.py  改文字檔，保留原本的換行
    handoff.py   把摘要寫進交接單和歷史檔
    cockpit.py   在 Obsidian 駕駛艙加一行
    checks.py    跑專案原有的檢查
    safety.py    擋金鑰、機密檔、公開 repo
    privacy.py   擋真名和個資（名單只存雜湊值）
    gitrepo.py   所有 git 動作
    process.py   執行別的程式並拿回輸出；太久沒結束就連它開的一起停
    chezmoi.py   呼叫 chezmoi
    bulkhead.py  把每一段隔開，一段壞了只少那一段
    places.py    是不是在雲端硬碟裡、Obsidian 庫在哪
    cards.py     文件地圖和 Obsidian 卡片
    phone.py     把卡片單向複製到 iPhone 用的 iCloud
    skills.py    全域技能同步到各處和 chezmoi

「開工」（start-work）和「建新專案」（init-project）也用這裡的零件，
改了要連它們的測試一起跑。
"""
