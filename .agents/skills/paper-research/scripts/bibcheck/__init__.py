"""bib_check.py 的各部分，一個檔管一件事。

cli.py            書目核對：把 research/antigravity_raw/D<n>.json 每筆來源，和官方紀錄比對標題、第一作者、年份。
compare.py        比對標題、第一作者、年份。
files.py          找出並讀入交件的 JSON。
lookup.py         逐筆查詢、判定、整理結果。
selftest.py       故意放錯，確認檢查抓得到；不連網。
sources.py        向 arXiv、DOI、ACL、GitHub、專利網站查官方紀錄。
"""
