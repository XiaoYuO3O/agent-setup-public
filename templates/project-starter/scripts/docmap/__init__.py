"""文件地圖套件。每個檔案只管一件事。

    cli.py        讀指令、決定順序、印結果
    config.py     讀 docs/map.config.json
    documents.py  專案裡有哪些文件、文件裡的連結指到哪裡
    topics.py     讀 docs/MAP.md 的主題和表格
    checks.py     漏登記、重複、壞連結、走不到
    draft.py      還沒登記的文件印成表格列
    cards.py      算出 Obsidian 卡片的內容（不寫檔）
    picture.py    算出全貌圖的內容（不寫檔）
    vault.py      把卡片和圖寫進 Obsidian，並核對

卡片只放標題、主題、路徑、連結，不放內文，因為 Obsidian 在 Google Drive。
"""
