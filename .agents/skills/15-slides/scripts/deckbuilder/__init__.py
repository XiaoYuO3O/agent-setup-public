"""build_pptx.py 的各部分，一個檔管一件事。

cli.py            讀指令列。
deck.py           讀 deck.json，一頁一頁交給對應的版型。
page.py           每一頁共用的：背景、卡片、標題、頁碼、提示條。
pictures.py       找圖檔、裁滿版底圖、把圖等比例放進範圍。
slides_basic.py   教學簡報的版型。
slides_report.py  進度匯報的版型。
sprites.py        把整張圖示表切成一個個去背圖示。
table.py          把資料填進表格。
text_box.py       文字框、項目符號和醒目標記。
text_fit.py       估文字會占多高，挑放得下的字級。
theme.py          投影片尺寸、字型、四套配色。
"""
