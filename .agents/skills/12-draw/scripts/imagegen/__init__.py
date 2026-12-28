"""generate_image.py 的各部分，一個檔管一件事。

api.py            和 Gemini API 打交道：連線、錯誤分類、取出圖片。
cli.py            讀指令列。
generate.py       產圖；失敗時照順序換下一個模型。
models.py         模型清單和降級順序。
request.py        組出請求內容，讀參考圖。
"""
