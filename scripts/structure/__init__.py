"""程式分工檢查套件。每個檔案只管一件事。

    cli.py      讀指令、決定順序、印結果
    config.py   讀寫 scripts/structure.config.json（上限和舊帳）
    files.py    專案裡有哪些程式檔
    finding.py  一項問題長什麼樣子
    size.py     檔案太長、函式太長
    web.py      HTML 裡塞了大段 CSS 或 JavaScript
    cycles.py   檔案互相引用繞成一圈
    errors.py   吞掉錯誤假裝成功
    debt.py     舊帳：以前就有的問題先記著，只能變少

程式只看得出「擠在一起」，看不出「分得合不合理」，那要靠測試和獨立審查。
"""
