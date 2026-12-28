"""export_gemini_web_skills.py 的各部分，一個檔管一件事。

catalog.py        哪些技能能放到 Gemini 網頁版、哪些不行和原因。
cli.py            讀指令列。
convert.py        把技能改寫成網頁版能用的樣子。
export.py         匯出；內容沒變就不重寫。
place.py          找 Google Drive 上的存放位置。
"""
